<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { api } from '../api'
import { useToast } from '../composables/useToast'
import { useLocalPlaylists } from '../composables/useLocalPlaylists'
import { useImportQueue } from '../composables/useImportQueue'

const emit = defineEmits<{
  imported: [provider: string, id: string, name: string, tracks: import('../api').RawTrack[]]
  /** 汽水链接导进来就是可播的，直接存成本地歌单 */
  saved: [id: string]
}>()

/** 从搜索框粘进来的链接 */
const props = defineProps<{ preset?: string }>()

const { push } = useToast()
const localStore = useLocalPlaylists()
const { progress, enqueue, clearDone } = useImportQueue()
const url = ref('')
const busy = ref(false)

/** 输入框里可能有多行，按空白切成若干链接 */
const links = computed(() => url.value.split(/[\s\n]+/).map((s) => s.trim()).filter(Boolean))
const sodaCount = computed(() => links.value.filter((u) => /(qishui|douyin)\.com/i.test(u)).length)

// 搜索框里粘的链接直接填好并自动导入。
// immediate 是必须的：面板挂载时 preset 往往已经设好了，等 watch 触发就晚了。
watch(
  () => props.preset,
  (v) => {
    if (!v) return
    url.value = v
    submit()
  },
  { immediate: true },
)

const EXAMPLES = [
  { label: '汽水', tip: 'https://qishui.douyin.com/s/xxxxx/' },
  { label: '网易云', tip: 'https://music.163.com/playlist?id=3778678' },
  { label: 'QQ音乐', tip: 'https://y.qq.com/n/ryqq/playlist/8806016883' },
]

async function submit() {
  const all = links.value
  if (!all.length) return

  // 汽水的排队后台导（一首歌单要几十秒，不能卡住面板）
  const rejected = enqueue(all)
  url.value = ''

  // 剩下的非汽水链接走原来的同步导入，一次一个
  if (!rejected.length) return
  const first = rejected[0]
  if (rejected.length > 1) push('非汽水链接一次只导一个，先处理第一个')

  busy.value = true
  try {
    const res = await api.importPlaylist(first)
    if (res.provider === 'soda') {
      const tracks = (res.tracks as unknown as import('../api').Track[]).filter((t) => t.url)
      const list = localStore.create(`${res.name}（汽水）`, tracks)
      push(`已导入《${res.name}》${list.tracks.length} 首，可直接播放`)
      emit('saved', list.id)
    } else {
      push(`已导入 ${res.count} 首，开始匹配免费音源…`)
      emit('imported', res.provider, res.playlist_id, `${res.provider} 歌单`, res.tracks)
    }
  } catch (err) {
    push(`导入失败：${(err as Error).message}`, true)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="importer">
    <div class="importer__row">
      <textarea
        v-model="url"
        class="importer__input"
        rows="2"
        placeholder="粘贴歌单链接，可一次贴多条（每行一个）。汽水的会自动排队导入"
        @keydown.enter.exact.prevent="submit"
      />
      <button class="btn btn--primary" :disabled="busy || !links.length" @click="submit">
        <AppIcon name="cloud" :size="14" />{{ busy ? '解析中…' : '导入' }}
      </button>
    </div>

    <!-- 批量队列进度：关掉面板也会继续跑 -->
    <div v-if="progress.total" class="queue">
      <span class="queue__text">
        汽水批量导入 {{ progress.done }}/{{ progress.total }}
        <template v-if="progress.running">· 正在处理…</template>
        <template v-else>· 已完成</template>
      </span>
      <button v-if="!progress.running" class="queue__btn" @click="clearDone()">清除记录</button>
    </div>

    <p v-if="sodaCount > 1" class="importer__detect">本次将导入 {{ sodaCount }} 个汽水歌单</p>

    <p class="importer__hint">
      <span v-for="e in EXAMPLES" :key="e.label" class="importer__eg">
        {{ e.label }}：<code>{{ e.tip }}</code>
      </span>
    </p>
    <p class="importer__note">
      汽水的分享链接能直接解析出可播放地址，导入后存在歌单里，不用再匹配；
      其它平台只解析曲目清单，播放时自动去免费音源找无损版本。
    </p>
  </div>
</template>

<style scoped>
.importer {
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--bg-panel);
}
.importer__row { display: flex; gap: 10px; align-items: flex-start; }
.importer__input {
  flex: 1;
  min-width: 0;
  min-height: 58px;
  padding: 9px 14px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--bg-root);
  color: var(--text-1);
  font-size: 13px;
  font-family: inherit;
  line-height: 1.6;
  outline: none;
  resize: vertical;
}
.importer__input:focus { border-color: var(--brand); }
.importer__input::placeholder { color: var(--text-4); }

.queue {
  display: flex; align-items: center; gap: 10px;
  margin-top: 10px; padding: 8px 12px;
  border-radius: 10px; background: var(--brand-soft);
}
.queue__text { flex: 1; font-size: 12px; color: var(--brand); }
.queue__btn {
  border: 0; background: transparent; color: var(--text-3);
  font-size: 12px; cursor: pointer; padding: 2px 4px;
}
.queue__btn:hover { color: var(--text-1); }

.importer__detect { margin: 8px 0 0; font-size: 11.5px; color: var(--text-3); }
.importer__hint { margin: 10px 0 0; font-size: 11px; color: var(--text-4); display: flex; flex-direction: column; gap: 4px; }
.importer__eg code { color: var(--text-3); font-family: var(--font-num); }
.importer__note { margin: 10px 0 0; font-size: 11.5px; line-height: 1.7; color: var(--text-4); }
</style>
