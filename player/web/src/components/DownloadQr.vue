<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'

/**
 * 客户端下载卡片。
 *
 * 二维码由服务端 /qr.svg 现画（qrcode 库，SVG 无位图），
 * 目标地址取当前站点的 /install，换域名不用改代码。
 *
 * 手机上显示二维码没意义（自己扫自己屏幕），装进安卓壳里更是多余，
 * 所以外层用 show 控制，由使用方决定什么时候出现。
 */
withDefaults(defineProps<{ compact?: boolean }>(), { compact: false })

const qrSrc = computed(() => `/qr.svg?d=${encodeURIComponent(`${location.origin}/install`)}`)
const failed = ref(false)
</script>

<template>
  <div class="dl" :class="{ 'dl--compact': compact }">
    <div class="dl__box">
      <img
        v-if="!failed"
        class="dl__qr"
        :src="qrSrc"
        alt="扫码下载安卓客户端"
        @error="failed = true"
      />
      <div v-else class="dl__qr dl__qr--fail">二维码加载失败</div>
    </div>

    <div class="dl__side">
      <p class="dl__title"><AppIcon name="download" :size="13" />安卓客户端</p>
      <p v-if="compact" class="dl__hint">手机扫码，打开后点下载即可安装。</p>
      <p v-else class="dl__hint">手机扫左边的码，打开后点「下载安卓客户端」安装。</p>
      <a class="dl__link" href="/app.apk" download>直接下载 APK</a>
      <p class="dl__hint dl__hint--dim">
        <template v-if="compact">iPhone 用 Safari 打开本页，添加到主屏幕即可</template>
        <template v-else>iPhone：Safari 打开本页 → 分享 → 添加到主屏幕</template>
      </p>
    </div>
  </div>
</template>

<style scoped>
.dl { display: flex; gap: 16px; align-items: flex-start; }
.dl--compact { gap: 12px; }

.dl__box {
  flex: none;
  padding: 6px;
  /* QR 必须落在白底上：暗色主题下透明底的黑色码在深色面板上几乎扫不出来 */
  background: #fff;
  border: 1px solid #fff;
  border-radius: 10px;
  box-shadow: 0 0 0 1px rgba(255, 255, 255, .12);
}
.dl__qr {
  display: block;
  width: 120px;
  height: 120px;
  background: #fff;
}
.dl--compact .dl__qr { width: 112px; height: 112px; }
.dl__qr--fail {
  display: grid;
  place-items: center;
  font-size: 10px;
  color: var(--text-5);
  text-align: center;
}

.dl__side { min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.dl__title {
  margin: 0;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-1);
  display: flex;
  align-items: center;
  gap: 5px;
}
.dl__hint { margin: 0; font-size: 12px; line-height: 1.6; color: var(--text-4); }
.dl__hint--dim { color: var(--text-5); margin-top: 2px; }
.dl__link { font-size: 12px; color: var(--brand); text-decoration: none; }
.dl__link:hover { text-decoration: underline; }
</style>
