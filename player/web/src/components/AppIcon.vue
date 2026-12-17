<script setup lang="ts">
import { computed } from 'vue'
import { iconPaths } from './icons'
import type { IconName } from './icons'

const props = defineProps<{
  name: IconName
  size?: number
}>()

const path = computed(() => iconPaths[props.name])
const px = computed(() => props.size ?? 18)
</script>

<template>
  <svg class="icon" :width="px" :height="px" viewBox="0 0 24 24" aria-hidden="true">
    <path :d="path" />
  </svg>
</template>

<style scoped>
.icon {
  fill: currentColor;
  display: block;
  flex: none;
}
</style>
