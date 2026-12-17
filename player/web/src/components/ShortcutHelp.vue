<script setup lang="ts">
import AppIcon from './AppIcon.vue'

const open = defineModel<boolean>({ default: false })

const GROUPS: { title: string; items: [string, string][] }[] = [
  {
    title: '播放',
    items: [
      ['空格', '播放 / 暂停'],
      ['← →', '后退 / 前进 5 秒'],
      ['Ctrl + ← →', '上一首 / 下一首'],
      ['↑ ↓', '音量增减'],
      ['M', '静音切换'],
      ['R', '切换播放模式'],
    ],
  },
  {
    title: '界面',
    items: [
      ['/', '聚焦搜索框'],
      ['L', '打开 / 关闭歌词页'],
      ['Q', '打开 / 关闭播放队列'],
      ['Esc', '关闭当前弹层'],
      ['?', '显示这个帮助'],
    ],
  },
  {
    title: '鼠标',
    items: [
      ['双击行', '播放这首歌'],
      ['右键行', '更多操作（下一首播放 / 加歌单 / 下载）'],
      ['Shift + 点歌单', '重新匹配该歌单'],
    ],
  },
]
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="open" class="mask" @click.self="open = false">
        <div class="panel">
          <header class="panel__head">
            <span class="panel__title">键盘快捷键</span>
            <button class="icon-btn" @click="open = false"><AppIcon name="close" :size="16" /></button>
          </header>

          <div class="grid">
            <section v-for="g in GROUPS" :key="g.title" class="group">
              <h3 class="group__title">{{ g.title }}</h3>
              <ul>
                <li v-for="[key, desc] in g.items" :key="key">
                  <kbd>{{ key }}</kbd>
                  <span>{{ desc }}</span>
                </li>
              </ul>
            </section>
          </div>

          <p class="hint">在输入框里打字时快捷键不生效，按 Esc 退出输入再操作。</p>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  z-index: 975;
  background: rgba(0, 0, 0, 0.42);
  display: grid;
  place-items: center;
}
.panel {
  width: 560px;
  max-height: 82vh;
  overflow-y: auto;
  padding: 18px 20px 16px;
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-lg);
}
.panel__head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14px; }
.panel__title { font-size: 16px; font-weight: 600; color: var(--text-1); }

.grid { display: flex; flex-direction: column; gap: 18px; }
.group__title {
  margin: 0 0 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-4);
  letter-spacing: 0.04em;
}
.group ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 7px; }
.group li { display: flex; align-items: baseline; gap: 12px; font-size: 13px; color: var(--text-2); }

kbd {
  flex: none;
  min-width: 92px;
  padding: 2px 7px;
  border: 1px solid var(--line-strong);
  border-bottom-width: 2px;
  border-radius: 4px;
  background: var(--bg-sunken);
  color: var(--text-3);
  font-family: var(--font-num);
  font-size: 11px;
  text-align: center;
}

.hint { margin: 16px 0 0; font-size: 11px; color: var(--text-5); }

.fade-enter-active,
.fade-leave-active { transition: opacity 0.18s var(--ease); }
.fade-enter-from,
.fade-leave-to { opacity: 0; }
</style>
