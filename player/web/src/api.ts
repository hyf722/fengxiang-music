/** 与 Flask 后端的接口封装；所有函数只负责请求与类型，不碰 UI 状态 */
export interface LrcLine {
  t: number
  text: string
}

export interface Track {
  id: string
  title: string
  artists: string
  album?: string
  source: string
  source_label: string
  ext: string
  lossless: boolean
  size: string
  duration: number
  duration_text: string
  cover: string
  lrc: LrcLine[]
  url: string | null
  headers: Record<string, string>
  protocol: 'HTTP' | 'HLS'
  /** 歌单匹配时：原始曲名/歌手，以及是否还没匹配到可播版本 */
  origin_title?: string
  origin_artists?: string
  /** 歌单里带的 QQ 专辑 mid，用来拼高清封面 */
  origin_album_mid?: string
  /** 平台侧的歌曲 id（QQ 的 songmid 等），单曲匹配时回传 */
  mid?: string
  unresolved?: boolean
  matched_by?: string
  real_format?: string | null
  /** 服务端文件头校验结果。lossless_verified 才代表真无损；未列的旧缓存视作未校验。 */
  verified?: boolean
  lossless_verified?: boolean
  audio_checked?: boolean
  hi_res?: boolean
  quality_rank?: number
  quality_label?: string
  sample_rate?: number
  bit_depth?: number
  channels?: number
  bitrate_kbps?: number
  real_codec?: string
  quality_pref?: string
  error?: string
}

export interface Playlist {
  id: string
  name: string
  count: number
  cover?: string
}

export interface Session {
  user: { nickname?: string; user_id?: string | number }
  saved_at?: number
  cookie_names: string[]
}

export interface SearchPayload {
  status: 'running' | 'done'
  count?: number
  lossless_count?: number
  elapsed_ms?: number
  got?: number
  lossless_got?: number
  verified_lossless_count?: number
  hires_count?: number
  quality?: string
  pending?: string[]
  slow_sources?: string[]
  tracks: Track[]
}

/** 未登录时后端一律回 401；这里统一抛一个可识别的错误，让上层跳登录页 */
export class UnauthorizedError extends Error {
  constructor(message = '登录已过期，请重新登录') {
    super(message)
    this.name = 'UnauthorizedError'
  }
}

async function json<T>(res: Response): Promise<T> {
  if (res.status === 401) {
    const text = await res.text().catch(() => '')
    let message = '登录已过期，请重新登录'
    try {
      const body = JSON.parse(text)
      if (body?.error) message = String(body.error)
    } catch {
      /* 非 JSON 错误体保持默认文案 */
    }
    // 登录接口的错误也走这里，但 App 只会在已登录状态处理该事件
    window.dispatchEvent(new CustomEvent('shiyin:unauthorized'))
    throw new UnauthorizedError(message)
  }
  if (!res.ok) {
    const body = await res.text().catch(() => '')
    let message = body.slice(0, 200)
    try {
      const parsed = JSON.parse(body)
      if (parsed?.error) message = String(parsed.error)
    } catch {
      /* 保持原始文本 */
    }
    throw new Error(message || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export interface AuthUser {
  uid: string
  name: string
  role: string
}

/** 跨端歌单：存在服务端，网页和 App 共用 */
export interface CloudPlaylist {
  id: string
  name: string
  tracks: Track[]
  createdAt: number
  updatedAt?: number
}

export const api = {
  health: () => fetch('/api/health').then((r) => json<{ ok: boolean; needs_setup: boolean }>(r)),

  authStatus: () =>
    fetch('/api/auth/status').then((r) =>
      json<{ needs_setup: boolean; invite_required: boolean; user: AuthUser | null }>(r),
    ),

  authRegister: (name: string, password: string, invite: string) =>
    fetch('/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, password, invite }),
    }).then((r) => json<{ user: AuthUser & { token: string; claimed?: number } }>(r)),

  authLogin: (name: string, password: string) =>
    fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, password }),
    }).then((r) => json<{ user: AuthUser & { token: string } }>(r)),

  authLogout: () => fetch('/api/auth/logout', { method: 'POST' }).then((r) => json<{ ok: boolean }>(r)),

  /** 注销自己的账号（需密码确认，不可恢复） */
  deleteMe: (password: string) =>
    fetch('/api/me/delete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password }),
    }).then((r) => json<{ ok: boolean }>(r)),

  /** 管理员：邀请码与成员列表 */
  adminInvite: () =>
    fetch('/api/admin/invite').then((r) =>
      json<{
        invite: string
        locked_by_env: boolean
        users: {
          uid: string
          name: string
          role: string
          created: number
          last_seen?: number
          is_self_owner?: boolean
        }[]
      }>(r),
    ),

  /** 管理员：重置成员密码（会踢掉该成员所有登录态） */
  resetPassword: (uid: string, password: string) =>
    fetch(`/api/admin/users/${uid}/password`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password }),
    }).then((r) => json<{ ok: boolean }>(r)),

  /** 管理员：让成员下线（密码不变） */
  kickUser: (uid: string) =>
    fetch(`/api/admin/users/${uid}/kick`, { method: 'POST' }).then((r) =>
      json<{ ok: boolean }>(r),
    ),

  /** 自己改密码 */
  changePassword: (oldPassword: string, newPassword: string) =>
    fetch('/api/me/password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
    }).then((r) => json<{ ok: boolean }>(r)),

  setInvite: (invite: string) =>
    fetch('/api/admin/invite', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ invite }),
    }).then((r) => json<{ ok: boolean; invite: string }>(r)),

  dropUser: (uid: string) =>
    fetch(`/api/admin/users/${encodeURIComponent(uid)}`, { method: 'DELETE' }).then((r) =>
      json<{
        ok: boolean
        users: {
          uid: string
          name: string
          role: string
          created: number
          last_seen?: number
        }[]
      }>(r),
    ),

  /** 按分类浏览歌单（发现页用，走网易云公开接口） */
  discoverPlaylists: (cat = '全部', offset = 0, limit = 18) =>
    fetch(
      `/api/discover/playlists?cat=${encodeURIComponent(cat)}&offset=${offset}&limit=${limit}`,
    ).then((r) =>
      json<{
        cat: string
        offset: number
        total: number
        has_more: boolean
        cats: string[]
        playlists: {
          provider: string
          id: string
          name: string
          cover: string
          play_count: number
          track_count: number
          creator?: string
        }[]
      }>(r),
    ),

  /** 收藏：服务端按用户存，网页和 App 共用 */
  /* 公共歌单：管理员发布，所有人可取用 */
  sharedPlaylists: () =>
    fetch('/api/shared/playlists').then((r) => json<{ playlists: CloudPlaylist[] }>(r)),

  publishSharedPlaylist: (p: CloudPlaylist) =>
    fetch('/api/shared/playlists', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ playlist: p }),
    }).then((r) => json<{ playlist: CloudPlaylist }>(r)),

  unpublishSharedPlaylist: (id: string) =>
    fetch(`/api/shared/playlists/${encodeURIComponent(id)}`, { method: 'DELETE' }).then((r) =>
      json<{ ok: boolean }>(r),
    ),

  /* 跨端歌单 */
  localPlaylists: () =>
    fetch('/api/local/playlists').then((r) => json<{ playlists: CloudPlaylist[] }>(r)),

  saveLocalPlaylist: (p: CloudPlaylist) =>
    fetch(`/api/local/playlists/${encodeURIComponent(p.id)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(p),
    }).then((r) => json<{ playlist: CloudPlaylist }>(r)),

  deleteLocalPlaylist: (id: string) =>
    fetch(`/api/local/playlists/${encodeURIComponent(id)}`, { method: 'DELETE' }).then((r) =>
      json<{ ok: boolean }>(r),
    ),

  syncLocalPlaylists: (items: CloudPlaylist[]) =>
    fetch('/api/local/playlists/bulk', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ playlists: items }),
    }).then((r) => json<{ playlists: CloudPlaylist[] }>(r)),

  favorites: () => fetch('/api/favorites').then((r) => json<{ tracks: Track[]; count: number }>(r)),

  addFavorite: (track: Track) =>
    fetch('/api/favorites', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ track }),
    }).then((r) => json<{ ok: boolean; count: number }>(r)),

  removeFavorite: (key: string) =>
    fetch('/api/favorites', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key }),
    }).then((r) => json<{ ok: boolean; count: number }>(r)),

  /** 启动搜索：more=true 时额外带上第三方站/聚合站；quality 控制校验/筛选力度 */
  startSearch: (q: string, more = false, quality = 'smart') =>
    fetch(`/api/search?q=${encodeURIComponent(q)}${more ? '&more=1' : ''}&quality=${encodeURIComponent(quality)}`).then((r) =>
      json<{ token: string; sources: string[] }>(r),
    ),

  searchResult: async (token: string): Promise<SearchPayload> => {
    const res = await fetch(`/api/search/result?token=${token}`)
    if (res.status === 202) {
      return { ...(await res.json()), status: 'running' }
    }
    return { ...(await json<SearchPayload>(res)), status: 'done' }
  },

  sessions: () => fetch('/api/sessions').then((r) => json<{ sessions: Record<string, Session> }>(r)),

  /** 绑定中心：可绑平台 + 已绑账号 */
  accounts: () =>
    fetch('/api/accounts').then((r) =>
      json<{
        accounts: {
          key: 'wechat' | 'netease' | 'bilibili' | 'soda' | 'qq'
          label: string
          note: string
          icon: string
          mode: 'qr' | 'manual'
          bound: boolean
          via: string
          usable: boolean
          nickname: string
          user_id: string | number
          saved_at: number | null
        }[]
      }>(r),
    ),

  /** 手动导入凭证（汽水这类没有扫码接口的平台） */
  importCredential: (provider: string, payload: Record<string, string>) =>
    fetch(`/api/credentials/${provider}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).then((r) => json<{ state: string; message?: string; fields?: string[]; user?: { nickname?: string } }>(r)),

  startLogin: (provider: string) =>
    fetch(`/api/login/${provider}`, { method: 'POST' }).then((r) =>
      json<{ state: string; image?: string; qr?: string; uuid?: string; error?: string }>(r),
    ),

  pollLogin: (provider: string) =>
    fetch(`/api/login/${provider}/poll`).then((r) =>
      json<{ state: string; message?: string; user?: Session['user'] }>(r),
    ),

  /** 网易云短信验证码：发码 */
  neteaseSmsSend: (phone: string) =>
    fetch('/api/login/netease/sms', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone }),
    }).then((r) => json<{ state: string; message?: string }>(r)),

  /** 网易云短信验证码：校验并登录 */
  neteaseSmsVerify: (phone: string, code: string) =>
    fetch('/api/login/netease/sms/verify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone, code }),
    }).then((r) => json<{ state: string; message?: string; user?: { nickname?: string } }>(r)),

  logout: (provider: string) =>
    fetch(`/api/session/${provider}`, { method: 'DELETE' }).then((r) => json(r)),

  /** 下载中心：服务器上已缓存的文件 */
  downloads: () =>
    fetch('/api/downloads').then((r) =>
      json<{
        dir: string
        count: number
        total: number
        total_text: string
        items: { name: string; title: string; size: number; size_text: string; mtime: number; ext: string }[]
      }>(r),
    ),

  deleteDownload: (name: string) =>
    fetch(`/api/downloads/${encodeURIComponent(name)}`, { method: 'DELETE' }).then((r) => json<{ ok: boolean }>(r)),

  /** 本地文件地址（直接给 <audio> 或下载用） */
  downloadUrl: (name: string, save = false) =>
    `/api/downloads/${encodeURIComponent(name)}${save ? '?save=1' : ''}`,

  playlists: (provider: string) =>
    fetch(`/api/playlists/${provider}`).then((r) =>
      json<{ count: number; playlists: Playlist[] }>(r),
    ),

  playlistTracks: (provider: string, id: string) =>
    fetch(`/api/playlist/${provider}/${id}`).then((r) => json<{ count: number; tracks: Track[] }>(r)),

  /** 开一个匹配任务。limit 是本次只匹配多少首（滚到底再要下一批） */
  startMatch: (provider: string, id: string, force = false, limit?: number, quality = 'smart') => {
    const qs = new URLSearchParams()
    if (force) qs.set('force', '1')
    if (limit) qs.set('limit', String(limit))
    if (quality !== 'smart') qs.set('quality', quality)
    const tail = qs.toString() ? `?${qs}` : ''
    return fetch(`/api/playlist/${provider}/${id}/match${tail}`, { method: 'POST' }).then((r) =>
      json<{ token: string; total: number; reused: number; todo: number; rest: number; window: number }>(r),
    )
  },

  /** 追加一批（复用同一个任务，不会重新拉歌单） */
  matchMore: (token: string, limit?: number) =>
    fetch(`/api/playlist/match/${token}/more${limit ? `?limit=${limit}` : ''}`, { method: 'POST' }).then((r) =>
      json<{ token: string; queued: number; rest: number; window: number }>(r),
    ),

  matchResult: async (token: string) => {
    const res = await fetch(`/api/playlist/match/${token}`)
    const body = await res.json()
    return { ...body, status: res.status === 202 ? ('running' as const) : ('done' as const) }
  },

  download: (track: Track) =>
    fetch('/api/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(track),
    }).then((r) => json<{ job: string }>(r)),

  downloadStatus: (job: string) =>
    fetch(`/api/download/${job}`).then((r) => json<{ state: string; done: number; total: number; file: string | null; error?: string }>(r)),

  /** 发现页：歌手 + 曲风 + 账号歌单 + 音源概况 */
  discover: (refresh = false) =>
    fetch(`/api/discover${refresh ? '?refresh=1' : ''}`).then((r) =>
      json<{
        keywords: { keyword: string; known: number; lossless: number }[]
        genres: { name: string; keyword: string; tint: string; ink: string }[]
        playlists: { provider: string; id: string; name: string; count: number; cover: string; label: string }[]
        charts: {
          id: string
          name: string
          cover: string
          update_time: number
          tracks: Track[]
        }[]
        recommend: {
          provider: string
          id: string
          name: string
          cover: string
          play_count: number
          track_count: number
        }[]
        sources: string[]
        source_labels: Record<string, string>
        source_latency: Record<string, number>
  soda?: { id: string; title: string; desc: string; cover: string; type: string; provider?: string }[]
      }>(r),
    ),

  /** 打开无需登录的公开歌单（发现页推荐歌单） */
  publicPlaylist: (provider: string, id: string) =>
    fetch(`/api/public/playlist?provider=${encodeURIComponent(provider)}&id=${encodeURIComponent(id)}`)
      .then((r) => json<{ tracks: Track[] }>(r)),

  /** 补歌词：搜索结果大多不带词，按歌名+歌手去补 */
  lyric: (title: string, artists: string) =>
    fetch(`/api/lyric?title=${encodeURIComponent(title)}&artists=${encodeURIComponent(artists)}`).then((r) =>
      json<{ lrc: LrcLine[]; raw: string }>(r),
    ),

  /** 点开某首未匹配的歌：插到匹配队首，立刻给它匹配。
   *  fresh=true 用于「链接过期」——丢掉旧缓存重新找一条可播的 */
  matchOne: (t: Track, fresh = false, quality = 'smart') =>
    fetch('/api/match/one', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title: t.origin_title || t.title,
        artists: t.origin_artists || t.artists,
        album: t.album,
        mid: t.mid,
        origin_album_mid: t.origin_album_mid,
        fresh: fresh ? 1 : 0,
        quality,
      }),
    }).then((r) => json<{ state: 'ready' | 'pending'; key: string; track?: Track }>(r)),

  /** 轮询单曲匹配结果 */
  matchOneStatus: (title: string, artists: string, quality = 'smart') =>
    fetch(
      `/api/match/one?title=${encodeURIComponent(title)}&artists=${encodeURIComponent(artists)}&quality=${encodeURIComponent(quality)}`,
    ).then((r) => json<{ state: 'ready' | 'waiting' | 'unknown'; key: string; track?: Track }>(r)),

  /** 高清封面：优先用歌单里的 QQ 专辑 mid，其次网易云同名曲，都没有则退回源图 */
  artwork: (title: string, artists: string, albumMid = '', size = 600) =>
    fetch(
      `/api/artwork?title=${encodeURIComponent(title)}&artists=${encodeURIComponent(artists)}` +
        `&size=${size}${albumMid ? `&album_mid=${encodeURIComponent(albumMid)}` : ''}`,
    ).then((r) => json<{ url: string }>(r)),

  /** 导入其他平台的歌单：只解析成曲目清单，播放交给匹配 */
  importPlaylist: (url: string) =>
    fetch(`/api/import?url=${encodeURIComponent(url)}`).then((r) =>
      json<{
        provider: string
        playlist_id: string
        /** 汽水会带回来解析出的歌单名/封面 */
        name?: string
        cover?: string
        kind?: string
        playable?: number
        count: number
        tracks: RawTrack[]
      }>(r),
    ),
}

export interface RawTrack {
  id: string
  name: string
  artists: string
  album?: string
  duration?: number
}


/** 音频走中转：<audio> 只能 GET，所以把远端地址与所需请求头塞进 query */
export function streamUrl(track: Track): string {
  const url = track.url || ''
  // 本地文件（下载目录里的）是同源相对路径，不需要也不该过中转：
  // 中转只接受 http(s)，塞进去反而拉不到。
  if (url.startsWith('/')) return url
  const headers = btoa(unescape(encodeURIComponent(JSON.stringify(track.headers || {}))))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '')
  return `/api/stream/${track.id}?u=${encodeURIComponent(url)}&h=${headers}`
}

export function coverUrl(url?: string): string {
  return url ? `/api/cover?u=${encodeURIComponent(url)}` : ''
}
