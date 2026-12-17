<script setup lang="ts">
import AppIcon from './AppIcon.vue'
import { useSearchHistory } from '../composables/useSearchHistory'

const emit = defineEmits<{
  pick: [keyword: string]
}>()

const history = useSearchHistory()
</script>

<template>
  <section v-if="history.keywords.value.length" class="history">
    <div class="history__head">
      <span class="history__title">最近搜索</span>
      <button class="history__clear" @click="history.clear()">
        <AppIcon name="trash" :size="12" />清空
      </button>
    </div>
    <div class="history__list">
      <button
        v-for="k in history.keywords.value"
        :key="k"
        class="chip"
        @click="emit('pick', k)"
      >
        <span class="ellipsis">{{ k }}</span>
        <span class="chip__x" @click.stop="history.remove(k)">
          <AppIcon name="close" :size="10" />
        </span>
      </button>
    </div>
  </section>
</template>

<style scoped>
.history { margin-bottom: 22px; }
.history__head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.history__title { font-size: 12px; color: var(--text-4); }
.history__clear {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 0;
  background: none;
  color: var(--text-4);
  font-size: 11px;
  cursor: pointer;
  padding: 2px 4px;
}
.history__clear:hover { color: var(--danger); }

.history__list { display: flex; flex-wrap: wrap; gap: 8px; }
.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 200px;
  height: 28px;
  padding: 0 8px 0 13px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--bg-panel);
  color: var(--text-2);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.16s var(--ease);
}
.chip:hover { border-color: var(--brand); color: var(--brand); }
.chip__x {
  display: grid;
  place-items: center;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  color: var(--text-5);
}
.chip__x:hover { background: var(--bg-hover); color: var(--text-3); }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
