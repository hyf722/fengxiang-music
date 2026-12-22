<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { api } from '../api'
import { useToast } from '../composables/useToast'

const props = defineProps<{
  provider: string
  label: string
}>()

const open = defineModel<boolean>({ default: false })
const emit = defineEmits<{ imported: [] }>()

const { push } = useToast()
const text = ref('')
const busy = ref(false)

/** 各平台需要的关键字段；扫码走不通时用它兜底 */
const PROVIDER_FIELDS: Record<string, { key: string; hint: string; desc: string }[]> = {
  soda: [
    { key: 'iid', hint: 'iid', desc: '设备安装 ID' },
    { key: 'device_id', hint: 'device_id', desc: '设备 ID' },
    { key: 'x_helios', hint: 'X-Helios', desc: '请求头签名' },
    { key: 'x_medusa', hint: 'X-Medusa', desc: '请求头签名' },
  ],
  netease: [
    { key: 'MUSIC_U', hint: 'MUSIC_U', desc: '只复制这一个值即可，后端自动验证' },
  ],
  wechat: [
    { key: 'uin', hint: 'uin', desc: 'QQ 号' },
    { key: 'qm_keyst', hint: 'qm_keyst', desc: 'QQ音乐登录态' },
  ],
  qq: [
    { key: 'uin', hint: 'uin', desc: 'QQ 号' },
    { key: 'qm_keyst', hint: 'qm_keyst', desc: 'QQ音乐登录态' },
  ],
  bilibili: [
    { key: 'SESSDATA', hint: 'SESSDATA', desc: '登录态主 cookie' },
    { key: 'bili_jct', hint: 'bili_jct', desc: 'CSRF token' },
  ],
}

const fields = computed(() => PROVIDER_FIELDS[props.provider] || [
  { key: 'cookie', hint: 'cookie', desc: '登录态' },
])

/** 各平台取 cookie 的说明 */
const GUIDE: Record<string, string> = {
  soda:
    '汽水音乐没有网页版，搜索接口要 App 的设备签名，匿名调用只会返回空。' +
    '请用抓包工具（Reqable / mitmproxy / Charles）抓汽水 App 里任意一次搜索请求，' +
    '把请求头里的 X-Helios、X-Medusa 和 URL 里的 iid、device_id 贴进来，四项缺一不可。' +
    '凭证会过期（通常几天到几周），搜索开始返回 0 条时重新抓一次即可。',
  netease: '浏览器打开 music.163.com 并登录 → F12 → Application（应用）→ Cookies → https://music.163.com → 复制 MUSIC_U 的值，直接贴到下面即可（会自动验证）。也支持粘贴整段 Cookie。',
  wechat: '浏览器打开 y.qq.com 用微信登录后，F12 → Application → Cookies，复制 uin 和 qm_keyst。',
  qq: '浏览器打开 y.qq.com 登录后，F12 → Application → Cookies，复制 uin 和 qm_keyst。',
  bilibili: '浏览器打开 bilibili.com 登录后，F12 → Application → Cookies，复制 SESSDATA 和 bili_jct。',
}

/** 把用户贴的内容解析成扁平字典：支持 JSON、cookie 串、key=value 文本 */
function parse(raw: string): Record<string, string> {
  const out: Record<string, string> = {}
  const trimmed = raw.trim()
  if (!trimmed) return out
  const text = trimmed.replace(/^(?:cookie|set-cookie)\s*:\s*/i, '')

  // 先试 JSON
  if (text.startsWith('{')) {
    try {
      const walk = (obj: unknown) => {
        if (!obj || typeof obj !== 'object') return
        for (const [k, v] of Object.entries(obj as Record<string, unknown>)) {
          if (v && typeof v === 'object') walk(v)
          else if (v !== null && v !== undefined && String(v).trim()) out[k.trim()] = String(v).trim()
        }
      }
      walk(JSON.parse(text))
      return out
    } catch {
      /* 不是合法 JSON，继续按文本解析 */
    }
  }

  // cookie 串 / key=value 行
  for (const part of text.split(/[;\n&]/)) {
    const s = part.trim()
    if (!s.includes('=')) continue
    const i = s.indexOf('=')
    const k = s.slice(0, i).trim().replace(/^[-–—\s]+/, '')
    const v = s.slice(i + 1).trim().replace(/^["']|["']$/g, '')
    if (k && v) out[k] = v
  }
  // 最简用法：只复制了 MUSIC_U 的值，没有 key=value
  if (!Object.keys(out).length && props.provider === 'netease' && /^[A-Za-z0-9_%+./=-]{20,}$/.test(trimmed)) {
    out.MUSIC_U = trimmed
  }
  return out
}

async function submit() {
  const payload = parse(text.value)
  if (!Object.keys(payload).length) {
    push('没解析出任何字段，检查下粘贴内容', true)
    return
  }
  busy.value = true
  try {
    const res = await api.importCredential(props.provider, payload)
    // 汽水这类没有网页版可对照的平台，服务端会顺手试搜一次告诉我们能不能用
    const test = (res as { test?: { ok: boolean; count: number; message: string; sample?: string } }).test
    if (test) {
      if (test.ok) {
        push(`汽水可用：测试搜到 ${test.count} 首${test.sample ? `，如「${test.sample}」` : ''}`)
      } else {
        push(`凭证已保存，但不可用：${test.message}`, true)
      }
    } else {
      const nickname = (res as { user?: { nickname?: string } }).user?.nickname
      push(nickname ? `已绑定 ${props.label}：${nickname}` : (res.message || `已导入 ${props.label}`))
    }
    await emit('imported')
    // 不可用就留着面板，方便直接改
    if (!test || test.ok) {
      open.value = false
      text.value = ''
    }
  } catch (err) {
    const msg = (err as Error).message.replace(/^(ValueError|RuntimeError):\s*/, '')
    push(`绑定失败：${msg}`, true)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="open" class="mask" @click.self="open = false">
        <div class="dialog">
          <header class="dialog__head">
            <span class="dialog__title">绑定 {{ label }}（Cookie）</span>
            <button class="icon-btn" @click="open = false"><AppIcon name="close" :size="16" /></button>
          </header>

          <p class="dialog__tip">
            {{ GUIDE[provider] || '把登录后的 cookie 贴进来即可。' }}
          </p>

          <ul class="fields">
            <li v-for="f in fields" :key="f.key">
              <code>{{ f.hint }}</code>
              <span>{{ f.desc }}</span>
            </li>
          </ul>

          <textarea
            v-model="text"
            class="input"
            rows="7"
            spellcheck="false"
            placeholder='最简单：只粘贴 MUSIC_U 的值
也支持：
1) Cookie 整行（MUSIC_U=...; __csrf=...）
2) JSON 或逐行 key=value'
          ></textarea>

          <footer class="dialog__foot">
            <button class="btn btn--sm" @click="open = false">取消</button>
            <button class="btn btn--sm btn--primary" :disabled="busy || !text.trim()" @click="submit">
              {{ busy ? '验证中…' : '验证并绑定' }}
            </button>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  z-index: 970;
  background: rgba(0, 0, 0, 0.42);
  display: grid;
  place-items: center;
}
.dialog {
  width: 560px;
  max-height: 86vh;
  display: flex;
  flex-direction: column;
  padding: 18px 20px 16px;
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-lg);
}
.dialog__head { display: flex; align-items: center; justify-content: space-between; }
.dialog__title { font-size: 16px; font-weight: 600; color: var(--text-1); }

.dialog__tip {
  margin: 10px 0 12px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--text-3);
}

.fields {
  list-style: none;
  margin: 0 0 12px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
  border: 1px solid var(--line-soft);
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px 14px;
}
.fields li { display: flex; align-items: baseline; gap: 7px; font-size: 11px; color: var(--text-4); }
.fields code {
  font-family: var(--font-num);
  font-size: 11px;
  color: var(--brand);
  background: var(--brand-soft);
  padding: 1px 5px;
  border-radius: 3px;
}

.input {
  width: 100%;
  flex: 1;
  min-height: 140px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
  color: var(--text-1);
  font-family: var(--font-num);
  font-size: 12px;
  line-height: 1.6;
  resize: vertical;
  outline: none;
}
.input:focus { border-color: var(--brand); background: var(--bg-panel); }
.input::placeholder { color: var(--text-5); }

.dialog__foot { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }

.fade-enter-active,
.fade-leave-active { transition: opacity 0.18s var(--ease); }
.fade-enter-from,
.fade-leave-to { opacity: 0; }
</style>
