<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef, watchEffect } from 'vue'
import SideBar from './components/SideBar.vue'
import SearchBar from './components/SearchBar.vue'
import TrackList from './components/TrackList.vue'
import SearchResult from './components/SearchResult.vue'
import SearchHistory from './components/SearchHistory.vue'
import DiscoverView from './components/DiscoverView.vue'
import HiResView from './components/HiResView.vue'
import DownloadsView from './components/DownloadsView.vue'
import ShortcutHelp from './components/ShortcutHelp.vue'
import SettingsDialog from './components/SettingsDialog.vue'
import DownloadQr from './components/DownloadQr.vue'
import PlaylistImport from './components/PlaylistImport.vue'
import PlaylistHeader from './components/PlaylistHeader.vue'
import AccountBind from './components/AccountBind.vue'
import PlayerBar from './components/PlayerBar.vue'
import LyricsPage from './components/LyricsPage.vue'
import QueuePanel from './components/QueuePanel.vue'
import MobileTabBar from './components/MobileTabBar.vue'
import LibraryView from './components/LibraryView.vue'
import InstallHint from './components/InstallHint.vue'
import ContextMenu from './components/ContextMenu.vue'
import VersionSheet from './components/VersionSheet.vue'
import AddToPlaylist from './components/AddToPlaylist.vue'
import ToastHost from './components/ToastHost.vue'
import AppIcon from './components/AppIcon.vue'
import { useSearch } from './composables/useSearch'
import { useSearchHistory } from './composables/useSearchHistory'
import { useAccount } from './composables/useAccount'
import { useDiscover } from './composables/useDiscover'
import { usePlayer } from './composables/usePlayer'
import { useFavorites } from './composables/useFavorites'
import { useVersions } from './composables/useVersions'
import { useResolve } from './composables/useResolve'
import { useHealth } from './composables/useHealth'
import { useAuth } from './composables/useAuth'
import LoginGate from './components/LoginGate.vue'
import { useLocalPlaylists } from './composables/useLocalPlaylists'
import { useToast } from './composables/useToast'
import { useSwipe } from './composables/useSwipe'
import type { Provider } from './composables/useAccounts'
import { api } from './api'
import type { RawTrack, Track } from './api'

const search = useSearch()
const searchHistory = useSearchHistory()
const account = useAccount()
const discover = useDiscover()
const player = usePlayer()
const favs = useFavorites()
const versions = useVersions()
const localStore = useLocalPlaylists()

/** 已发布为公共歌单的 id，用来给侧边栏按钮显示状态 */
const sharedIds = ref<string[]>([])

async function refreshShared() {
  try {
    const res = await api.sharedPlaylists()
    sharedIds.value = (res.playlists || []).map((x) => x.id)
  } catch {
    /* 未登录或网络问题就保持原样 */
  }
}

/** 管理员：把本地歌单发布给所有人 */
async function publishLocal(id: string) {
  const pl = localStore.playlists.value.find((x) => x.id === id)
  if (!pl) return
  try {
    await api.publishSharedPlaylist(pl as never)
    if (!sharedIds.value.includes(id)) sharedIds.value = [...sharedIds.value, id]
    push(`已发布《${pl.name}》，其他人能在发现页取用`)
  } catch (err) {
    push(`发布失败：${(err as Error).message}`, true)
  }
}

async function unpublishLocal(id: string) {
  try {
    await api.unpublishSharedPlaylist(id)
    sharedIds.value = sharedIds.value.filter((x) => x !== id)
    push('已取消发布')
  } catch (err) {
    push(`操作失败：${(err as Error).message}`, true)
  }
}
const health = useHealth()
const auth = useAuth()

function onUnauthorized() {
  auth.expire()
}
/** 登录后的初始化只跑一次（登录页填完会触发 watchEffect） */
let bootstrapped = false
// 需要在这里初始化一次：它负责把「匹配」「换链」两个钩子注册到播放器上，
// 只在 TrackList 里初始化的话，发现页的「最近播放」就会缺这套逻辑。
const resolve = useResolve()

/**
 * 搜索结果里点一首。
 *
 * 网易云/QQ 音乐这两个目录源只给歌单信息（没有直链），点的时候要先拿去
 * 免费音源匹配一条能放的，所以统一走 resolve.play 而不是直接 playTrack。
 */
function onPickSearch(t: Track) {
  void resolve.play(t, search.visible.value, (fresh) => search.replace(t.id, fresh))
}

/** 搜索/歌单里的曲目都进版本池，之后切版本才有得选 */
watchEffect(() => {
  if (search.tracks.value.length) versions.remember(search.tracks.value)
})
watchEffect(() => {
  if (account.playlistTracks.value.length) versions.remember(account.playlistTracks.value)
})
watchEffect(() => {
  if (favs.favorites.value.length) versions.remember(favs.favorites.value)
})

type View = 'discover' | 'search' | 'hires' | 'playlist' | 'favorite' | 'account' | 'local' | 'downloads' | 'public' | 'library'
/** 记住上次看的页面：刷新不该总是把人丢回发现页 */
const VIEW_KEY = 'nightdeck.view'
const LAST_VIEW = localStorage.getItem(VIEW_KEY) as View | null
const view = shallowRef<View>(LAST_VIEW && LAST_VIEW !== 'local' ? LAST_VIEW : 'discover')

/** 标签页标题跟着当前播放走，最小化后也能一眼看到在放什么 */
watchEffect(() => {
  const t = player.current.value
  document.title = t ? `${t.title}${t.artists ? ' - ' + t.artists : ''} · 蜂享音乐` : '蜂享音乐 · 多源无损播放器'
})
const showLyric = ref(false)
const showQueue = ref(false)
const showImport = ref(false)
/** 从搜索框粘进来的链接，交给导入面板自动填充 */
const pendingImportUrl = ref('')
const { push } = useToast()
const searchFilter = ref<'all' | 'lossless' | 'hires' | 'by-source'>('all')
const menuRef = ref<InstanceType<typeof ContextMenu> | null>(null)

/** 「添加到歌单」的目标曲目 */
const addTarget = shallowRef<Track | null>(null)
/** 批量加入时的整批曲目 */
const addBatch = shallowRef<Track[]>([])
const addOpen = ref(false)

/** 视图历史，供顶栏前进/后退 */
const backStack = shallowRef<View[]>([])
const forwardStack = shallowRef<View[]>([])

function go(next: View) {
  if (next === view.value) return
  backStack.value = [...backStack.value, view.value].slice(-20)
  forwardStack.value = []
  view.value = next
  try {
    localStorage.setItem(VIEW_KEY, next)
  } catch {
    /* 隐私模式下写不了 localStorage，不影响使用 */
  }
}

/** 侧栏点「搜索」：有结果就回到刚才那批，没有才露出历史落地页 */function goSearch() {
  // 以前是无条件 reset，结果切去「下载中心」再回来，搜索结果就没了。
  // 想重新搜直接改搜索框就行，不必靠清空来表达。
  go('search')
}

/** 搜索框右上角的 ×：清空输入，同时回到历史落地页 */
function onClearSearch() {
  search.reset()
  go('search')
}
function goBack() {
  const prev = backStack.value[backStack.value.length - 1]
  if (!prev) return
  backStack.value = backStack.value.slice(0, -1)
  forwardStack.value = [view.value, ...forwardStack.value]
  view.value = prev
}
function goForward() {
  const next = forwardStack.value[0]
  if (!next) return
  forwardStack.value = forwardStack.value.slice(1)
  backStack.value = [...backStack.value, view.value]
  view.value = next
}

/**
 * 安卓返回键 / 边缘右滑返回。
 *
 * 这个页面是单页应用，切换 view 不会产生浏览器历史，WebView 的
 * canGoBack() 永远是 false——不接管的话按返回会直接退出 App，
 * 而不是回到上一页。
 *
 * 做法：把「能不能后退」同步给原生壳，原生收到返回键先问壳外那层，
 * 没人处理才真正退出。桌面浏览器里 ShiyinHost 不存在，静默跳过。
 */
const canGoBack = computed(() => backStack.value.length > 0)

watchEffect(() => {
  const host = (window as unknown as { ShiyinHost?: { setCanGoBack?: (v: boolean) => void } })
    .ShiyinHost
  try {
    host?.setCanGoBack?.(canGoBack.value)
  } catch {
    /* 壳版本旧，忽略 */
  }
})

// 原生返回键调用这个：返回 true 表示网页自己消化了这次返回
;(window as unknown as { ShiyinBack?: () => boolean }).ShiyinBack = () => {
  if (showLyric.value) {
    showLyric.value = false
    return true
  }
  if (showQueue.value) {
    showQueue.value = false
    return true
  }
  if (!canGoBack.value) return false
  goBack()
  return true
}

/** 歌词是整页浮层，打开时收起队列，避免两层压在一起 */
function toggleLyric() {
  const next = !showLyric.value
  showLyric.value = next
  if (next) showQueue.value = false
}
function toggleQueue() {
  const next = !showQueue.value
  showQueue.value = next
}

const heading = computed(() => {
  if (view.value === 'discover') return '发现音乐'
  if (view.value === 'hires') return '高规格在线音乐'
  if (view.value === 'account') return '我的账号'
  if (view.value === 'playlist') return account.playlistName.value || '歌单'
  if (view.value === 'favorite') return '我喜欢的音乐'
  if (view.value === 'downloads') return '下载中心'
  if (view.value === 'library') return '我的歌单'
  if (view.value === 'local') return localStore.active.value?.name || '本地歌单'
  if (view.value === 'public') return publicView.value?.name || '歌单'
  return search.keyword.value ? `搜索「${search.keyword.value}」` : '搜索'
})

const subtitle = computed(() => {
  if (view.value === 'discover') return '不需要会员，直接听高音质'
  if (view.value === 'hires') return '只展示通过文件头校验的真无损 / Hi-Res 在线曲目'
  if (view.value === 'account') return '绑定多个平台，歌单一个入口全收'
  if (view.value === 'playlist') return ''
  if (view.value === 'favorite') return `${favs.count.value} 首`
  if (view.value === 'downloads') return '缓存在服务器上，换设备也能听'
  if (view.value === 'library') return '本地歌单和绑定平台同步过来的歌单'
  return search.progressText.value
})

const playlistTracks = computed<Track[]>(() => {
  if (view.value === 'playlist') return account.playlistTracks.value
  if (view.value === 'favorite') return favs.favorites.value
  if (view.value === 'local') return localStore.active.value?.tracks ?? []
  if (view.value === 'public') return publicView.value?.tracks ?? []
  return []
})

const busy = computed(() => search.phase.value === 'searching')

/** 汽水/网易云等平台的分享链接：粘到搜索框就直接走导入，而不是当关键词搜 */function looksLikeMusicLink(text: string): boolean {
  return /^https?:\/\//i.test(text.trim()) && /(qishui|douyin|music\.163|y\.qq|kuwo)/i.test(text)
}

function runSearch(q: string) {
  const text = q.trim()
  if (!text) return
  // 链接：交给导入流程（汽水能直接解析出可播放直链）
  if (looksLikeMusicLink(text)) {
    showImport.value = true
    pendingImportUrl.value = text
    search.keyword.value = ''
    go('discover')
    push('检测到分享链接，正在导入…')
    return
  }
  searchHistory.push(text)
  search.run(text)
  go('search')
  searchFilter.value = 'all'
}

function onPickKeyword(kw: string) {
  search.keyword.value = kw
  runSearch(kw)
}

const LAST_PLAYLIST_KEY = 'nightdeck.lastPlaylist'

function onOpenPlaylist(provider: Provider, id: string, name: string, force: boolean) {
  go('playlist')
  account.playlistName.value = name
  // 记下来：刷新时按这个把歌单重新打开，否则会停在一个空白歌单页
  try {
    localStorage.setItem(LAST_PLAYLIST_KEY, JSON.stringify({ provider, id, name }))
  } catch {
    /* 隐私模式忽略 */
  }
  account.openPlaylist(provider, { id, name, count: 0 }, force)
}

/** 公开歌单详情：发现页的分类歌单点进来的，走「先看列表再播放」 */
const publicView = shallowRef<{ provider: string; id: string; name: string; cover: string; tracks: Track[] } | null>(null)
const publicLoading = ref(false)

async function onOpenPublic(provider: string, id: string, name: string) {
  if (publicLoading.value) return
  publicLoading.value = true
  try {
    const { tracks } = await api.publicPlaylist(provider, id)
    const usable = tracks.filter((t) => t.title)
    if (!usable.length) {
      push('这个歌单是空的', true)
      return
    }
    publicView.value = { provider, id, name, cover: usable[0]?.cover || '', tracks: usable }
    go('public')
    // 首屏先预热几首，用户点下去时通常已经有可播链接；失败不影响点击时的正常匹配
    void resolve.prefetch(usable, (fresh, original) => {
      const pv = publicView.value
      if (!pv || pv.id !== id || pv.provider !== provider) return
      publicView.value = {
        ...pv,
        tracks: pv.tracks.map((t) => (t.id === original.id ? fresh : t)),
      }
    })
  } catch (err) {
    push(`打开歌单失败：${(err as Error).message}`, true)
  } finally {
    publicLoading.value = false
  }
}

/** 滚到底部时再要一批匹配：用户在看哪一段就先匹配哪一段 */
let lastMoreAt = 0

function onContentScroll(ev: Event) {
  if (view.value !== 'playlist') return
  if (account.matchRest.value <= 0) return
  const el = ev.target as HTMLElement
  if (!el) return
  const nearBottom = el.scrollTop + el.clientHeight >= el.scrollHeight - 400
  if (!nearBottom) return
  // 滚动事件很密，2 秒内不重复请求
  const now = Date.now()
  if (now - lastMoreAt < 2000) return
  lastMoreAt = now
  void account.requestMoreMatches()
}

/** 刷新后恢复上次打开的平台歌单 */async function restoreLastPlaylist() {
  let saved: { provider: Provider; id: string; name: string } | null = null
  try {
    saved = JSON.parse(localStorage.getItem(LAST_PLAYLIST_KEY) || 'null')
  } catch {
    saved = null
  }
  if (!saved?.id) return false
  account.playlistName.value = saved.name
  await account.openPlaylist(saved.provider, { id: saved.id, name: saved.name, count: 0 }, false)
  return true
}

function onImported(provider: string, id: string, name: string, _tracks: RawTrack[]) {
  showImport.value = false
  go('playlist')
  account.playlistName.value = name
  account.openPlaylist(provider as Provider, { id, name, count: 0 }, false)
}

async function onBound(provider: string) {
  await account.refresh()
  await account.loadPlaylists(provider as Provider)
}

/** 打开本地歌单 */
function openLocal(id: string) {
  localStore.open(id)
  go('local')
}

/** 侧栏「+」：新建一个空歌单并直接打开 */
function createLocal() {
  const list = localStore.create(`新建歌单 ${localStore.playlists.value.length + 1}`)
  localStore.open(list.id)
  go('local')
}

/** 右键菜单的「添加到歌单」 */
function onAddToPlaylist(track: Track) {
  addBatch.value = []
  addTarget.value = track
  addOpen.value = true
}

function onRenameLocal(id: string, name: string) {
  localStore.rename(id, name)
  push(`已重命名为「${name}」`)
}

/** 删掉歌单；如果正开着它，退回发现页 */
function onRemoveLocal(id: string) {
  const wasOpen = view.value === 'local' && localStore.activeId.value === id
  const name = localStore.playlists.value.find((p) => p.id === id)?.name || '歌单'
  localStore.remove(id)
  if (wasOpen) go('discover')
  push(`已删除歌单「${name}」`)
}

/** 删除当前本地歌单 */
function removeLocal() {
  const list = localStore.active.value
  if (!list) return
  localStore.remove(list.id)
  go('discover')
}

/** 发现页点歌单：切到对应平台再打开 */
async function onOpenFromDiscover(provider: string, id: string) {
  const p = provider as Provider
  await account.loadPlaylists(p)
  const found = account.playlists.value.find((x) => String(x.id) === String(id))
  onOpenPlaylist(p, id, found?.name || '歌单', false)
}

/** 打开「导入歌单」面板（汽水走分享链接，不需要凭证） */
function openImport() {
  showImport.value = true
  // 面板在主区顶部，滚上去才看得到
  document.querySelector('.content')?.scrollTo({ top: 0, behavior: 'smooth' })
}

/** 批量加入歌单：和右键「添加到歌单」走同一个面板 */
function onAddMany(tracks: Track[]) {
  if (!tracks.length) return
  addBatch.value = tracks
  addTarget.value = tracks[0]
  addOpen.value = true
}

/** 批量移除：只对本地歌单和「我喜欢」开放 */
function onRemoveMany(ids: string[]) {
  if (!ids.length) return
  if (view.value === 'local') {
    const active = localStore.active.value
    if (!active) return
    for (const id of ids) {
      const track = active.tracks.find((t) => t.id === id)
      if (track) localStore.removeTrack(active.id, track)
    }
    push(`已从歌单移除 ${ids.length} 首`)
    return
  }
  if (view.value === 'favorite') {
    for (const id of ids) {
      const track = favs.favorites.value.find((t) => t.id === id)
      if (track) favs.toggle(track)
    }
    push(`已取消收藏 ${ids.length} 首`)
  }
}

/** 某首歌刚匹配好：把结果回填到当前列表，这一行立刻可播 */
function onResolved(trackId: string, fresh: Track) {
    if (view.value === 'playlist') {
        account.patchTrack(trackId, fresh)
        return
    }
    if (view.value === 'public') {
        const pv = publicView.value
        if (pv) {
            publicView.value = {
                ...pv,
                tracks: pv.tracks.map((t) => (t.id === trackId ? fresh : t)),
            }
        }
        return
    }
    if (view.value === 'favorite') {
    favs.replace(trackId, fresh)
    return
  }
  if (view.value === 'local') {
    localStore.replaceTrack(trackId, fresh)
  }
}

/** 歌单页的「重新匹配」：强制忽略缓存 */
function rematch() {
  const provider = account.activeProvider.value
  const name = account.playlistName.value
  const list = account.playlists.value.find((p) => p.name === name)
  if (list) account.openPlaylist(provider, list, true)
}

function openMenu(ev: MouseEvent, track: Track) {
  menuRef.value?.open(ev, track)
}

const showKeys = ref(false)
const showSettings = ref(false)

/**
 * 顶栏的「下载手机客户端」入口。
 *
 * 只在桌面浏览器出现：手机上自己扫自己屏幕没意义，
 * 装在安卓壳里（window.ShiyinHost 存在）也不需要。
 */
const showDlQr = ref(false)
const installUrl = '/install'
const isAppShell = typeof window !== 'undefined' && 'ShiyinHost' in window
const isNarrowView = ref(typeof window !== 'undefined' ? window.innerWidth <= 768 : false)
const showDownloadQr = computed(() => !isAppShell && !isNarrowView.value)

/**
 * 左右滑切换标签页。
 *
 * QQ 音乐的手势规范（V5）：
 *  - 一级页面全局左右滑 → 切换顶部导航
 *  - 二级页面（歌单、专辑等）右滑 → 返回上一页
 * 这里照做：标签页之间左右切，进了二级页面就退回上一页。
 */
const TAB_ORDER: View[] = ['discover', 'search', 'hires', 'favorite', 'downloads', 'account']

const { handlers: swipeHandlers } = useSwipe((dir) => {
  if (dir !== 'left' && dir !== 'right') return
  const idx = TAB_ORDER.indexOf(view.value)
  if (idx >= 0) {
    const next = TAB_ORDER[idx + (dir === 'left' ? 1 : -1)]
    if (next) go(next)
    return
  }
  // 二级页面：右滑退回去，左滑再前进（跟浏览器/系统返回一致）
  if (dir === 'right') goBack()
  else goForward()
})

function onViewResize() {
  isNarrowView.value = window.innerWidth <= 768
}

// 点别处就把浮层收起来
function onDocClick() {
  showDlQr.value = false
}

function onKey(e: KeyboardEvent) {
  // 「?」随时能看快捷键，输入框里也允许
  if (e.key === '?' && !e.ctrlKey && !e.metaKey) {
    e.preventDefault()
    showKeys.value = !showKeys.value
    return
  }
  const tag = (document.activeElement?.tagName || '').toLowerCase()
  if (tag === 'input' || tag === 'textarea') return

  switch (e.code) {
    case 'Space':
      e.preventDefault()
      player.toggle()
      break
    // 方向键：左右跳 5 秒，上下调音量
    case 'ArrowRight':
      e.preventDefault()
      if (e.ctrlKey || e.metaKey) player.playNext()
      else player.seek((player.time.value + 5) / Math.max(1, player.duration.value))
      break
    case 'ArrowLeft':
      e.preventDefault()
      if (e.ctrlKey || e.metaKey) player.playPrev()
      else player.seek((player.time.value - 5) / Math.max(1, player.duration.value))
      break
    case 'ArrowUp':
      e.preventDefault()
      player.setVolume(player.volume.value + 0.05)
      break
    case 'ArrowDown':
      e.preventDefault()
      player.setVolume(player.volume.value - 0.05)
      break
    case 'Slash':
      e.preventDefault()
      document.querySelector<HTMLInputElement>('.search__input')?.focus()
      break
    case 'KeyM':
      player.toggleMute()
      break
    case 'KeyR':
      player.cycleMode()
      break
    case 'KeyL':
      showLyric.value = !showLyric.value
      break
    case 'KeyQ':
      toggleQueue()
      break
    case 'Escape':
      showKeys.value = false
      break
  }
}

async function bootstrap() {
  health.start()
  discover.load().catch(() => undefined)
  // 收藏以服务端为准，登录后同步一次（老用户的本地收藏会被推上去）
  favs.sync().catch(() => undefined)
  // 本地歌单同样以服务端为准：登录页完成登录后也要立刻同步，不能等下一次刷新。
  void localStore.sync()
  // 公共歌单也需要在登录页完成登录后立即加载，而不是等刷新。
  void refreshShared()
  try {
    await account.refresh()
    if (account.loggedIn.value) await account.loadPlaylists(account.activeProvider.value)
    // 上次停在歌单页：把那个歌单重新打开，别停在空白页
    if (view.value === 'playlist') {
      const ok = await restoreLastPlaylist().catch(() => false)
      if (!ok) go('discover')
    }
  } catch (err) {
    if (auth.onUnauthorized(err)) return
    /* 后端没起来时静默 */
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKey)
  window.addEventListener('resize', onViewResize)
  document.addEventListener('click', onDocClick)
  window.addEventListener('shiyin:unauthorized', onUnauthorized)
  // 先确认登录态：没登录就停在登录页，别去拉一堆会 401 的接口
  await auth.refresh()
  if (auth.loggedIn.value) {
    await bootstrap()
  }
})

// 登录成功后（登录页刚填完）补一次初始化：
// onMounted 那会儿还没登录，所有需要身份的请求都没发出去
watchEffect(() => {
  if (auth.loggedIn.value && !bootstrapped) {
    bootstrapped = true
    void bootstrap()
  }
})
onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('resize', onViewResize)
  document.removeEventListener('click', onDocClick)
  window.removeEventListener('shiyin:unauthorized', onUnauthorized)
})
</script>

<template>
  <!-- 没登录（或一个账号都还没有）时先停在登录页 -->
  <LoginGate v-if="auth.ready.value && !auth.loggedIn.value" />

  <div v-else-if="auth.loggedIn.value" class="shell">
    <SideBar
      :view="view"
      @opened="onOpenPlaylist"
      @favorites="go('favorite')"
      @bind="go('account')"
      @navigate="(v) => (v === 'search' ? goSearch() : go(v))"
      @open-local="openLocal"
      @create-local="createLocal"
      @rename-local="onRenameLocal"
      @remove-local="onRemoveLocal"
      :shared-ids="sharedIds"
      @publish-local="publishLocal"
      @unpublish-local="unpublishLocal"
    />

    <main class="main">
      <!-- 后端没起来时明确告诉用户，而不是让页面一直转圈 -->
      <div v-if="health.checked.value && !health.online.value" class="offline">
        <AppIcon name="close" :size="13" />
        <span>连不上后端服务（127.0.0.1:8765）。先运行 <code>start-nightdeck.bat</code>，再点这里重试。</span>
        <button class="offline__btn" @click="health.retry()">重试</button>
      </div>

      <header class="topbar">
        <div class="topbar__inner">
          <!-- 移动端没有侧栏，顶栏左侧改成品牌标识 -->
          <a class="topbar__brand" href="#" @click.prevent="go('discover')">
            <img src="/logo.svg" alt="蜂享音乐" width="26" height="26" />
            <span>蜂享音乐</span>
          </a>

          <div class="topbar__nav">
            <button class="nav-btn" title="后退 (Alt+←)" :disabled="!backStack.length" @click="goBack">
              <AppIcon name="prev" :size="15" />
            </button>
            <button class="nav-btn nav-btn--flip" title="前进" :disabled="!forwardStack.length" @click="goForward">
              <AppIcon name="next" :size="15" />
            </button>
          </div>

          <div class="topbar__right">
            <SearchBar v-model="search.keyword.value" @submit="runSearch" @clear="onClearSearch" />
            <button class="icon-btn" title="导入歌单" :class="{ 'is-on': showImport }" @click="showImport = !showImport">
              <AppIcon name="cloud" :size="17" />
            </button>
            <button class="icon-btn" title="播放队列" :class="{ 'is-on': showQueue }" @click="toggleQueue">
              <AppIcon name="list" :size="17" />
            </button>
            <button class="icon-btn" title="歌词" :class="{ 'is-on': showLyric }" @click="toggleLyric">
              <AppIcon name="disc" :size="17" />
            </button>
            <!-- 手机客户端：点开就是二维码，桌面浏览器才显示 -->
            <div v-if="showDownloadQr" class="dl-anchor">
              <button
                class="icon-btn"
                title="下载手机客户端"
                :class="{ 'is-on': showDlQr }"
                @click.stop="showDlQr = !showDlQr"
              >
                <AppIcon name="download" :size="17" />
              </button>
              <Transition name="pop">
                <div v-if="showDlQr" class="dl-pop" @click.stop>
                  <p class="dl-pop__title">扫码装到手机</p>
                  <DownloadQr compact />
                  <p class="dl-pop__foot">
                    已经装好？
                    <a :href="installUrl" target="_blank" rel="noopener">打开安装页</a>
                  </p>
                </div>
              </Transition>
            </div>
            <button class="icon-btn" title="设置" :class="{ 'is-on': showSettings }" @click="showSettings = true">
              <AppIcon name="gear" :size="17" />
            </button>
          </div>
        </div>
      </header>

      <section
        class="content"
        :class="{ 'content--side': showQueue, 'content--fixed': view === 'search' }"
        @scroll.passive="onContentScroll"
        v-on="isNarrowView ? swipeHandlers : {}"
      >
        <div class="content__inner">
          <PlaylistHeader
            v-if="view === 'playlist' || view === 'favorite' || view === 'local' || view === 'public'"
            :title="view === 'favorite' ? '我喜欢的音乐'
              : view === 'local' ? (localStore.active.value?.name || '本地歌单')
              : view === 'public' ? (publicView?.name || '歌单')
              : account.playlistName.value"
            :tracks="playlistTracks"
            :progress="view === 'playlist' ? account.matchProgress.value : ''"
            :matching="view === 'playlist' && account.matching.value"
            :kind="view === 'favorite' ? 'favorite'
              : view === 'local' ? 'local'
              : view === 'public' ? 'public'
              : 'playlist'"
            :allow-rematch="view === 'playlist'"
            @rematch="rematch"
            @remove="removeLocal"
          />

          <div v-else class="head">
            <h1 class="head__title">{{ heading }}</h1>
            <p class="head__sub">{{ subtitle }}</p>
            <div v-if="busy" class="head__bar"><span></span></div>
          </div>

          <PlaylistImport
            v-if="showImport"
            class="mb"
            :preset="pendingImportUrl"
            @imported="onImported"
            @saved="(id: string) => { showImport = false; pendingImportUrl = ''; openLocal(id) }"
          />

          <!-- 手机上侧边栏隐藏：歌单已经独立成底部 tab，这里只留「下载中心」的入口 -->
          <section v-if="view === 'account' && isNarrowView" class="mypl">
            <ul class="mypl__list">
              <li class="mypl__item" @click="go('downloads')">
                <AppIcon name="download" :size="14" />
                <span class="ellipsis">下载中心</span>
                <em class="mypl__count">本地</em>
              </li>
            </ul>
          </section>

          <AccountBind v-if="view === 'account'" @bound="onBound" @import-link="openImport" />
          <DownloadsView v-else-if="view === 'downloads'" />

          <LibraryView
            v-else-if="view === 'library'"
            @favorites="go('favorite')"
            @open-local="openLocal"
            @open-platform="(p: Provider, id: string, name: string) => onOpenPlaylist(p, id, name, false)"
            @create-local="createLocal"
            @import="openImport"
            @bind="go('account')"
          />

          <DiscoverView
            v-else-if="view === 'discover'"
            @pick="onPickKeyword"
            @import-url="showImport = true"
            @open-playlist="onOpenFromDiscover"
            @open-public="onOpenPublic"
            @open-hires="go('hires')"
          />

          <HiResView v-else-if="view === 'hires'" />

          <template v-else-if="view === 'search'">
            <SearchHistory v-if="!search.tracks.value.length" @pick="onPickKeyword" />
            <SearchResult
              v-model:filter="searchFilter"
              :tracks="search.visible.value"
              :keyword="search.keyword.value"
              @pick="onPickSearch"
              @context-menu="openMenu"
              @add-many="onAddMany"
            />
          </template>
          <TrackList
            v-else
            :tracks="playlistTracks"
            :removable="view === 'local' || view === 'favorite'"
            hide-bar
            @context-menu="openMenu"
            @resolved="(id: string, fresh: Track) => onResolved(id, fresh)"
            @add-many="onAddMany"
            @remove-many="onRemoveMany"
          />
        </div>
      </section>
    </main>

    <LyricsPage v-model="showLyric" />
    <QueuePanel v-model="showQueue" />
    <PlayerBar v-model:show-lyric="showLyric" v-model:show-queue="showQueue" />
    <!-- 手机端：提示装到主屏（已安装或用户点过「知道了」就不显示） -->
    <InstallHint />
    <MobileTabBar :view="view" @navigate="go" />
    <ContextMenu ref="menuRef" @add-to-playlist="onAddToPlaylist" />
    <AddToPlaylist v-model="addOpen" :track="addTarget" :tracks="addBatch" />
    <VersionSheet />
    <ShortcutHelp v-model="showKeys" />
    <SettingsDialog v-model="showSettings" />
    <ToastHost />
  </div>
</template>

<style scoped>
/* 整个应用作为一个固定宽度的列居中：宽屏上不会把侧栏甩到最左、内容拉到最右 */
.shell {
  display: flex;
  height: 100%;
  max-width: 1480px;
  margin: 0 auto;
  padding-bottom: var(--player-h);
  background: var(--bg-panel);
  box-shadow: 0 0 0 1px var(--line);
}
.main { flex: 1; min-width: 0; display: flex; flex-direction: column; overflow: hidden; background: var(--bg-panel); }

/* 后端掉线横幅：红底但别太刺眼，压在顶栏上面 */
.offline {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 22px;
  background: #fdecec;
  border-bottom: 1px solid #f7d4d4;
  color: #b4453c;
  font-size: 12px;
  flex: none;
}
.offline code {
  font-family: var(--font-num);
  background: var(--bg-panel);
  padding: 1px 5px;
  border-radius: 3px;
}
.offline__btn {
  margin-left: auto;
  height: 24px;
  padding: 0 12px;
  border: 1px solid #e3a9a4;
  border-radius: 999px;
  background: var(--bg-panel);
  color: #b4453c;
  font-size: 12px;
  cursor: pointer;
}
.offline__btn:hover { background: #b4453c; color: #fff; border-color: #b4453c; }

.topbar {
  height: 58px;
  flex: none;
  border-bottom: 1px solid var(--line);
  background: var(--bg-panel);
}
.topbar__inner {
  height: 100%;
  padding: 0 28px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.topbar__nav { display: flex; align-items: center; gap: 6px; }
.nav-btn {
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 50%;
  background: var(--bg-hover);
  color: var(--text-3);
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: background 0.16s var(--ease), color 0.16s var(--ease);
}
.nav-btn:hover:not(:disabled) { background: var(--brand-soft); color: var(--brand); }
.nav-btn:disabled { color: var(--text-5); cursor: default; background: var(--bg-sunken); }
.nav-btn--flip { transform: rotate(180deg); }
.topbar__right { display: flex; align-items: center; gap: 8px; }

/* 手机版「我的」里的歌单区 */
.mypl { margin-bottom: 18px; }
.mypl__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.mypl__title { margin: 0; font-size: 13px; font-weight: 600; color: var(--text-2); }
.mypl__add {
  display: flex;
  align-items: center;
  gap: 3px;
  border: 0;
  background: var(--brand-soft);
  color: var(--brand);
  font-size: 12px;
  padding: 5px 11px;
  border-radius: 999px;
}
.mypl__list { list-style: none; margin: 0; padding: 0; }
.mypl__item {
  display: flex;
  align-items: center;
  gap: 9px;
  height: 44px;
  padding: 0 12px;
  border-radius: 10px;
  background: var(--bg-panel);
  border: 1px solid var(--line-soft);
  margin-bottom: 6px;
  font-size: 14px;
  color: var(--text-1);
}
.mypl__item:active { background: var(--bg-hover); }
.mypl__count {
  margin-left: auto;
  font-style: normal;
  font-size: 12px;
  color: var(--text-5);
}
.mypl__empty { margin: 0; font-size: 12px; color: var(--text-5); }

/* 顶栏的下载二维码浮层 */
.dl-anchor { position: relative; display: flex; }
    .dl-pop {
        position: absolute;
        top: calc(100% + 14px);
        right: 0;
        z-index: 300;
  width: 340px;
  padding: 14px;
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-lg);
}
.dl-pop__title {
  margin: 0 0 10px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-2);
}
.dl-pop__foot {
  margin: 10px 0 0;
  padding-top: 9px;
  border-top: 1px solid var(--line-soft);
  font-size: 11px;
  color: var(--text-4);
}
.dl-pop__foot a { color: var(--brand); text-decoration: none; }
.dl-pop__foot a:hover { text-decoration: underline; }

.pop-enter-active,
.pop-leave-active { transition: opacity 0.14s ease, transform 0.14s ease; }
.pop-enter-from,
.pop-leave-to { opacity: 0; transform: translateY(-4px); }

.content {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 22px 28px 48px;
  transition: padding-right 0.26s var(--ease);
}
/* 应用整体已限宽，内容直接铺满主区，和顶栏左右边缘对齐 */
.content__inner { width: 100%; }
.content--side { padding-right: 428px; }
/* 搜索页：标题和筛选条固定，只有结果列表滚动（和 QQ 音乐一致）。
   以前是整个内容区一起滚，翻到第 40 首就看不到「命中多少条」和筛选了。 */
.content--fixed {
  overflow: hidden;
  display: flex;
  flex-direction: column;
  padding-bottom: 0;
}
.content--fixed .content__inner {
  display: flex;
  flex-direction: column;
  min-height: 0;
  flex: 1;
}
.head { margin-bottom: 20px; }
.head__title { margin: 0; font-size: 26px; color: var(--text-1); font-weight: 600; letter-spacing: -0.01em; }
.head__sub { margin: 7px 0 0; font-size: 12px; color: var(--text-4); }
.head__bar { margin-top: 12px; height: 2px; border-radius: 2px; background: var(--line); overflow: hidden; }
.head__bar span {
  display: block;
  width: 36%;
  height: 100%;
  background: var(--brand);
  animation: slide 1.4s ease-in-out infinite;
}
@keyframes slide {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(340%); }
}
.mb { margin-bottom: 22px; }

/* 桌面端顶栏不显示品牌（侧栏已经有了） */
.topbar__brand { display: none; }

/* ---------------------------------------------------------------- 移动端
   手机上没有侧栏，导航挪到底部标签栏；播放条压成迷你条；
   队列面板改成整屏；所有触控目标放大到 40px 以上。 */
@media (max-width: 768px) {
  .shell {
    flex-direction: column;
    max-width: none;
    box-shadow: none;
    /* 迷你播放条 + 标签栏（含 iPhone 底部安全区） */
    padding-bottom: calc(var(--mobile-player-h) + var(--tabbar-h) + env(safe-area-inset-bottom, 0px));
  }

  /* 顶栏要让开刘海：红框里那条绿色原来是 theme-color 刷的状态栏，
     现在底色改成 #121212，再补 safe-area，内容才不会顶到听筒下面 */
  .topbar {
    height: calc(54px + env(safe-area-inset-top, 0px));
    padding-top: env(safe-area-inset-top, 0px);
  }
  .topbar__inner { padding: 0 13px; gap: 10px; }
  .topbar__nav { display: none; }
  .topbar__brand {
    display: flex;
    align-items: center;
    flex: none;
    text-decoration: none;
  }
  /* 只留图标：品牌名占 60px，手机上把搜索框挤得太窄 */
  .topbar__brand span { display: none; }
  .topbar__brand img { border-radius: 7px; display: block; }
  .topbar__right { flex: 1; min-width: 0; gap: 8px; }
  /* 手机顶栏只留设置，其余入口在别处：
     队列在播放条、歌词点封面、导入挪到「歌单」页 */
  .topbar__right :deep(.icon-btn[title='播放队列']),
  .topbar__right :deep(.icon-btn[title='歌词']),
  .topbar__right :deep(.icon-btn[title='导入歌单']) { display: none; }

  .content {
    padding: 14px 14px 20px;
    -webkit-overflow-scrolling: touch;
  }
  /* 队列在手机上不是并排，而是整屏浮层，内容不需要让位 */
  .content--side { padding-right: 14px; }

  .head__title { font-size: 20px; }
  /* 搜索中的状态文案可能很长，手机上最多两行，超出省略 */
  .head__sub {
    font-size: 11px;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .offline { padding: 8px 12px; font-size: 11px; line-height: 1.5; }
}

/* 横屏手机 / 小平板：内容更宽，但仍是移动形态 */
@media (max-width: 768px) and (orientation: landscape) {
  .topbar { height: 46px; }
  .content { padding-top: 10px; }
}

/* 触屏设备：hover 效果会「粘住」，去掉 */
@media (hover: none) {
  .nav-btn:hover:not(:disabled) { background: var(--bg-hover); color: var(--text-3); }
}
</style>
