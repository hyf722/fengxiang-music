<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  /** 0..1 */
  value: number
  disabled?: boolean
}>()

const emit = defineEmits<{
  seek: [ratio: number]
}>()

const pct = computed(() => `${Math.min(100, Math.max(0, props.value * 100))}%`)

/** 点击轨道直接跳转，符合音乐 App 习惯 */
function onTrackClick(e: MouseEvent) {
  if (props.disabled) return
  const el = e.currentTarget as HTMLElement
  const rect = el.getBoundingClientRect()
  emit('seek', (e.clientX - rect.left) / rect.width)
}
</script>

<template>
  <div class="bar" :class="{ 'bar--disabled': disabled }" @click="onTrackClick">
    <div class="bar__track">
      <div class="bar__fill" :style="{ width: pct }"></div>
      <div class="bar__thumb" :style="{ left: pct }"></div>
    </div>
  </div>
</template>

<style scoped>
.bar {
  flex: 1;
  height: 14px;
  display: flex;
  align-items: center;
  cursor: pointer;
}
.bar__track {
  position: relative;
  width: 100%;
  height: 3px;
  border-radius: 3px;
  background: #e4e4e4;
}
.bar__fill {
  position: absolute;
  left: 0;
  top: 0;
  height: 100%;
  border-radius: 3px;
  background: var(--brand);
  transition: width 0.08s linear;
}
.bar__thumb {
  position: absolute;
  top: 50%;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: var(--brand);
  transform: translate(-50%, -50%) scale(0);
  transition: transform 0.15s var(--ease);
  box-shadow: 0 1px 4px rgba(49, 194, 124, 0.4);
}
.bar:hover .bar__thumb { transform: translate(-50%, -50%) scale(1); }
.bar:hover .bar__fill { background: var(--brand-hover); }
.bar--disabled { cursor: default; opacity: 0.55; }
</style>
