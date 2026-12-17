import { computed, shallowRef } from 'vue'
import { api, UnauthorizedError } from '../api'
import type { AuthUser } from '../api'

/**
 * 登录态。
 *
 * 后端用 HttpOnly Cookie 存 token（音频用 <audio src> 拉，浏览器不会给自定义头，
 * 只有 Cookie 会自动带上），所以这里不碰 token 本身，只维护「当前是谁」。
 */
const user = shallowRef<AuthUser | null>(null)
const ready = shallowRef(false)
const needsSetup = shallowRef(false)
const inviteRequired = shallowRef(false)

export function useAuth() {
  const loggedIn = computed(() => Boolean(user.value))

  /** 启动时问一次后端：要不要初始化、当前登录了谁 */
  async function refresh(): Promise<void> {
    try {
      const s = await api.authStatus()
      user.value = s.user
      needsSetup.value = s.needs_setup
      inviteRequired.value = s.invite_required
    } catch {
      user.value = null
    } finally {
      ready.value = true
    }
  }

  async function login(name: string, password: string): Promise<void> {
    const r = await api.authLogin(name, password)
    user.value = { uid: r.user.uid, name: r.user.name, role: r.user.role }
    needsSetup.value = false
  }

  async function register(name: string, password: string, invite: string): Promise<number> {
    const r = await api.authRegister(name, password, invite)
    user.value = { uid: r.user.uid, name: r.user.name, role: r.user.role }
    needsSetup.value = false
    return r.user.claimed || 0
  }

  async function logout(): Promise<void> {
    try {
      await api.authLogout()
    } catch {
      // 后端已经掉了也当登出成功
    }
    user.value = null
  }

  /** 任何接口撞到 401 都调它：把本地状态清掉，界面自然回到登录页 */
  function onUnauthorized(err: unknown): boolean {
    if (err instanceof UnauthorizedError) {
      user.value = null
      return true
    }
    return false
  }

  /** 全局 401 事件：只清本地登录态，界面自动回 LoginGate */
  function expire() {
    user.value = null
  }

  return { user, ready, loggedIn, needsSetup, inviteRequired, refresh, login, register, logout, onUnauthorized, expire }
}
