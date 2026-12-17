import { computed, ref, watch } from 'vue'
import { api } from '../api'

/**
 * 应用设置。都存 localStorage，刷新后保持。
 * 只放「用户真的会调」的几项，不做成一大坨开关。
 */
const KEY = 'nightdeck.settings'

export interface Settings {
  /** 搜索时默认带上第三方/聚合音源 */
  moreSources: boolean
  /** 歌词字号倍率 */
  lyricScale: number
}

const DEFAULTS: Settings = { moreSources: false, lyricScale: 1 }

function load(): Settings {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || '{}') }
  } catch {
    return { ...DEFAULTS }
  }
}

const settings = ref<Settings>(load())

watch(
  settings,
  (v) => {
    localStorage.setItem(KEY, JSON.stringify(v))
    applyLyricScale(v.lyricScale)
  },
  { deep: true },
)

function applyLyricScale(scale: number) {
  document.documentElement.style.setProperty('--lyric-scale', String(scale))
}

applyLyricScale(settings.value.lyricScale)

/** 导出/导入要覆盖的所有本地键 */
const BACKUP_KEYS = [
  'nightdeck.favs',
  'nightdeck.playlists',
  'nightdeck.history',
  'nightdeck.queue',
  'nightdeck.searches',
  'nightdeck.settings',
  'nightdeck.mode',
  'nightdeck.volume',
  'nightdeck.moreSources',
  'nightdeck.view',
]

const lastBackup = ref('')

export function useSettings() {
  function set<K extends keyof Settings>(key: K, value: Settings[K]) {
    settings.value = { ...settings.value, [key]: value }
  }

  function reset() {
    settings.value = { ...DEFAULTS }
  }

  /** 打包所有本地数据成一个 JSON 文件，直接触发浏览器下载 */
  function exportBackup(): { ok: boolean; size: number } {
    const data: Record<string, unknown> = { _app: 'nightdeck', _at: new Date().toISOString() }
    for (const k of BACKUP_KEYS) {
      const raw = localStorage.getItem(k)
      if (raw) {
        try {
          data[k] = JSON.parse(raw)
        } catch {
          data[k] = raw
        }
      }
    }
    const text = JSON.stringify(data, null, 2)
    const blob = new Blob([text], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    const stamp = new Date().toISOString().slice(0, 10)
    a.href = url
    a.download = `nightdeck-backup-${stamp}.json`
    a.click()
    URL.revokeObjectURL(url)
    lastBackup.value = new Date().toLocaleTimeString('zh-CN')
    return { ok: true, size: text.length }
  }

  /** 从备份文件恢复：只写认识的键，别的一概忽略 */
  async function importBackup(file: File): Promise<{ restored: number }> {
    const text = await file.text()
    const data = JSON.parse(text)
    let restored = 0
    for (const k of BACKUP_KEYS) {
      if (data[k] === undefined) continue
      localStorage.setItem(k, typeof data[k] === 'string' ? data[k] : JSON.stringify(data[k]))
      restored++
    }
    if (data['nightdeck.settings']) settings.value = { ...DEFAULTS, ...data['nightdeck.settings'] }
    return { restored }
  }

  /** 清空本地数据（不动下载目录里的文件） */
  function clearLocal() {
    for (const k of [...BACKUP_KEYS, 'nightdeck.activeProvider']) localStorage.removeItem(k)
    settings.value = { ...DEFAULTS }
  }

  const backupCount = computed(() => BACKUP_KEYS.filter((k) => localStorage.getItem(k)).length)

  return { settings, set, reset, exportBackup, importBackup, clearLocal, backupCount, lastBackup }
}

export { BACKUP_KEYS }
