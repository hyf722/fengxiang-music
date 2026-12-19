<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { useAccount } from '../composables/useAccount'
import { useFavorites } from '../composables/useFavorites'
import { useLocalPlaylists } from '../composables/useLocalPlaylists'
import { useAuth } from '../composables/useAuth'
import type { Provider } from '../composables/useAccounts'

const account = useAccount()
const favs = useFavorites()
const local = useLocalPlaylists()
const auth = useAuth()
/** 只有管理员能发布公共歌单 */
const isOwner = computed(() => auth.user.value?.role === 'owner')

const props = defineProps<{
  view: string
  /** 已发布为公共歌单的 id，用于显示按钮状态 */
  sharedIds?: string[]
}>()

const isShared = (id: string) => (props.sharedIds || []).includes(id)
/** 三元表达式直接 emit 会让 TS 推不出重载，拆成两个分支 */
function toggleShare(id: string) {
  if (isShared(id)) emit('unpublishLocal', id)
  else emit('publishLocal', id)
}

const emit = defineEmits<{
  opened: [provider: Provider, id: string, name: string, force: boolean]
  favorites: []
  bind: []
  navigate: [view: 'discover' | 'search' | 'hires' | 'playlist' | 'favorite' | 'account' | 'downloads']
  openLocal: [id: string]
  createLocal: []
  renameLocal: [id: string, name: string]
  removeLocal: [id: string]
  publishLocal: [id: string]
  unpublishLocal: [id: string]
}>()

/** 就地重命名：记住正在编辑哪一项 */
const editingId = ref('')
const draft = ref('')

function startRename(id: string, name: string) {
  editingId.value = id
  draft.value = name
  nextTick(() => {
    const el = document.querySelector<HTMLInputElement>('.playlists__input')
    el?.focus()
    el?.select()
  })
}

function commitRename(id: string) {
  if (editingId.value !== id) return
  const name = draft.value.trim()
  editingId.value = ''
  if (name) emit('renameLocal', id, name)
}

function cancelRename() {
  editingId.value = ''
}

/** 删除歌单要确认一下——里面可能存了几十首歌 */
function askRemove(id: string, name: string) {
  if (window.confirm(`删除歌单「${name}」？里面的歌曲不会从收藏里移除。`)) {
    emit('removeLocal', id)
  }
}

/** 已绑定的平台，只列出有会话的 */
const boundProviders = computed(() => {
  const sessions = account.sessions.value
  const out: { key: Provider; label: string }[] = []
  if (sessions.wechat || sessions.qq) out.push({ key: (sessions.wechat ? 'wechat' : 'qq') as Provider, label: 'QQ音乐' })
  if (sessions.netease) out.push({ key: 'netease', label: '网易云' })
  if (sessions.bilibili) out.push({ key: 'bilibili', label: 'B站' })
  return out
})
</script>

<template>
  <aside class="sidebar">
    <div class="brand">
      <img class="brand__logo" src="/logo.svg" alt="蜂享音乐" width="32" height="32" />
      <span class="brand__text">
        <span class="brand__name">蜂享音乐</span>
        <span class="brand__sub">多源无损</span>
      </span>
    </div>

    <!-- 主导航 -->
    <nav class="nav">
      <button class="nav__item" :class="{ 'nav__item--on': props.view === 'discover' }" @click="emit('navigate', 'discover')">
        <AppIcon name="disc" :size="17" />
        <span>发现音乐</span>
      </button>
      <button class="nav__item" :class="{ 'nav__item--on': props.view === 'search' }" @click="emit('navigate', 'search')">
        <AppIcon name="search" :size="17" />
        <span>搜索</span>
      </button>
      <button
        class="nav__item nav__item--hires"
        :class="{ 'nav__item--on': props.view === 'hires' }"
        title="高规格在线音乐 · 真无损 / Hi-Res 在线入口"
        @click="emit('navigate', 'hires')"
      >
        <AppIcon name="wave" :size="17" />
        <span>高规格音乐</span>
      </button>
      <button class="nav__item" :class="{ 'nav__item--on': props.view === 'favorite' }" @click="emit('navigate', 'favorite')">
        <AppIcon name="heart" :size="17" />
        <span>我喜欢</span>
        <span v-if="favs.count.value" class="nav__count">{{ favs.count.value }}</span>
      </button>
      <button class="nav__item" :class="{ 'nav__item--on': props.view === 'downloads' }" @click="emit('navigate', 'downloads')">
        <AppIcon name="download" :size="17" />
        <span>下载中心</span>
      </button>
      <button class="nav__item" :class="{ 'nav__item--on': props.view === 'account' }" @click="emit('navigate', 'account')">
        <AppIcon name="user" :size="17" />
        <span>我的账号</span>
      </button>
    </nav>

    <!-- 本地歌单：自己建的，和账号无关 -->
    <div class="section">
      <div class="section__title">
        <span>我的歌单</span>
        <button class="section__refresh" title="新建歌单" @click="emit('createLocal')">
          <AppIcon name="plus" :size="13" />
        </button>
      </div>

      <ul v-if="local.playlists.value.length" class="playlists">
        <li
          v-for="p in local.playlists.value"
          :key="p.id"
          class="playlists__item"
          :class="{ 'playlists__item--on': props.view === 'local' && local.activeId.value === p.id }"
          :title="`${p.name}（${p.tracks.length} 首）`"
          @click="editingId !== p.id && emit('openLocal', p.id)"
        >
          <AppIcon name="list" :size="14" />

          <!-- 重命名：就地变成输入框 -->
          <input
            v-if="editingId === p.id"
            ref="renameInput"
            v-model="draft"
            class="playlists__input"
            maxlength="24"
            @click.stop
            @keydown.enter.prevent="commitRename(p.id)"
            @keydown.esc.prevent="cancelRename"
            @blur="commitRename(p.id)"
          />
          <span v-else class="ellipsis">{{ p.name }}</span>

          <template v-if="editingId !== p.id">
            <span class="playlists__count">{{ p.tracks.length }}</span>
            <span class="playlists__acts">
              <button class="mini" title="重命名" @click.stop="startRename(p.id, p.name)">
                <AppIcon name="edit" :size="11" />
              </button>
              <button
                v-if="isOwner"
                class="mini"
                :title="isShared(p.id) ? '取消发布' : '发布到发现页，所有人可取用'"
                @click.stop="toggleShare(p.id)"
              >
                <AppIcon :name="isShared(p.id) ? 'check' : 'cloud'" :size="11" />
              </button>
              <button class="mini mini--danger" title="删除歌单" @click.stop="askRemove(p.id, p.name)">
                <AppIcon name="trash" :size="11" />
              </button>
            </span>
          </template>
        </li>
      </ul>
      <p v-else class="side-hint side-hint--tight">还没有，点上面的 + 新建</p>
    </div>

    <!-- 平台歌单：绑定账号后才有 -->
    <div class="section">
      <div class="section__title">
        <span>平台歌单</span>
        <button
          v-if="account.loggedIn.value"
          class="section__refresh"
          title="刷新歌单"
          @click="account.loadPlaylists(account.activeProvider.value)"
        >
          <AppIcon name="refresh" :size="13" />
        </button>
      </div>

      <template v-if="account.loggedIn.value">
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

        <p v-if="account.playlistsLoading.value" class="side-hint">读取歌单中…</p>
        <ul v-else class="playlists">
          <li
            v-for="p in account.playlists.value"
            :key="p.id"
            class="playlists__item"
            :class="{ 'playlists__item--on': props.view === 'playlist' && account.playlistName.value === p.name }"
            :title="`${p.name}（${p.count} 首）· Shift+点击可重新匹配`"
            @click="emit('opened', account.activeProvider.value, p.id, p.name, ($event as MouseEvent).shiftKey)"
          >
            <AppIcon name="list" :size="14" />
            <span class="ellipsis">{{ p.name }}</span>
            <span class="playlists__count">{{ p.count }}</span>
          </li>
        </ul>
        <p v-if="!account.playlistsLoading.value && !account.playlists.value.length" class="side-hint">
          这个平台没有可见歌单
        </p>
      </template>

      <div v-else class="login-box">
        <p class="side-hint">绑定账号后同步你的歌单</p>
        <button class="btn btn--primary btn--sm login-btn" @click="emit('bind')">去绑定账号</button>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: var(--sidebar-w);
  flex: none;
  background: var(--bg-sidebar);
  border-right: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  padding-bottom: 12px;
}

/* 手机上没有侧栏：导航交给底部标签栏，品牌交给顶栏 */
@media (max-width: 768px) {
  .sidebar { display: none; }
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 18px 18px 16px;
}
.brand__logo {
  width: 32px;
  height: 32px;
  flex: none;
  border-radius: 8px;
  display: block;
}
.brand__text { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.brand__name { font-size: 15px; font-weight: 600; color: var(--text-1); letter-spacing: 0.04em; }
.brand__sub { font-size: 10px; color: var(--text-4); letter-spacing: 0.14em; }

.nav { display: flex; flex-direction: column; gap: 2px; padding: 0 10px 8px; }
.nav__item {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 38px;
  padding: 0 12px;
  border: 0;
  border-radius: var(--radius);
  background: transparent;
  color: var(--text-3);
  font-size: 13px;
  cursor: pointer;
  text-align: left;
  transition: background 0.16s var(--ease), color 0.16s var(--ease);
}
.nav__item:hover { background: var(--bg-hover); color: var(--text-2); }
.nav__item--on { background: var(--brand-soft); color: var(--brand); font-weight: 500; }
.nav__item--hires { color: #d8ad69; }
.nav__item--hires:hover { color: #f0cd8a; background: rgba(224,166,60,.08); }
.nav__item--hires.nav__item--on { color: #f0cd8a; background: rgba(224,166,60,.13); }
.nav__count { margin-left: auto; font-size: 11px; color: var(--text-4); }

.section { margin-top: 6px; }
.section__title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 18px;
  font-size: 11px;
  color: var(--text-4);
}
.section__refresh { border: 0; background: none; color: var(--text-5); cursor: pointer; padding: 2px; }
.section__refresh:hover { color: var(--brand); }

.providers { display: flex; flex-wrap: wrap; gap: 5px; padding: 0 14px 8px; }
.providers__item {
  height: 22px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--bg-panel);
  color: var(--text-4);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.16s var(--ease);
}
.providers__item:hover { color: var(--brand); border-color: var(--brand); }
.providers__item--on { color: #fff; background: var(--brand); border-color: var(--brand); }

.playlists { list-style: none; margin: 0; padding: 0 10px; }
.playlists__item {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 34px;
  padding: 0 8px;
  border-radius: var(--radius-sm);
  font-size: 13px;
  color: var(--text-3);
  cursor: pointer;
  transition: background 0.16s var(--ease), color 0.16s var(--ease);
}
.playlists__item:hover { background: var(--bg-hover); color: var(--text-2); }
.playlists__item--on { color: var(--brand); background: var(--brand-soft); }
.playlists__count { margin-left: auto; font-size: 11px; color: var(--text-5); }

/* 本地歌单的悬停操作：重命名 / 删除 */
.playlists__acts { display: none; margin-left: auto; gap: 2px; flex: none; }
.playlists__item:hover .playlists__acts { display: flex; }
.playlists__item:hover > .playlists__count:not(.playlists__count--platform) { display: none; }
.mini {
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  border-radius: 3px;
  background: transparent;
  color: var(--text-4);
  display: grid;
  place-items: center;
  cursor: pointer;
}
.mini:hover { background: var(--bg-panel); color: var(--brand); }
.mini--danger:hover { color: var(--danger); }

.playlists__input {
  flex: 1;
  min-width: 0;
  height: 22px;
  padding: 0 5px;
  border: 1px solid var(--brand);
  border-radius: 3px;
  background: var(--bg-panel);
  color: var(--text-1);
  font-size: 12px;
  outline: none;
}

.login-box { padding: 0 16px; display: flex; flex-direction: column; gap: 8px; }
.login-btn { width: 100%; }
.side-hint { padding: 0 18px; margin: 4px 0 6px; font-size: 12px; color: var(--text-4); }
.side-hint--tight { padding: 0 22px; font-size: 11px; color: var(--text-5); }
</style>
