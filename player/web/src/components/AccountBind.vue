<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import CredentialImport from './CredentialImport.vue'
import { useAccounts, PROVIDER_META } from '../composables/useAccounts'
import type { Provider } from '../composables/useAccounts'

const emit = defineEmits<{
  bound: [provider: Provider]
  /** 打开「导入歌单」面板（汽水走分享链接，不需要凭证） */
  importLink: [provider: string]
}>()

const accounts = useAccounts()

/** 扫码的三个阶段，跟后端 state 一一对应 */
const STEPS = [
  { key: 'waiting', label: '等待扫码' },
  { key: 'scanned', label: '手机确认' },
  { key: 'success', label: '完成' },
]

const stepIndex = computed(() => {
  const s = accounts.state.value
  if (s === 'scanned') return 1
  if (s === 'success') return 2
  return 0
})

/** 网易云的两种登录方式 */
const mode = ref<'qr' | 'sms'>('qr')
const phone = ref('')
const smsCode = ref('')

async function submitSms() {
  if (!phone.value || !smsCode.value) return
  await accounts.verifySms(phone.value, smsCode.value, () => emit('bound', 'netease'))
}

/** 汽水不需要凭证，走分享链接；其它平台扫码失败时用 Cookie 兜底 */
const manualOpen = ref(false)
const manualProvider = ref<string>('netease')
const manualLabel = ref('网易云音乐')

function openManual(provider: string, label: string) {
  manualProvider.value = provider
  manualLabel.value = label
  manualOpen.value = true
}

onMounted(() => accounts.refresh())

async function startBind(provider: Provider) {
  mode.value = 'qr'
  phone.value = ''
  smsCode.value = ''
  await accounts.start(provider, () => emit('bound', provider))
}
</script>

<template>
  <div class="bind">
    <div class="bind__head">
      <p class="bind__hint">
        绑定后可以直接读取该平台的歌单，播放时自动去免费音源找无损版本
        <span v-if="accounts.boundCount.value">· 已绑 {{ accounts.boundCount.value }} 个</span>
      </p>
    </div>

    <ul class="list">
      <li v-for="a in accounts.accounts.value" :key="a.key" class="card" :class="{ 'card--on': a.bound }">
        <span class="card__badge" :style="{ background: PROVIDER_META[a.key].color }">
          {{ PROVIDER_META[a.key].label.slice(0, 1) }}
        </span>

        <div class="card__main">
          <div class="card__name">
            {{ a.label }}
            <span v-if="a.bound" class="card__tag">已绑定</span>
            <span v-else-if="a.via === 'wechat'" class="card__tag card__tag--via">经微信授权</span>
          </div>
          <div class="card__note">
            <template v-if="a.bound">{{ a.nickname || '已登录' }} · 可读取歌单</template>
            <template v-else-if="a.via === 'wechat'">微信绑定后已自动可用，无需单独扫码</template>
            <template v-else>{{ a.note }}</template>
          </div>
        </div>

        <button
          v-if="a.bound"
          class="btn btn--sm"
          @click="accounts.unbind(a.key)"
        >
          解绑
        </button>
        <span v-else-if="a.via === 'wechat'" class="card__ok">可用</span>
        <!-- 汽水：填了凭证才能在搜索里出现；不填也能用链接导入 -->
        <div v-else-if="a.key === 'soda'" class="card__actions">
          <button class="btn btn--sm" @click="emit('importLink', 'soda')">粘贴歌单链接</button>
          <button class="btn btn--sm btn--primary" @click="openManual('soda', '汽水音乐')">导入凭证</button>
        </div>
        <button v-else class="btn btn--sm btn--primary" @click="startBind(a.key)">
          扫码绑定
        </button>
      </li>
    </ul>

    <p class="foot-note">
      汽水音乐分两种用法：<br />
      · <b>粘贴歌单链接</b>：App 里「分享 → 复制链接」，粘进来就能整单导入，连音频一起解析，直接能播；<br />
      · <b>导入凭证</b>：想让它出现在<b>搜索结果</b>里必须填这个——汽水的搜索接口只认官方客户端的
      <code>X-Helios</code> / <code>X-Medusa</code> 签名，不填的话搜出来永远是空的。
    </p>

    <CredentialImport
      v-model="manualOpen"
      :provider="manualProvider"
      :label="manualLabel"
      @imported="accounts.refresh()"
    />

    <!-- 扫码浮层 -->
    <Teleport to="body">
      <Transition name="fade">
        <div v-if="accounts.active.value" class="mask" @click.self="accounts.cancel()">
          <div class="dialog">
            <button class="dialog__close" @click="accounts.cancel()">
              <AppIcon name="close" :size="16" />
            </button>

            <div class="dialog__title">绑定 {{ PROVIDER_META[accounts.active.value].label }}</div>

            <!-- 网易云扫码被风控（8821），给一个验证码通道 -->
            <div v-if="accounts.active.value === 'netease'" class="tabs">
              <button class="tabs__item" :class="{ 'tabs__item--on': mode === 'qr' }" @click="mode = 'qr'">
                扫码登录
              </button>
              <button class="tabs__item" :class="{ 'tabs__item--on': mode === 'sms' }" @click="mode = 'sms'">
                手机验证码
              </button>
            </div>

            <!-- 短信验证码表单 -->
            <div v-if="accounts.active.value === 'netease' && mode === 'sms'" class="sms">
              <input v-model="phone" class="sms__input" type="tel" maxlength="11" placeholder="手机号" />
              <div class="sms__row">
                <input v-model="smsCode" class="sms__input" type="tel" maxlength="6" placeholder="短信验证码"
                       @keydown.enter="submitSms" />
                <button
                  class="btn btn--sm"
                  :disabled="accounts.smsSending.value || accounts.smsCountdown.value > 0 || phone.length < 11"
                  @click="accounts.sendSms(phone)"
                >
                  {{ accounts.smsCountdown.value > 0 ? `${accounts.smsCountdown.value}s` : '发送验证码' }}
                </button>
              </div>
              <button class="btn btn--sm btn--primary sms__submit" :disabled="accounts.smsSending.value || !phone || !smsCode"
                      @click="submitSms">
                登录
              </button>
              <p v-if="accounts.smsMessage.value" class="sms__msg">{{ accounts.smsMessage.value }}</p>
              <p class="sms__note">
                网易云登录风控升级：扫码与第三方短信登录均可能返回 8821 / 10004。
                若短信登录失败，请点下方「改用 Cookie 绑定」：在 music.163.com 官网登录后，只需复制 MUSIC_U 的值粘贴即可，系统会自动验证。
              </p>
            </div>

            <template v-else>
              <!-- 三段式状态条：等待扫码 → 手机确认 → 完成 -->
              <ol class="steps">
                <li
                  v-for="(st, i) in STEPS"
                  :key="st.key"
                  class="steps__item"
                  :class="{
                    'steps__item--on': stepIndex === i,
                    'steps__item--done': stepIndex > i || accounts.state.value === 'success',
                  }"
                >
                  <span class="steps__dot">{{ stepIndex > i || accounts.state.value === 'success' ? '✓' : i + 1 }}</span>
                  <span class="steps__label">{{ st.label }}</span>
                </li>
              </ol>

              <p class="dialog__desc" :class="`desc--${accounts.state.value}`">{{ accounts.message.value }}</p>

              <div class="qr" :class="[`qr--${accounts.state.value}`]">
                <img v-if="accounts.qrImage.value" :src="accounts.qrImage.value" alt="登录二维码" />
                <div v-else class="qr__ph">
                  <span v-if="accounts.state.value === 'success'">✓</span>
                  <span v-else-if="['failed', 'error', 'denied', 'unsupported', 'blocked'].includes(accounts.state.value)">!</span>
                  <span v-else>…</span>
                </div>
                <!-- 已扫码时盖一层提示，避免用户以为没反应 -->
                <div v-if="accounts.state.value === 'scanned'" class="qr__scanned">
                  <AppIcon name="heart-fill" :size="22" />
                  <span>已扫码</span>
                </div>
                <!-- 被风控拒绝：这张码已经没用了，直接盖掉 -->
                <div v-else-if="accounts.state.value === 'blocked'" class="qr__scanned qr__scanned--bad">
                  <AppIcon name="close" :size="20" />
                  <span>扫码被拒绝</span>
                </div>
              </div>

              <p class="dialog__foot">用 {{ PROVIDER_META[accounts.active.value].app }} 扫描</p>
            </template>

            <div class="dialog__actions">
              <button
                v-if="mode === 'qr' && ['expired', 'failed', 'denied', 'unsupported', 'error', 'blocked'].includes(accounts.state.value)"
                class="btn btn--sm btn--primary"
                @click="startBind(accounts.active.value as Provider)"
              >
                重新出码
              </button>
              <button
                v-if="accounts.active.value === 'netease' && mode === 'qr'"
                class="btn btn--sm"
                @click="mode = 'sms'"
              >
                改用手机验证码
              </button>
              <button class="btn btn--sm" @click="openManual(accounts.active.value!, PROVIDER_META[accounts.active.value!].label)">
                改用 Cookie 绑定
              </button>
            </div>

            <details v-if="accounts.lastRaw.value" class="debug">
              <summary>卡住了？看下原始状态</summary>
              <code>{{ accounts.lastRaw.value }}</code>
            </details>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.bind__head { margin-bottom: 14px; }
.bind__title { margin: 0; font-size: 16px; color: var(--text-1); font-weight: 600; }
.bind__hint { margin: 6px 0 0; font-size: 12px; color: var(--text-4); }

.list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; max-width: 640px; }
.card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--bg-panel);
  transition: border-color 0.16s var(--ease);
}
.card--on { border-color: var(--line-strong); }
.card__badge {
  width: 34px;
  height: 34px;
  flex: none;
  border-radius: 8px;
  display: grid;
  place-items: center;
  color: #fff;
  font-size: 15px;
  font-weight: 600;
}
.card__main { flex: 1; min-width: 0; }
.card__name { display: flex; align-items: center; gap: 8px; font-size: 14px; color: var(--text-1); }
.card__tag {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 3px;
  background: rgba(91, 214, 162, 0.15);
  color: var(--ok);
}
.card__tag--via { background: var(--bg-hover); color: var(--text-4); }
.card__ok { font-size: 11px; color: var(--text-4); padding: 0 6px; }
.card__actions { display: flex; gap: 8px; flex: none; }

.foot-note {
  margin: 14px 0 0;
  max-width: 660px;
  font-size: 11px;
  line-height: 1.9;
  color: var(--text-5);
}
.foot-note code {
  font-family: var(--font-num);
  background: var(--bg-sunken);
  padding: 1px 4px;
  border-radius: 3px;
}
.card__note { font-size: 12px; color: var(--text-4); margin-top: 3px; }

.mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.35);
  display: grid;
  place-items: center;
  z-index: 960;
}
.dialog {
  position: relative;
  width: 330px;
  padding: 24px 22px 20px;
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  border: 1px solid var(--line);
  text-align: center;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.35);
}
.dialog__close {
  position: absolute;
  right: 12px;
  top: 12px;
  border: 0;
  background: none;
  color: var(--text-4);
  cursor: pointer;
}
.dialog__close:hover { color: var(--text-1); }
.dialog__title { font-size: 16px; color: var(--text-1); font-weight: 600; }
.dialog__desc { margin: 7px 0 16px; font-size: 12px; color: var(--text-3); line-height: 1.6; min-height: 34px; }
.qr {
  width: 196px;
  height: 196px;
  margin: 0 auto;
  border-radius: var(--radius);
  background: var(--bg-panel);
  display: grid;
  place-items: center;
  overflow: hidden;
}
.qr img { width: 100%; height: 100%; object-fit: contain; }
.qr__ph { font-size: 30px; color: var(--text-4); }
.dialog__foot { margin: 14px 0 0; font-size: 11px; color: var(--text-4); }

/* 三段式状态条 */
.steps {
  list-style: none;
  margin: 14px 0 10px;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}
.steps__item { display: flex; align-items: center; gap: 5px; font-size: 11px; color: var(--text-5); }
.steps__item + .steps__item::before {
  content: '';
  width: 14px;
  height: 1px;
  background: var(--line-strong);
  margin-right: 2px;
}
.steps__dot {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 1px solid var(--line-strong);
  display: grid;
  place-items: center;
  font-size: 9px;
  font-family: var(--font-num);
}
.steps__item--on { color: var(--brand); }
.steps__item--on .steps__dot { border-color: var(--brand); background: var(--brand-soft); color: var(--brand); }
.steps__item--done { color: var(--brand); }
.steps__item--done .steps__dot { border-color: var(--brand); background: var(--brand); color: #fff; }

/* 状态文案染上对应颜色，失败/成功一眼能分辨 */
.desc--failed, .desc--error, .desc--denied { color: var(--danger); }
.desc--expired { color: var(--warn); }
.desc--success { color: var(--ok); }
.desc--scanned { color: var(--brand); font-weight: 500; }

.qr { position: relative; }
.qr--scanned img { opacity: 0.35; filter: grayscale(0.4); }
.qr--success { box-shadow: 0 0 0 3px var(--brand-soft); }
.qr__scanned {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: var(--brand);
  font-size: 13px;
  font-weight: 600;
  background: rgba(255, 255, 255, 0.72);
}
.qr__scanned--bad { color: var(--danger); background: rgba(255, 255, 255, 0.86); }
.qr--blocked img { opacity: 0.25; filter: grayscale(1); }

.dialog__actions {
  margin-top: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.debug { margin-top: 14px; text-align: left; font-size: 11px; color: var(--text-5); }

/* 登录方式切换 */
.tabs {
  margin: 14px 0 4px;
  display: inline-flex;
  padding: 3px;
  border-radius: 999px;
  background: var(--bg-sunken);
}
.tabs__item {
  height: 26px;
  padding: 0 14px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--text-4);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.16s var(--ease);
}
.tabs__item--on { background: var(--bg-panel); color: var(--brand); box-shadow: var(--shadow-sm); }

/* 短信验证码表单 */
.sms { display: flex; flex-direction: column; gap: 9px; margin: 14px 0 4px; }
.sms__row { display: flex; gap: 8px; }
.sms__input {
  flex: 1;
  min-width: 0;
  height: 34px;
  padding: 0 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--text-1);
  font-size: 13px;
  outline: none;
}
.sms__input:focus { border-color: var(--brand); }
.sms__row .sms__input { flex: 1; }
.sms__submit { width: 100%; height: 34px; justify-content: center; }
.sms__msg { margin: 0; font-size: 11px; color: var(--danger); }
.sms__note { margin: 2px 0 0; font-size: 11px; line-height: 1.6; color: var(--text-5); }
.debug summary { cursor: pointer; }
.debug code {
  display: block;
  margin-top: 6px;
  padding: 6px 8px;
  border-radius: 4px;
  background: var(--bg-sunken);
  font-family: var(--font-num);
  word-break: break-all;
  line-height: 1.5;
}

.fade-enter-active,
.fade-leave-active { transition: opacity 0.2s var(--ease); }
.fade-enter-from,
.fade-leave-to { opacity: 0; }
</style>
