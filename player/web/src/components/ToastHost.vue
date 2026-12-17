<script setup lang="ts">
import { useToast } from '../composables/useToast'

const { items } = useToast()
</script>

<template>
  <Teleport to="body">
    <TransitionGroup name="toast" tag="div" class="toast-host">
      <div v-for="t in items" :key="t.id" class="toast" :class="{ 'toast--err': t.error }">
        {{ t.text }}
      </div>
    </TransitionGroup>
  </Teleport>
</template>

<style scoped>
.toast-host {
  position: fixed;
  left: 50%;
  bottom: calc(var(--player-h) + 24px);
  transform: translateX(-50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  z-index: 900;
  pointer-events: none;
}
.toast {
  padding: 10px 18px;
  border-radius: 999px;
  background: rgba(38, 38, 38, 0.94);
  border: 1px solid transparent;
  color: #fff;
  font-size: 13px;
  box-shadow: var(--shadow-lg);
}
.toast--err {
  color: #fff;
  background: rgba(214, 60, 60, 0.96);
}
.toast-enter-active,
.toast-leave-active {
  transition: opacity 0.25s var(--ease), transform 0.25s var(--ease);
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(8px);
}
</style>
