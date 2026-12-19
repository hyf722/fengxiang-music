<script setup lang="ts">
import AppIcon from './AppIcon.vue'
import { useFavorites } from '../composables/useFavorites'

const props = defineProps<{
  view: string
}>()

const emit = defineEmits<{
  navigate: [view: 'discover' | 'search' | 'hires' | 'favorite' | 'library' | 'account']
}>()

const favs = useFavorites()
const favCount = favs.count

const TABS = [
  { key: 'discover' as const, label: '发现', icon: 'disc' as const },
  { key: 'search' as const, label: '搜索', icon: 'search' as const },
  { key: 'hires' as const, label: '高规格', icon: 'wave' as const },
  { key: 'favorite' as const, label: '喜欢', icon: 'heart' as const },
  { key: 'library' as const, label: '歌单', icon: 'list' as const },
  { key: 'account' as const, label: '我的', icon: 'user' as const },
]

/** 歌单页、本地歌单页在移动端归到「发现」下 */
const activeKey = (key: string) =>
  props.view === key ||
  (key === 'library' && (props.view === 'playlist' || props.view === 'local' || props.view === 'public'))
</script>

<template>
  <nav class="tabbar">
    <button
      v-for="t in TABS"
      :key="t.key"
      class="tab"
      :class="{ 'tab--on': activeKey(t.key) }"
      @click="emit('navigate', t.key)"
    >
      <span class="tab__icon">
        <AppIcon :name="t.icon" :size="19" />
        <span v-if="t.key === 'favorite' && favCount" class="tab__dot"></span>
      </span>
      <span class="tab__label">{{ t.label }}</span>
    </button>
  </nav>
</template>

<style scoped>
.tabbar {
  display: none;
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 800;
  height: calc(var(--tabbar-h) + env(safe-area-inset-bottom, 0px));
  padding-bottom: env(safe-area-inset-bottom, 0px);
  background: rgba(18, 18, 18, 0.94);
  backdrop-filter: saturate(180%) blur(12px);
  border-top: 1px solid var(--line);
}

.tab {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  border: 0;
  background: none;
  color: var(--text-4);
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  padding: 0;
}
.tab__icon { position: relative; display: grid; place-items: center; }
.tab__label { font-size: 10px; letter-spacing: 0.02em; }
.tab--on { color: var(--brand); }
.tab--on .tab__label { font-weight: 500; }

.tab__dot {
  position: absolute;
  top: -1px;
  right: -3px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--brand);
}

@media (max-width: 768px) {
  .tabbar { display: flex; }
}
</style>
