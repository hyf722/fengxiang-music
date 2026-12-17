import type { Track } from '../api'

/**
 * 版本切片的规则：同一首歌的不同版本，标题往往是「晴天」+ 后缀。
 * 这里把后缀摘出来当版本名，剩下的当「基准曲名」用来分组。
 */

/** 已知的版本关键词：命中就认为这是同一首歌的另一个版本 */
const VERSION_WORDS = [
  'live', '现场', '演唱会',
  '伴奏', '纯音乐', 'instrumental', 'karaoke',
  '翻唱', 'cover', '翻自',
  'dj版', 'dj', 'remix', '混音',
  '钢琴版', '钢琴', 'piano', '吉他版', '吉他', 'guitar',
  '女声版', '男声版', '童声版', '合唱版', '对唱版',
  '加速版', '降速版', '慢速版', '升调版', '降调版',
  '重制版', 'remaster', 'remastered',
  '片段', '试听版', '完整版', '新版', '旧版', '原版',
  'ktv版', 'ktv', '清唱', 'acoustic', '不插电',
  '抖音版', '铃声版', '串烧', 'medley',
]

const BRACKET = /[（(\[【]([^）)\]】]*)[）)\]】]/g

/** 去掉所有括号块与首尾空白，用于「粗分组」 */
export function stripBrackets(title: string): string {
  return (title || '')
    .replace(BRACKET, ' ')
    .replace(/\s*[-–—|]\s*.*$/, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

/** 归一化：只保留文字与数字，用于跨写法匹配 */
export function normTitle(title: string): string {
  return stripBrackets(title)
    .toLowerCase()
    .replace(/[^\w\u4e00-\u9fff]+/g, '')
}

/**
 * 基准曲名：把版本后缀剥掉。
 * 「晴天 (Live)」→「晴天」；「晴天 - Live版」→「晴天」
 */
export function baseTitle(title: string): string {
  let text = title || ''
  // 先把括号里的内容摘掉
  text = text.replace(BRACKET, ' ')
  // 再按分隔符切掉后面那段（常见写法「歌名 - 歌手」「歌名 - Live版」）
  text = text.replace(/\s*[-–—|]\s*.*$/, ' ')
  text = text.replace(/\s+/g, ' ').trim()
  if (!text) text = stripBrackets(title) || title
  return text
}

/** 版本名：括号里的后缀 / 分隔符后的部分；都没有就是「原版」 */
export function versionLabel(title: string): string {
  const raw = (title || '').trim()
  const parts: string[] = []
  for (const m of raw.matchAll(BRACKET)) {
    if (m[1]?.trim()) parts.push(m[1].trim())
  }
  const tail = raw.match(/\s*[-–—|]\s*(.+)$/)?.[1]?.trim()
  if (tail) parts.push(tail)
  const text = parts.join(' · ')
  if (!text) return '原版'
  // 已经是「原版/新版」这种就不重复
  return text.length > 22 ? text.slice(0, 22) + '…' : text
}

/** 判断两个曲名是不是同一首歌的不同版本 */
export function sameSong(a: string, b: string): boolean {
  const na = normTitle(a)
  const nb = normTitle(b)
  if (!na || !nb) return false
  return na === nb || na.startsWith(nb) || nb.startsWith(na)
}

/** 取主歌手（「周杰伦/费玉清」→「周杰伦」）并归一化 */
function leadArtist(artists?: string): string {
  const first = (artists || '').split(/[,/&、]/)[0] || ''
  return first.toLowerCase().replace(/[^\w\u4e00-\u9fff]+/g, '')
}

/**
 * 是不是同一首歌的不同版本：曲名一致 **且** 歌手有重叠。
 * 只按曲名分组太松——「小雪」有任贤齐和音阙诗听两个完全不同的歌，
 * 版本切换应该只在同一歌手的演绎之间进行。
 */
function isVersionOf(a: Track, b: Track): boolean {
  if (!sameSong(a.title, b.title)) return false
  const aa = leadArtist(a.artists)
  const ba = leadArtist(b.artists)
  if (!aa || !ba) return true
  // 任一方包含另一方就算对上（「周杰伦」vs「周杰伦/费玉清」）
  return aa === ba || aa.includes(ba) || ba.includes(aa)
}

export interface VersionItem {
  track: Track
  label: string
  /** 排序用：原版优先，其次按音质 */
  rank: number
}

/** 把一个曲目列表按「基准曲名 + 歌手」聚成版本族 */
export function groupVersions(tracks: Track[]): Map<string, Track[]> {
  const groups = new Map<string, Track[]>()
  for (const t of tracks) {
    const key = `${normTitle(t.title)}::${leadArtist(t.artists)}`
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(t)
  }
  return groups
}

/** 给某个曲目找出它的所有版本（同列表内，同一歌手） */
export function versionsOf(track: Track, pool: Track[]): VersionItem[] {
  const items: VersionItem[] = []
  for (const t of pool) {
    if (t.id === track.id) continue
    if (!isVersionOf(track, t)) continue
    if (items.some((x) => x.track.id === t.id)) continue
    const label = versionLabel(t.title)
    let rank = 10
    if (label === '原版') rank = 0
    else if (/^live|现场|演唱会/i.test(label)) rank = 4
    else if (/伴奏|纯音乐|instrumental/i.test(label)) rank = 6
    items.push({ track: t, label, rank })
  }

  // 把当前这一版也放进去并置顶
  items.unshift({ track, label: versionLabel(track.title), rank: -1 })

  // 同名的版本（例如三首都是「原版」）没法靠标签区分，补上歌手名
  const seen = new Map<string, number>()
  for (const it of items) seen.set(it.label, (seen.get(it.label) || 0) + 1)
  for (const it of items) {
    if ((seen.get(it.label) || 0) > 1) {
      const singer = (it.track.artists || '').split(/[,/&、]/)[0]?.trim()
      if (singer && !it.label.includes(singer)) it.label = `${it.label} · ${singer}`
    }
  }

  return items.sort(
    (a, b) => a.rank - b.rank || (b.track.lossless ? 1 : 0) - (a.track.lossless ? 1 : 0),
  )
}
