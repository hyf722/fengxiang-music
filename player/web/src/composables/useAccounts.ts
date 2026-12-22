import { computed, shallowRef } from 'vue'
import { api } from '../api'
import { useToast } from './useToast'

export type Provider = 'wechat' | 'netease' | 'bilibili' | 'soda' | 'qq'

export interface AccountItem {
  key: Provider
  label: string
  note: string
  icon: string
  /** qr = 内置扫码；link = 粘贴分享链接；manual = 手动导入凭证 */
  mode: 'qr' | 'link' | 'manual'
  bound: boolean
  via: string
  usable: boolean
  nickname: string
  user_id: string | number
  saved_at: number | null
}

export const PROVIDER_META: Record<Provider, { label: string; app: string; hint: string; color: string }> = {
  wechat: { label: '微信', app: '微信', hint: '扫完在手机上点「确认登录」', color: '#3fb84a' },
  netease: { label: '网易云', app: '网易云音乐 App', hint: '打开网易云音乐 App → 扫一扫 → 手机确认，自动登录', color: '#ec4141' },
  bilibili: { label: 'B站', app: '哔哩哔哩 App', hint: '打开 B站 App → 我的 → 扫一扫', color: '#fb7299' },
  soda: { label: '汽水', app: '汽水音乐 App', hint: '复制歌单链接粘进来即可，不需要登录', color: '#00d5c8' },
  qq: { label: 'QQ音乐', app: 'QQ音乐 App', hint: 'QQ 通道不稳定，建议用微信', color: '#31c27c' },
}

type LoginState =
  | 'idle' | 'waiting' | 'scanned' | 'success' | 'failed' | 'expired'
  | 'denied' | 'unsupported' | 'error' | 'blocked'

const accounts = shallowRef<AccountItem[]>([])
const loading = shallowRef(false)

/** 正在扫码的那一个平台 */
const active = shallowRef<Provider | null>(null)
const qrImage = shallowRef('')
const state = shallowRef<LoginState>('idle')
const message = shallowRef('')
/** 已等待秒数：让人知道轮询真的在跑，而不是卡死了 */
const elapsed = shallowRef(0)
/** 最近一次轮询的原始返回，出问题时有据可查 */
const lastRaw = shallowRef('')
let timer: number | undefined
let pollSeq = 0

function stopPoll() {
  pollSeq += 1
  if (timer) window.clearTimeout(timer)
  timer = undefined
}

const HINTS: Record<LoginState, string> = {
  idle: '',
  waiting: '等待扫码',
  scanned: '已扫码，请在手机上点「确认登录」',
  success: '绑定成功，正在读取歌单…',
  expired: '二维码已过期，点下面重新出码',
  denied: '你在手机上取消了登录',
  failed: '登录失败，可以再试一次',
  unsupported: '这个平台不支持扫码，请用下面的 Cookie 绑定',
  error: '出错了，可以再试一次',
  blocked: '网易云拒绝了这次扫码授权（8821 风控），请重新出码；如持续失败可稍后用下方「粘贴 Cookie（备用）」',
}

export function useAccounts() {
  const boundCount = computed(() => accounts.value.filter((a) => a.bound).length)
  const isActive = (p: Provider) => active.value === p

  async function refresh() {
    loading.value = true
    try {
      const data = await api.accounts()
      accounts.value = data.accounts || []
    } catch {
      accounts.value = []
    } finally {
      loading.value = false
    }
  }

  async function start(provider: Provider, onSuccess?: () => void) {
    stopPoll()
    account_reset()
    const seq = ++pollSeq
    active.value = provider
    state.value = 'waiting'
    elapsed.value = 0
    message.value = PROVIDER_META[provider].hint
    try {
      const res = await api.startLogin(provider)
      if (res.error) throw new Error(res.error)
      qrImage.value = res.image || ''
      const poll = async () => {
        if (seq !== pollSeq) return
        let keepPolling = true
        elapsed.value += 1
        try {
          const st = await api.pollLogin(provider)
          if (seq !== pollSeq) return
          lastRaw.value = JSON.stringify(st).slice(0, 200)
          const s = (st.state || 'error') as LoginState
          if (s === 'waiting') {
            state.value = 'waiting'
            message.value = `等待扫码…已等待 ${elapsed.value} 秒`
          } else {
            state.value = s
            message.value = st.message || HINTS[s] || '未知状态'
            if (s === 'scanned') {
              message.value = HINTS.scanned
              useToast().push('已扫码，请在手机上确认登录')
            }
            if (s === 'success') {
              stopPoll()
              message.value = HINTS.success
              useToast().push(`${PROVIDER_META[provider].label} 绑定成功`)
              await refresh()
              onSuccess?.()
              window.setTimeout(() => {
                if (state.value === 'success') cancel()
              }, 1200)
              return
            }
            if (s === 'blocked') {
              stopPoll()
              message.value = st.message || HINTS.blocked
              useToast().push('网易云扫码被风控拒绝，请重新出码', true)
              return
            }
            if (s === 'expired' || s === 'denied' || s === 'failed' || s === 'unsupported' || s === 'error') {
              stopPoll()
              message.value = st.message || HINTS[s]
              keepPolling = false
            }
          }
        } catch (err) {
          stopPoll()
          state.value = 'failed'
          message.value = `轮询出错：${(err as Error).message}`
          return
        }
        // 2~3 秒随机抖动，和官网节奏一致，避免高频轮询触发风控
        if (keepPolling && seq === pollSeq) {
          timer = window.setTimeout(poll, 2000 + Math.floor(Math.random() * 1000))
        }
      }
      timer = window.setTimeout(poll, 1800)
    } catch (err) {
      state.value = 'failed'
      message.value = `出码失败：${(err as Error).message}`
    }
  }

  function account_reset() {
    qrImage.value = ''
    state.value = 'idle'
    message.value = ''
    elapsed.value = 0
    lastRaw.value = ''
  }

  function cancel() {
    stopPoll()
    active.value = null
    account_reset()
  }

  /* ---- 网易云短信验证码登录 ---- */
  const smsSending = shallowRef(false)
  const smsCountdown = shallowRef(0)
  const smsMessage = shallowRef('')
  let countdownTimer: number | undefined

  async function sendSms(phone: string) {
    smsSending.value = true
    smsMessage.value = ''
    try {
      const res = await api.neteaseSmsSend(phone)
      smsMessage.value = res.message || ''
      if (res.state === 'sent') {
        smsCountdown.value = 60
        if (countdownTimer) window.clearInterval(countdownTimer)
        countdownTimer = window.setInterval(() => {
          smsCountdown.value -= 1
          if (smsCountdown.value <= 0 && countdownTimer) {
            window.clearInterval(countdownTimer)
            countdownTimer = undefined
          }
        }, 1000)
        useToast().push('验证码已发送')
      } else {
        useToast().push(smsMessage.value || '发送失败', true)
      }
      return res.state === 'sent'
    } catch (err) {
      smsMessage.value = (err as Error).message
      useToast().push(`发送失败：${smsMessage.value}`, true)
      return false
    } finally {
      smsSending.value = false
    }
  }

  async function verifySms(phone: string, code: string, onSuccess?: () => void) {
    smsSending.value = true
    smsMessage.value = ''
    try {
      const res = await api.neteaseSmsVerify(phone, code)
      if (res.state !== 'success') {
        smsMessage.value = res.message || '登录失败'
        useToast().push(smsMessage.value, true)
        return false
      }
      stopPoll()
      state.value = 'success'
      message.value = '登录成功，正在读取歌单…'
      useToast().push('网易云绑定成功')
      await refresh()
      onSuccess?.()
      window.setTimeout(() => cancel(), 1200)
      return true
    } catch (err) {
      smsMessage.value = (err as Error).message
      useToast().push(`登录失败：${smsMessage.value}`, true)
      return false
    } finally {
      smsSending.value = false
    }
  }

  async function unbind(provider: Provider) {
    try {
      await api.logout(provider)
      // 微信解绑后 qq 会话也要清，否则歌单还能读到
      if (provider === 'wechat') await api.logout('qq')
      useToast().push(`${PROVIDER_META[provider].label} 已解绑`)
      await refresh()
    } catch (err) {
      useToast().push(`解绑失败：${(err as Error).message}`, true)
    }
  }

  return {
    accounts, loading, active, qrImage, state, message, elapsed, lastRaw,
    smsSending, smsCountdown, smsMessage, sendSms, verifySms,
    boundCount, isActive, refresh, start, cancel, unbind,
  }
}
