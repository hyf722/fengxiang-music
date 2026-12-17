import { computed, shallowRef } from 'vue'
import { api } from '../api'
import { useToast } from './useToast'

type LoginState = 'idle' | 'waiting' | 'scanned' | 'success' | 'failed' | 'expired' | 'denied' | 'unsupported'

/** 扫码登录：出码 → 轮询状态 → 成功写会话。所有平台共用一套状态机。 */
const open = shallowRef(false)
const provider = shallowRef<'wechat' | 'netease' | 'qq'>('wechat')
const qrImage = shallowRef('')
const state = shallowRef<LoginState>('idle')
const message = shallowRef('')
let timer: number | undefined

function stopPoll() {
  if (timer) window.clearInterval(timer)
  timer = undefined
}

async function start(p: 'wechat' | 'netease' | 'qq', onSuccess?: () => void) {
  stopPoll()
  provider.value = p
  qrImage.value = ''
  state.value = 'waiting'
  message.value =
    p === 'wechat'
      ? '用微信扫码，扫完在手机上点「确认登录」，这里会自动登录。'
      : `用${p === 'qq' ? ' QQ音乐 App' : '网易云 App'}扫码，扫完在手机上确认。`
  try {
    const res = await api.startLogin(p)
    if (res.error) throw new Error(res.error)
    qrImage.value = res.image || ''
    timer = window.setInterval(async () => {
      try {
        const st = await api.pollLogin(p)
        const s = st.state as LoginState
        state.value = s
        if (s === 'scanned') message.value = '已扫码，请在手机上点「确认登录」…'
        if (s === 'success') {
          stopPoll()
          qrImage.value = ''
          message.value = '登录成功'
          useToast().push('登录成功，正在读取你的歌单…')
          onSuccess?.()
          return
        }
        if (s === 'failed' || s === 'expired' || s === 'denied' || s === 'unsupported') {
          stopPoll()
          message.value = st.message || '登录失败，请重试'
          if (s === 'unsupported') useToast().push(message.value, true)
        }
      } catch (err) {
        stopPoll()
        state.value = 'failed'
        message.value = (err as Error).message
      }
    }, 1500)
  } catch (err) {
    state.value = 'failed'
    message.value = `生成二维码失败：${(err as Error).message}`
  }
}

function close() {
  stopPoll()
  open.value = false
  qrImage.value = ''
  state.value = 'idle'
}

export function useLogin() {
  const pending = computed(() => state.value === 'waiting' || state.value === 'scanned')
  return { open, provider, qrImage, state, message, pending, start, close }
}
