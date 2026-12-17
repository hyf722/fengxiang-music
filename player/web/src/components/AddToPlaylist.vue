<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { useLocalPlaylists } from '../composables/useLocalPlaylists'
import { useToast } from '../composables/useToast'
import { coverUrl } from '../api'
import type { Track } from '../api'

const props = defineProps<{
  track: Track | null
  /** 批量模式：多选后一次加进去 */
  tracks?: Track[]
}>()

const open = defineModel<boolean>({ default: false })

const store = useLocalPlaylists()
const { push } = useToast()

const creating = ref(false)
const newName = ref('')
const nameInput = ref<HTMLInputElement | null>(null)

/** 批量模式优先；单个模式退回 track */
const batch = computed(() => (props.tracks?.length ? props.tracks : props.track ? [props.track] : []))
const isBatch = computed(() => batch.value.length > 1)

const contains = computed(() => {
  if (!props.track) return new Set<string>()
  return new Set(store.playlistsContaining(props.track).map((p) => p.id))
})

watch(open, async (on) => {
  if (on) {
    window.addEventListener('keydown', onKey)
    await nextTick()
    return
  }
  window.removeEventListener('keydown', onKey)
  creating.value = false
  newName.value = ''
})

function onKey(e: KeyboardEvent) {
  if (e.key !== 'Escape') return
  // 正在填歌单名时先退出输入态，再按一次才关窗
  if (creating.value) {
    creating.value = false
    return
  }
  open.value = false
}

onUnmounted(() => window.removeEventListener('keydown', onKey))

async function startCreate() {
  creating.value = true
  newName.value = ''
  await nextTick()
  nameInput.value?.focus()
}

function submitCreate() {
  const name = newName.value.trim()
  if (!name) return
  const list = store.create(name, batch.value)
  push(`已创建歌单「${list.name}」${batch.value.length ? `并加入 ${batch.value.length} 首` : ''}`)
  creating.value = false
  newName.value = ''
  open.value = false
}

function toggle(listId: string, listName: string) {
  if (!batch.value.length) return
  // 批量：一次放进（或全部移出）
  if (contains.value.has(listId)) {
    for (const t of batch.value) store.removeTrack(listId, t)
    push(`已从「${listName}」移除 ${batch.value.length} 首`)
  } else {
    let ok = 0
    for (const t of batch.value) if (store.addTrack(listId, t)) ok++
    push(`已加入「${listName}」${ok} 首`)
  }
  open.value = false
}
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="open" class="mask" @click.self="open = false">
        <div class="dialog">
          <header class="head">
            <span class="head__title">添加到歌单</span>
            <button class="icon-btn" @click="open = false"><AppIcon name="close" :size="16" /></button>
          </header>

          <div v-if="isBatch" class="song">
            <span class="song__cover song__cover--ph"><AppIcon name="list" :size="16" /></span>
            <span class="song__text">
              <span class="song__title">已选 {{ batch.length }} 首</span>
              <span class="song__sub ellipsis">{{ batch.map((t) => t.title).join('、') }}</span>
            </span>
          </div>
          <div v-else-if="track" class="song">
            <img v-if="track.cover" class="song__cover" :src="coverUrl(track.cover)" alt="" />
            <span v-else class="song__cover song__cover--ph"><AppIcon name="disc" :size="16" /></span>
            <span class="song__text">
              <span class="song__title ellipsis">{{ track.title }}</span>
              <span class="song__sub ellipsis">{{ track.artists }}</span>
            </span>
          </div>

          <div class="create">
            <input
              v-if="creating"
              ref="nameInput"
              v-model="newName"
              class="create__input"
              placeholder="歌单名称，回车确认"
              maxlength="30"
              @keydown.enter="submitCreate"
              @keydown.esc.stop="creating = false"
            />
            <button v-else class="create__btn" @click="startCreate">
              <AppIcon name="plus" :size="14" />新建歌单
            </button>
          </div>

          <ul v-if="store.playlists.value.length" class="list">
            <li
              v-for="p in store.playlists.value"
              :key="p.id"
              class="item"
              @click="toggle(p.id, p.name)"
            >
              <span class="item__icon">
                <AppIcon :name="contains.has(p.id) ? 'heart-fill' : 'list'" :size="15" />
              </span>
              <span class="item__name ellipsis">{{ p.name }}</span>
              <span class="item__count">{{ p.tracks.length }} 首</span>
              <span v-if="contains.has(p.id)" class="item__tag">已在其中</span>
            </li>
          </ul>
          <p v-else class="empty">还没有本地歌单，点上面新建一个</p>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  z-index: 968;
  background: rgba(0, 0, 0, 0.42);
  display: grid;
  place-items: center;
}
.dialog {
  width: 380px;
  max-height: 76vh;
  display: flex;
  flex-direction: column;
  padding: 16px 18px 14px;
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-lg);
}

.head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.head__title { font-size: 15px; font-weight: 600; color: var(--text-1); }

.song {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  margin-bottom: 12px;
  border-radius: var(--radius-sm);
  background: var(--bg-sunken);
  border: 1px solid var(--line-soft);
}
.song__cover { width: 36px; height: 36px; border-radius: var(--radius-sm); object-fit: cover; flex: none; }
.song__cover--ph { display: grid; place-items: center; background: var(--bg-hover); color: var(--text-5); }
.song__text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.song__title { font-size: 13px; color: var(--text-1); }
.song__sub { font-size: 11px; color: var(--text-4); }

.create { margin-bottom: 10px; }
.create__btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 14px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-3);
  font-size: 13px;
  cursor: pointer;
  width: 100%;
  justify-content: center;
  transition: all 0.16s var(--ease);
}
.create__btn:hover { border-color: var(--brand); color: var(--brand); background: var(--brand-soft); }
.create__input {
  width: 100%;
  height: 32px;
  padding: 0 12px;
  border: 1px solid var(--brand);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--text-1);
  font-size: 13px;
  outline: none;
}

.list { list-style: none; margin: 0; padding: 0; overflow-y: auto; }
.item {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 42px;
  padding: 0 10px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: background 0.14s var(--ease);
}
.item:hover { background: var(--bg-hover); }
.item__icon { color: var(--text-4); display: grid; place-items: center; flex: none; }
.item:hover .item__icon { color: var(--brand); }
.item__name { flex: 1; min-width: 0; font-size: 13px; color: var(--text-1); }
.item__count { font-size: 11px; color: var(--text-4); flex: none; }
.item__tag {
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--brand-soft);
  color: var(--brand);
  flex: none;
}

.empty { margin: 0; padding: 22px 0; text-align: center; color: var(--text-4); font-size: 12px; }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.fade-enter-active,
.fade-leave-active { transition: opacity 0.18s var(--ease); }
.fade-enter-from,
.fade-leave-to { opacity: 0; }
</style>
