<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import AdminInvite from './AdminInvite.vue'
import { useSettings } from '../composables/useSettings'
import { useSearch } from '../composables/useSearch'
import { useToast } from '../composables/useToast'
import { useAuth } from '../composables/useAuth'
import { useAudioQuality, AUDIO_QUALITY_OPTIONS } from '../composables/useAudioQuality'
import type { AudioQualityMode } from '../composables/useAudioQuality'
import { api } from '../api'
import DownloadQr from './DownloadQr.vue'

const open = defineModel<boolean>({ default: false })

const store = useSettings()
const search = useSearch()
const auth = useAuth()
const audioQuality = useAudioQuality()
function onQualityChange(value: string) {
  audioQuality.setQuality(value as AudioQualityMode)
}
const { push } = useToast()

const host = computed(() => location.host)
const fileInput = ref<HTMLInputElement | null>(null)
const confirmingClear = ref(false)

/** 退出登录：后端清 token，界面会自动回到登录页 */
async function doLogout() {
  open.value = false
  await auth.logout()
  push('已退出登录')
}

/** 协议页在服务端是静态页面，直接新窗口打开 */
function openLegal(path: string) {
  window.open(path, '_blank', 'noopener')
}

/**
 * 下载二维码。
 *
 * 只在桌面浏览器里显示——手机上扫自己屏幕上的码没有意义，
 * 装在安卓壳里时（window.ShiyinHost 存在）也不需要。
 */
const isApp = typeof window !== 'undefined' && 'ShiyinHost' in window
const isNarrow = ref(typeof window !== 'undefined' ? window.innerWidth <= 768 : false)
const showQr = computed(() => !isApp && !isNarrow.value)

/** 自己改密码：改完所有设备下线，包括当前这台 */
async function changePassword() {
  const oldPwd = window.prompt('请输入当前密码：')
  if (!oldPwd) return
  const newPwd = window.prompt('设置新密码（至少 6 位）：')
  if (!newPwd) return
  if (newPwd.length < 6) {
    push('新密码至少 6 位', true)
    return
  }
  try {
    await api.changePassword(oldPwd, newPwd)
    open.value = false
    await auth.refresh()
    push('密码已修改，请用新密码重新登录')
  } catch (err) {
    push(err instanceof Error ? err.message : '修改失败', true)
  }
}

/**
 * 注销账号。
 *
 * 法律要求提供便捷的注销途径，但注销不可逆，所以要求输入密码确认——
 * 别人拿到你没锁屏的电脑也不能直接删号。
 */
const deleting = ref(false)
async function confirmDelete() {
  const pwd = window.prompt(
    '注销后账号、歌单、播放记录会被立即删除且无法恢复。\n请输入登录密码确认：',
  )
  if (!pwd) return
  deleting.value = true
  try {
    await api.deleteMe(pwd)
    open.value = false
    await auth.refresh()
    push('账号已注销')
  } catch (err) {
    push(err instanceof Error ? err.message : '注销失败', true)
  } finally {
    deleting.value = false
  }
}

watch(open, (on) => {
  if (on) {
    window.addEventListener('keydown', onKey)
    confirmingClear.value = false
  } else {
    window.removeEventListener('keydown', onKey)
  }
})
onUnmounted(() => window.removeEventListener('keydown', onKey))

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') open.value = false
}

function toggleMore(v: boolean) {
  store.set('moreSources', v)
  // 搜索模块自己也有记忆，两边保持一致
  search.moreSources.value = v
  localStorage.setItem('nightdeck.moreSources', v ? '1' : '0')
}

function doExport() {
  const { size } = store.exportBackup()
  push(`已导出备份（${(size / 1024).toFixed(1)} KB）`)
}

async function onFile(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    const { restored } = await store.importBackup(file)
    push(`已恢复 ${restored} 项数据，刷新页面后生效`)
  } catch (err) {
    push(`恢复失败：${(err as Error).message}`, true)
  } finally {
    input.value = ''
  }
}

function doClear() {
  if (!confirmingClear.value) {
    confirmingClear.value = true
    return
  }
  store.clearLocal()
  confirmingClear.value = false
  push('已清空本地数据，刷新页面后生效')
}
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="open" class="mask" @click.self="open = false">
        <div class="panel">
          <header class="head">
            <span class="head__title">设置</span>
            <button class="icon-btn" @click="open = false"><AppIcon name="close" :size="16" /></button>
          </header>

          <section class="group">
            <h3 class="group__title">搜索</h3>
            <label class="row quality-row">
              <span class="row__text">
                <span class="row__name">音质偏好</span>
                <span class="row__desc">对搜索、点播补源和歌单匹配生效。仅无损/仅 Hi-Res 会校验真实文件头，假无损不会放行；已打开的歌单可点「重新匹配」按新偏好重跑。</span>
              </span>
              <select
                class="quality-select"
                :value="audioQuality.quality.value"
                @change="onQualityChange(($event.target as HTMLSelectElement).value)"
              >
                <option v-for="o in AUDIO_QUALITY_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
              </select>
            </label>
            <p class="note">音质优先：多等几秒比较各源真实规格；仅 Hi-Res：只接受真实高于 CD 规格且通过校验的音源，结果可能更少。</p>
            <label class="row">
              <span class="row__text">
                <span class="row__name">默认开启「更多音源」</span>
                <span class="row__desc">多查 4 个第三方/聚合站，冷门歌更容易找到，代价是多等十几秒</span>
              </span>
              <input
                type="checkbox"
                class="switch"
                :checked="store.settings.value.moreSources"
                @change="toggleMore(($event.target as HTMLInputElement).checked)"
              />
            </label>
          </section>

          <section class="group">
            <h3 class="group__title">播放页</h3>
            <label class="row">
              <span class="row__text">
                <span class="row__name">歌词字号</span>
                <span class="row__desc">当前 {{ Math.round(store.settings.value.lyricScale * 100) }}%</span>
              </span>
              <input
                type="range"
                class="range"
                min="0.8"
                max="1.6"
                step="0.1"
                :value="store.settings.value.lyricScale"
                @input="store.set('lyricScale', Number(($event.target as HTMLInputElement).value))"
              />
            </label>
          </section>

          <section class="group">
            <h3 class="group__title">数据</h3>
            <p class="note">
              收藏、本地歌单、播放历史、搜索历史都只存在这台浏览器里。
              换电脑或清浏览器数据前导出一份，出问题能一键恢复（下载目录里的音频文件不包含在备份内）。
            </p>
            <div class="acts">
              <button class="btn btn--sm btn--primary" @click="doExport">
                <AppIcon name="download" :size="13" />导出备份
              </button>
              <button class="btn btn--sm" @click="fileInput?.click()">
                <AppIcon name="cloud" :size="13" />恢复备份
              </button>
              <button class="btn btn--sm" :class="{ 'btn--danger': confirmingClear }" @click="doClear">
                <AppIcon name="trash" :size="13" />
                {{ confirmingClear ? '再点一次确认清空' : '清空本地数据' }}
              </button>
              <input ref="fileInput" type="file" accept="application/json,.json" hidden @change="onFile" />
            </div>
            <p class="note note--dim">当前有 {{ store.backupCount.value }} 项数据</p>
          </section>

          <section class="group">
            <h3 class="group__title">账号</h3>
            <ul class="about">
              <li>
                <span>当前登录</span>
                <em>{{ auth.user.value?.name || '—' }}{{ auth.user.value?.role === 'owner' ? '（管理员）' : '' }}</em>
              </li>
              <li><span>后端</span><em>{{ host }}</em></li>
            </ul>
            <p class="note">
              每个人登录自己的账号，绑定自己的 QQ音乐 / 网易云，歌单互不可见。
              收藏和本地歌单存在各自的浏览器里。
            </p>
            <div class="acts">
              <button class="btn btn--sm" @click="doLogout">
                <AppIcon name="user" :size="13" />退出登录
              </button>
              <button class="btn btn--sm" @click="changePassword">修改密码</button>
              <button class="btn btn--sm" @click="openLegal('/terms')">用户协议</button>
              <button class="btn btn--sm" @click="openLegal('/privacy')">隐私政策</button>
              <button class="btn btn--sm btn--danger" @click="confirmDelete">注销账号</button>
            </div>
          </section>

          <!-- 只有管理员能看到邀请码和成员管理 -->
          <AdminInvite v-if="auth.user.value?.role === 'owner'" />

          <!-- 手机扫码装客户端。在 App 里或手机上打开时没必要显示 -->
          <section v-if="showQr" class="group">
            <h3 class="group__title">手机客户端</h3>
            <DownloadQr />
          </section>

          <section class="group">
            <h3 class="group__title">关于</h3>
            <ul class="about">
              <li><span>蜂享音乐</span><em>多源无损播放器 · 基于 musicdl</em></li>
              <li><span>快捷键</span><em>按 <kbd>?</kbd> 查看</em></li>
            </ul>
          </section>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  z-index: 976;
  background: rgba(0, 0, 0, 0.42);
  display: grid;
  place-items: center;
}
.panel {
  width: 560px;
  max-height: 84vh;
  overflow-y: auto;
  padding: 18px 22px 20px;
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-lg);
}
.head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.head__title { font-size: 16px; font-weight: 600; color: var(--text-1); }

.group { padding: 16px 0; border-top: 1px solid var(--line-soft); }
.group:first-of-type { border-top: 0; }

.group__title {
  margin: 0 0 12px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-4);
  letter-spacing: 0.04em;
}

.row { display: flex; align-items: center; gap: 16px; cursor: pointer; }
.row__text { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.row__name { font-size: 13px; color: var(--text-2); }
.row__desc { font-size: 11px; color: var(--text-5); line-height: 1.6; }
.quality-row { margin-bottom: 14px; }
.quality-select {
  flex: none;
  min-width: 108px;
  padding: 6px 8px;
  border-radius: 8px;
  border: 1px solid var(--line-strong);
  background: var(--bg-panel);
  color: var(--text-1);
  font-size: 12px;
}

.switch {
  flex: none;
  appearance: none;
  width: 38px;
  height: 22px;
  border-radius: 999px;
  background: var(--line-strong);
  position: relative;
  cursor: pointer;
  transition: background 0.18s var(--ease);
}
.switch::after {
  content: '';
  position: absolute;
  top: 2px;
  left: 2px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--bg-panel);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2);
  transition: transform 0.18s var(--ease);
}
.switch:checked { background: var(--brand); }
.switch:checked::after { transform: translateX(16px); }

.range { flex: none; width: 140px; accent-color: var(--brand); }

.note { margin: 0 0 12px; font-size: 11px; line-height: 1.8; color: var(--text-4); }
.note--dim { margin: 10px 0 0; color: var(--text-5); }

.acts { display: flex; flex-wrap: wrap; gap: 8px; }
.btn--danger { color: var(--danger); border-color: #f0c4c0; }

.about { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.about li { display: flex; gap: 12px; font-size: 12px; }
.about li span { width: 64px; flex: none; color: var(--text-4); }
.about li em { font-style: normal; color: var(--text-2); }
.about kbd {
  font-family: var(--font-num);
  border: 1px solid var(--line-strong);
  border-radius: 3px;
  padding: 0 4px;
  font-size: 11px;
  color: var(--text-3);
}

.fade-enter-active,
.fade-leave-active { transition: opacity 0.18s var(--ease); }
.fade-enter-from,
.fade-leave-to { opacity: 0; }
</style>
