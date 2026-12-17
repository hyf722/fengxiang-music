<script setup lang="ts">
import { ref } from 'vue'
import AppIcon from './AppIcon.vue'

const model = defineModel<string>({ default: '' })
const emit = defineEmits<{ submit: [q: string]; clear: [] }>()

const focused = ref(false)

function onSubmit() {
  emit('submit', model.value)
}

/** × 不只是清空输入框，也顺手把上一次的结果收起来 */
function onClear() {
  model.value = ''
  emit('clear')
}
</script>

<template>
  <div class="search" :class="{ 'search--focus': focused }">
    <AppIcon name="search" :size="15" />
    <input
      v-model="model"
      class="search__input"
      type="search"
      :placeholder="focused ? '搜索歌曲、歌手，或粘贴汽水/网易云歌单链接' : '搜索歌曲、歌手'"
      @focus="focused = true"
      @blur="focused = false"
      @keydown.enter="onSubmit"
    />
    <button v-if="model" class="search__clear" @click="onClear">
      <AppIcon name="close" :size="12" />
    </button>
    <button class="search__btn" @click="onSubmit">搜索</button>
  </div>
</template>

<style scoped>
.search {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 280px;
  height: 34px;
  padding: 0 4px 0 13px;
  border-radius: 999px;
  background: var(--bg-hover);
  border: 1px solid transparent;
  color: var(--text-4);
  transition: border-color 0.18s var(--ease), background 0.18s var(--ease), width 0.22s var(--ease);
}
.search--focus {
  border-color: var(--brand);
  background: var(--bg-panel);
  width: 340px;
  color: var(--brand);
}
.search__input {
  flex: 1;
  min-width: 0;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--text-1);
  font-size: 13px;
}
.search__input::placeholder { color: var(--text-4); }
.search__input::-webkit-search-cancel-button { display: none; }
.search__clear {
  border: 0;
  background: none;
  color: var(--text-4);
  cursor: pointer;
  padding: 2px;
  display: grid;
  place-items: center;
}
.search__clear:hover { color: var(--text-3); }
.search__btn {
  height: 26px;
  padding: 0 14px;
  border: 0;
  border-radius: 999px;
  background: var(--brand);
  color: var(--on-brand);
  font-size: 12px;
  cursor: pointer;
  transition: background 0.16s var(--ease);
}
.search__btn:hover { background: var(--brand-hover); }

/* 手机上搜索框吃掉顶栏剩余宽度，按钮收窄，避免溢出 */
@media (max-width: 768px) {
  .search,
  .search--focus {
    width: 100%;
    height: 32px;
    padding-left: 11px;
  }
  .search__input { font-size: 12px; }
  .search__btn { height: 24px; padding: 0 11px; flex: none; }
}
</style>
