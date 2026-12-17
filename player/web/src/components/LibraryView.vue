<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import { useAccount } from '../composables/useAccount'
import { useFavorites } from '../composables/useFavorites'
import { useLocalPlaylists } from '../composables/useLocalPlaylists'
import type { Provider } from '../composables/useAccounts'

/**
 * 移动端「歌单」页。
 * 桌面端这些入口都在左侧栏：我喜欢 / 我的歌单 / 平台歌单。
 * 手机上侧栏是隐藏的，所以给一个整页版本。
 */
const emit = defineEmits<{
  favorites: []
  openLocal: [id: string]
  openPlatform: [provider: Provider, id: string, name: string]
  createLocal: []
  import: []
  bind: []
}>()

const account = useAccount()
const favs = useFavorites()
const local = useLocalPlaylists()

const localPlaylists = computed(() => local.playlists.value)
const platformPlaylists = computed(() => account.playlists.value)
const hasPlatform = computed(() => account.loggedIn.value)

const boundProviders = computed(() => {
  const sessions = account.sessions.value
  const out: { key: Provider; label: string }[] = []
  if (sessions.wechat || sessions.qq) {
    out.push({ key: (sessions.wechat ? 'wechat' : 'qq') as Provider, label: 'QQ音乐' })
  }
  if (sessions.netease) out.push({ key: 'netease', label: '网易云' })
  if (sessions.bilibili) out.push({ key: 'bilibili', label: 'B站' })
  return out
})
</script>

<template>
  <div class="library">
    <!-- 我喜欢的音乐 -->
    <button class="fav" @click="emit('favorites')">
      <span class="fav__ico"><AppIcon name="heart" :size="19" /></span>
      <span class="fav__main">
        <span class="fav__title">我喜欢的音乐</span>
        <span class="fav__sub">{{ favs.count.value }} 首</span>
      </span>
      <AppIcon name="chevron" :size="15" class="arrow" />
    </button>

    <!-- 我的歌单 -->
    <section class="block">
      <header class="block__head">
        <h2 class="block__title">
          我的歌单
          <em v-if="localPlaylists.length" class="block__num">{{ localPlaylists.length }}</em>
        </h2>
        <div class="block__acts">
          <button class="block__act" @click="emit('import')">
            <AppIcon name="cloud" :size="13" />导入
          </button>
          <button class="block__act" @click="emit('createLocal')">
            <AppIcon name="plus" :size="13" />新建
          </button>
        </div>
      </header>

      <ul v-if="localPlaylists.length" class="rows">
        <li v-for="p in localPlaylists" :key="p.id" class="row" @click="emit('openLocal', p.id)">
          <span class="row__ico"><AppIcon name="list" :size="15" /></span>
          <span class="row__main">
            <span class="row__title ellipsis">{{ p.name }}</span>
            <span class="row__sub">{{ p.tracks.length }} 首</span>
          </span>
          <AppIcon name="chevron" :size="14" class="arrow" />
        </li>
      </ul>
      <p v-else class="empty">还没有歌单。点「新建」建一个，或者把其它平台的分享链接粘进来导入。</p>
    </section>

    <!-- 平台歌单 -->
    <section class="block">
      <header class="block__head">
        <h2 class="block__title">平台歌单</h2>
        <button
          v-if="hasPlatform"
          class="block__act"
          :disabled="account.playlistsLoading.value"
          @click="account.loadPlaylists(account.activeProvider.value)"
        >
          <AppIcon name="refresh" :size="13" />刷新
        </button>
      </header>

      <template v-if="hasPlatform">
        <div v-if="boundProviders.length > 1" class="providers">
          <button
            v-for="p in boundProviders"
            :key="p.key"
            class="providers__item"
            :class="{ 'providers__item--on': account.activeProvider.value === p.key }"
            @click="account.loadPlaylists(p.key)"
          >
            {{ p.label }}
          </button>
        </div>

        <p v-if="account.playlistsLoading.value" class="empty">读取歌单中…</p>
        <ul v-else-if="platformPlaylists.length" class="rows">
          <li
            v-for="p in platformPlaylists"
            :key="p.id"
            class="row"
            @click="emit('openPlatform', account.activeProvider.value, p.id, p.name)"
          >
            <span class="row__ico"><AppIcon name="list" :size="15" /></span>
            <span class="row__main">
              <span class="row__title ellipsis">{{ p.name }}</span>
              <span class="row__sub">{{ p.count }} 首</span>
            </span>
            <AppIcon name="chevron" :size="14" class="arrow" />
          </li>
        </ul>
        <p v-else class="empty">这个平台没有可见歌单。</p>
      </template>

      <button v-else class="bind" @click="emit('bind')">
        <AppIcon name="cloud" :size="15" />绑定 QQ音乐 / 网易云，同步你的歌单
      </button>
    </section>
  </div>
</template>

<style scoped>
.library { display: flex; flex-direction: column; gap: 22px; padding-bottom: 8px; }

/* 我喜欢的音乐：品牌绿渐变卡 */
.fav {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 14px;
  border: 0;
  border-radius: var(--radius-lg);
  background: var(--brand-grad);
  color: var(--on-brand);
  cursor: pointer;
  text-align: left;
}
.fav__ico {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.16);
  flex: none;
}
.fav__main { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.fav__title { font-size: 15px; font-weight: 600; }
.fav__sub { font-size: 11.5px; opacity: 0.72; }

.block__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.block__title {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--text-1);
  display: flex;
  align-items: center;
  gap: 6px;
}
.block__num {
  font-style: normal;
  font-size: 11.5px;
  font-weight: 400;
  color: var(--text-4);
}
.block__acts { display: flex; gap: 8px; }
.block__act {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 26px;
  padding: 0 10px;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  background: transparent;
  color: var(--text-3);
  font-size: 12px;
  cursor: pointer;
}
.block__act:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.block__act:disabled { opacity: 0.5; cursor: default; }

.rows { list-style: none; margin: 0; padding: 0; }
.row {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 10px 6px;
  border-radius: var(--radius);
  cursor: pointer;
}
.row + .row { border-top: 1px solid var(--line-soft); }
.row:active { background: var(--bg-hover); }
.row__ico {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  background: var(--bg-hover);
  color: var(--text-3);
  flex: none;
}
.row__main { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.row__title { font-size: 13.5px; color: var(--text-1); }
.row__sub { font-size: 11.5px; color: var(--text-4); }
.arrow { color: var(--text-5); flex: none; }

.providers { display: flex; gap: 8px; margin-bottom: 10px; }
.providers__item {
  height: 26px;
  padding: 0 12px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: transparent;
  color: var(--text-3);
  font-size: 12px;
  cursor: pointer;
}
.providers__item--on {
  border-color: transparent;
  background: var(--brand-soft);
  color: var(--brand);
  font-weight: 500;
}

.bind {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  width: 100%;
  height: 42px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius);
  background: transparent;
  color: var(--text-3);
  font-size: 13px;
  cursor: pointer;
}
.bind:hover { border-color: var(--brand); color: var(--brand); }

.empty {
  margin: 4px 0 0;
  padding: 14px 6px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--text-4);
}
</style>
