<script setup lang="ts">
import AppIcon from './AppIcon.vue'
import { useLogin } from '../composables/useLogin'

const login = useLogin()
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="login.open.value" class="mask" @click.self="login.close()">
        <div class="dialog">
          <button class="dialog__close" @click="login.close()">
            <AppIcon name="close" :size="16" />
          </button>

          <div class="dialog__title">扫码登录</div>
          <p class="dialog__desc">{{ login.message.value }}</p>

          <div class="qr">
            <img v-if="login.qrImage.value" :src="login.qrImage.value" alt="登录二维码" />
            <div v-else class="qr__ph">
              <span v-if="login.state.value === 'success'">✓</span>
              <span v-else>…</span>
            </div>
          </div>

          <div v-if="login.state.value === 'success'" class="dialog__ok">登录成功</div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.35);
  display: grid;
  place-items: center;
  z-index: 950;
}
.dialog {
  position: relative;
  width: 340px;
  padding: 26px 24px 22px;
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
.dialog__title { font-size: 17px; color: var(--text-1); font-weight: 600; }
.dialog__desc { margin: 8px 0 18px; font-size: 12px; color: var(--text-3); line-height: 1.6; }
.qr {
  width: 200px;
  height: 200px;
  margin: 0 auto;
  border-radius: var(--radius);
  background: var(--bg-panel);
  display: grid;
  place-items: center;
  overflow: hidden;
}
.qr img { width: 100%; height: 100%; object-fit: contain; }
.qr__ph { font-size: 32px; color: var(--text-4); }
.dialog__ok { margin-top: 16px; color: var(--ok); font-size: 13px; }

.fade-enter-active,
.fade-leave-active { transition: opacity 0.2s var(--ease); }
.fade-enter-from,
.fade-leave-to { opacity: 0; }
</style>
