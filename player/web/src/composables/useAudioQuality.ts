import { shallowRef } from 'vue'

/** 音质偏好会随每次搜索/点播匹配/歌单匹配请求发送到服务端。
 *  - smart：速度优先，拿到可靠无损即用
 *  - high：等主力源返回后比较真实规格，选最高档
 *  - lossless：只接受通过文件头校验的真无损
 *  - hires：只接受真实规格高于 CD（位深>16 或采样率>44.1kHz）的 Hi-Res
 */
export type AudioQualityMode = 'smart' | 'high' | 'lossless' | 'hires'

export interface AudioQualityOption {
  value: AudioQualityMode
  label: string
  hint: string
}

export const AUDIO_QUALITY_OPTIONS: AudioQualityOption[] = [
  { value: 'smart', label: '智能', hint: '速度优先，自动避开已识别的假无损' },
  { value: 'high', label: '音质优先', hint: '稍等几秒，比较各源真实规格后选最高' },
  { value: 'lossless', label: '仅无损', hint: '只播放通过文件头校验的 FLAC / PCM WAV' },
  { value: 'hires', label: '仅 Hi-Res', hint: '只播放真实高于 CD 规格的 Hi-Res（更高规格通常更少见）' },
]

const STORAGE_KEY = 'nightdeck.audioQuality'
const VALID = new Set(AUDIO_QUALITY_OPTIONS.map((o) => o.value))

function normalize(value: unknown): AudioQualityMode {
  return typeof value === 'string' && VALID.has(value as AudioQualityMode) ? (value as AudioQualityMode) : 'smart'
}

function load(): AudioQualityMode {
  try {
    return normalize(localStorage.getItem(STORAGE_KEY))
  } catch {
    return 'smart'
  }
}

const quality = shallowRef<AudioQualityMode>(load())

export function qualityLabel(value: AudioQualityMode): string {
  return AUDIO_QUALITY_OPTIONS.find((o) => o.value === value)?.label || '智能'
}

export function useAudioQuality() {
  function setQuality(value: AudioQualityMode) {
    quality.value = normalize(value)
    try {
      localStorage.setItem(STORAGE_KEY, quality.value)
    } catch {
      /* 隐私模式无法写本地存储时仍保留当前会话的选择 */
    }
  }

  return { quality, setQuality, options: AUDIO_QUALITY_OPTIONS, label: qualityLabel }
}
