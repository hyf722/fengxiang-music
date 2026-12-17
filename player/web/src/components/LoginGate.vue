<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { useAuth } from '../composables/useAuth'
import { useToast } from '../composables/useToast'

const auth = useAuth()
const toast = useToast()

const name = ref('')
const password = ref('')
const invite = ref('')
const busy = ref(false)
const error = ref('')

/** 一个账号都没有时是「初始化」，之后才是「登录」 */
const mode = ref<'login' | 'register'>('login')
const host = computed(() => location.host)

/** 一个账号都没有时只能是「初始化」，之后在登录/注册之间切 */
const setup = computed(() => auth.needsSetup.value)
const effective = computed<'setup' | 'login' | 'register'>(() =>
  setup.value ? 'setup' : mode.value,
)

watch(
  () => auth.needsSetup.value,
  (v) => {
    if (v) mode.value = 'register'
  },
  { immediate: true },
)

async function submit() {
  if (busy.value) return
  error.value = ''
  const n = name.value.trim()
  if (n.length < 2) {
    error.value = '用户名至少 2 个字符'
    return
  }
  if (password.value.length < 6) {
    error.value = '密码至少 6 位'
    return
  }
  busy.value = true
  try {
    if (effective.value === 'login') {
      await auth.login(n, password.value)
      toast.push(`欢迎回来，${n}`)
    } else {
      const claimed = await auth.register(n, password.value, invite.value.trim())
      toast.push(claimed ? `注册完成，已接管 ${claimed} 个原有登录态` : `欢迎，${n}`)
    }
  } catch (err) {
    const msg = (err as Error).message || '请求失败'
    // 后端把中文错误放在 {"error": "..."} 里，json() 抛的是原文
    error.value = msg.includes('{') ? (JSON.parse(msg).error as string) || msg : msg
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="gate">
    <div class="gate__card">
      <img class="gate__logo" src="/logo.svg" alt="蜂享音乐" width="56" height="56" />
      <h1 class="gate__title">蜂享音乐</h1>
      <p class="gate__sub">多源无损播放器</p>

      <p v-if="effective === 'setup'" class="gate__hint">
        第一次启动，先创建一个账号。这个账号会成为管理员，并自动接管这台机器上原有的平台登录态。
      </p>
      <p v-else-if="effective === 'register'" class="gate__hint">
        注册后绑定你自己的 QQ音乐 / 网易云，歌单只有你自己看得到。
      </p>
      <p v-else class="gate__hint">登录后使用你自己的歌单和收藏。</p>

      <form class="gate__form" @submit.prevent="submit">
        <label class="field">
          <span>用户名</span>
          <input v-model="name" type="text" autocomplete="username" placeholder="2-24 个字符" />
        </label>
        <label class="field">
          <span>密码</span>
          <input
            v-model="password"
            type="password"
            :autocomplete="effective === 'login' ? 'current-password' : 'new-password'"
            placeholder="至少 6 位"
          />
        </label>
        <label v-if="effective !== 'login' && auth.inviteRequired.value" class="field">
          <span>邀请码</span>
          <input v-model="invite" type="text" placeholder="向管理员要" />
        </label>

        <p v-if="error" class="gate__error">{{ error }}</p>

        <button class="gate__btn" type="submit" :disabled="busy">
          <AppIcon name="play" :size="16" />
          {{ busy ? '处理中…' : effective === 'login' ? '登录' : effective === 'setup' ? '创建并进入' : '注册并进入' }}
        </button>
      </form>

      <p v-if="!setup" class="gate__switch">
        <template v-if="mode === 'login'">
          还没有账号？<button type="button" @click="mode = 'register'">用邀请码注册</button>
        </template>
        <template v-else>
          已经有账号？<button type="button" @click="mode = 'login'">去登录</button>
        </template>
      </p>

      <p class="gate__foot">后端：{{ host }}</p>
    </div>
  </div>
</template>

<style scoped>
.gate {
  position: fixed;
  inset: 0;
  display: grid;
  place-items: center;
  padding: 20px;
  background: radial-gradient(120% 90% at 50% -10%,
    color-mix(in srgb, var(--brand) 24%, transparent) 0%,
    color-mix(in srgb, var(--brand-deep) 9%, transparent) 38%,
    transparent 70%), var(--bg-root);
  overflow-y: auto;
}

.gate__card {
  width: 100%;
  max-width: 360px;
  padding: 32px 26px 22px;
  border-radius: 18px;
  background: var(--bg-panel);
  border: 1px solid var(--line);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-lg);
  text-align: center;
}

.gate__logo { border-radius: 14px; display: block; margin: 0 auto; }
.gate__title { margin: 12px 0 0; font-size: 21px; font-weight: 600; color: var(--text-1); letter-spacing: 0.04em; }
.gate__sub { margin: 4px 0 0; font-size: 11px; color: var(--text-4); letter-spacing: 0.14em; }
.gate__hint { margin: 18px 0 0; font-size: 12px; line-height: 1.7; color: var(--text-4); text-align: left; }

.gate__form { margin-top: 16px; display: flex; flex-direction: column; gap: 12px; text-align: left; }
.field { display: flex; flex-direction: column; gap: 5px; }
.field span { font-size: 11px; color: var(--text-4); }
.field input {
  height: 38px;
  padding: 0 12px;
  border: 1px solid var(--line-strong);
  border-radius: 9px;
  background: var(--bg-panel);
  color: var(--text-1);
  font-size: 14px;
  outline: none;
  transition: border-color 0.16s var(--ease);
}
.field input:focus { border-color: var(--brand); }

.gate__error {
  margin: 0;
  padding: 8px 10px;
  border-radius: 8px;
  background: rgba(255, 90, 90, 0.14);
  color: #ff8a8a;
  font-size: 12px;
}

.gate__btn {
  height: 40px;
  margin-top: 4px;
  border: 0;
  border-radius: 999px;
  background: var(--brand-grad);
  color: var(--on-brand);
  font-size: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
  transition: background 0.16s var(--ease);
}
.gate__btn:hover:not(:disabled) { background: var(--brand-hover); }
.gate__btn:disabled { opacity: 0.6; cursor: default; }

.gate__foot { margin: 18px 0 0; font-size: 10px; color: var(--text-5); font-family: var(--font-num); }

.gate__switch { margin: 14px 0 0; font-size: 12px; color: var(--text-4); }
.gate__switch button {
  border: 0;
  background: none;
  color: var(--brand);
  font-size: 12px;
  cursor: pointer;
  padding: 0 2px;
}
.gate__switch button:hover { text-decoration: underline; }
</style>
