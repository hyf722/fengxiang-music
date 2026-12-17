/** 统一的格式与文本工具；纯函数，放在 utils 而不是 composable */

/** 剩余时间的人话版本：「几秒」「3 分钟」「1 小时 12 分」 */
export function formatEta(ms: number): string {
  const sec = Math.round(ms / 1000)
  if (!isFinite(sec) || sec <= 5) return '几秒'
  if (sec < 60) return `${sec} 秒`
  const min = Math.round(sec / 60)
  if (min < 60) return `${min} 分钟`
  const h = Math.floor(min / 60)
  return `${h} 小时 ${min % 60} 分`
}

export function fmtTime(sec?: number): string {
  if (!sec || !isFinite(sec) || sec < 0) return '00:00'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

export function fmtDuration(sec?: number): string {  if (!sec) return '--:--'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

/** 歌词滚动用的高亮下标 */
export function activeLyricIndex(lines: { t: number }[], time: number): number {  let idx = -1
  for (let i = 0; i < lines.length; i++) {
    if (lines[i].t <= time + 0.15) idx = i
    else break
  }
  return idx
}
