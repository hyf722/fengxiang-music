<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'

/**
 * 手机端「装到主屏」提示。
 *
 * 为什么需要：
 *  - iOS 只能在 Safari 里「分享 → 添加到主屏幕」，不装的话每次都要重新输地址，
 *    而且后台播放、锁屏控制这些能力在「标签页」里比在「已安装的 PWA」里更容易被系统打断。
 *  - 安卓用户多数已经有 APK，但没装的人从浏览器看也值得提示一句。
 *
 * 什么时候不显示：已经装过了（standalone）、用户点过「知道了」（记 7 天）。
 */
const KEY = 'nightdeck.installHintAt'
const HIDE_DAYS = 7

const dismissed = ref(readDismissed())
const showDetail = ref(false)

function readDismissed(): boolean {
  try {
    const at = Number(localStorage.getItem(KEY) || 0)
    return Boolean(at) && Date.now() - at < HIDE_DAYS * 86400_000
  } catch {
    return false
  }
}

function isStandalone(): boolean {
  if (typeof window === 'undefined') return false
  const ios = (window.navigator as unknown as { standalone?: boolean }).standalone
  return window.matchMedia?.('(display-mode: standalone)').matches || ios === true
}

const isIos = computed(() => {
  if (typeof navigator === 'undefined') return false
  const ua = navigator.userAgent
  // iPadOS 13+ 的 UA 和 macOS 一样，用触摸点数补一刀
  return /iPad|iPhone|iPod/.test(ua) || (ua.includes('Macintosh') && navigator.maxTouchPoints > 1)
})

const isSmallScreen = ref(typeof window !== 'undefined' && window.innerWidth <= 768)

const visible = computed(
  () => isSmallScreen.value && !isStandalone() && !dismissed.value,
)

function dismiss() {
  dismissed.value = true
  try {
    localStorage.setItem(KEY, String(Date.now()))
  } catch {
    /* 隐私模式忽略 */
  }
}

const steps = computed(() =>
  isIos.value
    ? ['在 Safari 里打开本页（微信/QQ 内置浏览器不行）', '点底部中间的「分享」按钮', '往下找到「添加到主屏幕」，点「添加」']
    : ['点浏览器右上角菜单（三个点）', '选「安装应用」或「添加到主屏幕」', '确认后桌面会出现图标'],
)
</script>

<template>
  <div v-if="visible" class="hint">
    <span class="hint__ico"><AppIcon name="download" :size="15" /></span>
    <p class="hint__text">
      <b>{{ isIos ? '装到主屏' : '装成应用' }}</b>
      <span>，全屏使用、锁屏也能继续放</span>
    </p>
    <button class="hint__more" @click="showDetail = true">怎么做</button>
    <button class="hint__close" title="不再提示" @click="dismiss">
      <AppIcon name="close" :size="13" />
    </button>

    <!-- 注意：.hint 上有 backdrop-filter，会给内部 position:fixed 造一个新的包含块，
         所以弹层必须 Teleport 到 body，否则只会在提示条那一小块里铺开 -->
    <Teleport to="body">
      <Transition name="fade">
        <div v-if="showDetail" class="sheet" @click.self="showDetail = false">
          <div class="sheet__box">
            <h3 class="sheet__title">把蜂享音乐装到桌面</h3>
            <ol class="sheet__steps">
              <li v-for="(s, i) in steps" :key="i">{{ s }}</li>
            </ol>
            <p class="sheet__tip">
              装好之后从桌面图标打开：没有地址栏、状态栏和界面同色，锁屏后音乐继续播放，锁屏上能看歌名和封面。
            </p>
            <div class="sheet__acts">
              <button class="btn btn--sm" @click="dismiss">我知道了</button>
              <button class="btn btn--sm btn--primary" @click="showDetail = false">先看看</button>
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.hint {
  position: fixed;
  left: 10px;
  right: 10px;
  /* 浮在迷你播放条 + 标签栏上方 */
  bottom: calc(var(--mobile-player-h) + var(--tabbar-h) + env(safe-area-inset-bottom, 0px) + 8px);
  z-index: 850;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: rgba(28, 28, 28, 0.96);
  backdrop-filter: blur(14px);
  box-shadow: var(--shadow);
}

.hint__ico {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex: none;
  border-radius: 7px;
  background: var(--brand-soft);
  color: var(--brand);
}

.hint__text {
  margin: 0;
  flex: 1;
  min-width: 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--text-3);
}
.hint__text b { color: var(--text-1); font-weight: 600; }

.hint__more {
  flex: none;
  height: 26px;
  padding: 0 10px;
  border: 0;
  border-radius: 999px;
  background: var(--brand-soft);
  color: var(--brand);
  font-size: 12px;
  cursor: pointer;
}

.hint__close {
  flex: none;
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--text-4);
  cursor: pointer;
}

/* 说明弹层 */
.sheet {
  position: fixed;
  inset: 0;
  z-index: 900;
  display: flex;
  align-items: flex-end;
  background: rgba(0, 0, 0, 0.55);
}
.sheet__box {
  width: 100%;
  padding: 20px 18px calc(20px + env(safe-area-inset-bottom, 0px));
  border-radius: 16px 16px 0 0;
  background: var(--bg-panel);
  border-top: 1px solid var(--line);
}
.sheet__title { margin: 0 0 12px; font-size: 16px; color: var(--text-1); }
.sheet__steps {
  margin: 0 0 12px;
  padding-left: 18px;
  font-size: 13px;
  line-height: 1.9;
  color: var(--text-3);
}
.sheet__tip {
  margin: 0 0 16px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--text-4);
}
.sheet__acts { display: flex; justify-content: flex-end; gap: 8px; }

.fade-enter-active,
.fade-leave-active { transition: opacity 0.18s var(--ease); }
.fade-enter-from,
.fade-leave-to { opacity: 0; }
</style>
