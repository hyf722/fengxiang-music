<script setup lang="ts">
import { onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { api } from '../api'
import { useToast } from '../composables/useToast'

/**
 * 管理员面板：邀请码 + 成员列表。
 * 只有 role=owner 的账号看得到（父组件负责判断）。
 */
const { push } = useToast()

const invite = ref('')
const saved = ref('')
const lockedByEnv = ref(false)
const users = ref<
  { uid: string; name: string; role: string; created: number; lastSeen: number }[]
>([])
const loading = ref(true)
const saving = ref(false)
const removing = ref('')

function randomCode(): string {
  const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  let out = ''
  for (let i = 0; i < 8; i++) out += alphabet[Math.floor(Math.random() * alphabet.length)]
  return out
}

async function load() {
  loading.value = true
  try {
    const r = await api.adminInvite()
    invite.value = r.invite
    saved.value = r.invite
    lockedByEnv.value = r.locked_by_env
    users.value = r.users.map((u) => ({
      uid: u.uid,
      name: u.name,
      role: u.role,
      created: u.created,
      lastSeen: u.last_seen || 0,
    }))
  } catch (err) {
    push(`读取失败：${(err as Error).message}`, true)
  } finally {
    loading.value = false
  }
}

async function save() {
  if (saving.value || lockedByEnv.value) return
  saving.value = true
  try {
    const r = await api.setInvite(invite.value.trim())
    saved.value = r.invite
    invite.value = r.invite
    push(r.invite ? '邀请码已更新' : '已关闭邀请码，任何人都能注册')
  } catch (err) {
    push(`保存失败：${(err as Error).message}`, true)
  } finally {
    saving.value = false
  }
}

async function removeUser(uid: string, name: string) {
  if (removing.value) return
  if (!window.confirm(`确定删除账号「${name}」？他的平台绑定会一起消失。`)) return
  removing.value = uid
  try {
    const r = await api.dropUser(uid)
    users.value = r.users.map((u) => ({
      uid: u.uid,
      name: u.name,
      role: u.role,
      created: u.created,
      lastSeen: u.last_seen || 0,
    }))
    push(`已删除 ${name}`)
  } catch (err) {
    push(`删除失败：${(err as Error).message}`, true)
  } finally {
    removing.value = ''
  }
}

async function copy() {
  if (!saved.value) return
  try {
    await navigator.clipboard.writeText(saved.value)
    push('邀请码已复制')
  } catch {
    push('复制失败，手动选中吧', true)
  }
}

function fmtDate(ts: number): string {
  if (!ts) return ''
  const d = new Date(ts * 1000)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** 把时间戳说成「3 天前」这种，成员列表里更好读 */
function fmtAgo(ts: number): string {
  if (!ts) return ''
  const diff = Math.floor(Date.now() / 1000) - ts
  if (diff < 3600) return `${Math.max(1, Math.floor(diff / 60))} 分钟前`
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`
  if (diff < 86400 * 30) return `${Math.floor(diff / 86400)} 天前`
  return `${Math.floor(diff / 86400 / 30)} 个月前`
}

/**
 * 重置成员密码。
 *
 * 朋友忘了密码，删号重建会连歌单和平台绑定一起丢，
 * 所以给个临时密码让他登录后自己改。
 */
async function resetPassword(uid: string, name: string) {
  const pwd = window.prompt(`给「${name}」设置一个临时密码（至少 6 位）：`)
  if (!pwd) return
  if (pwd.length < 6) {
    push('密码至少 6 位', true)
    return
  }
  try {
    await api.resetPassword(uid, pwd)
    push(`已重置 ${name} 的密码，他现在所有设备都会掉线`)
  } catch (err) {
    push(`重置失败：${(err as Error).message}`, true)
  }
}

/** 踢下线：不动密码，只作废当前登录状态 */
async function kick(uid: string, name: string) {
  if (!window.confirm(`把「${name}」踢下线？他需要重新登录。`)) return
  try {
    await api.kickUser(uid)
    push(`已让 ${name} 下线`)
  } catch (err) {
    push(`操作失败：${(err as Error).message}`, true)
  }
}

onMounted(load)
</script>

<template>
  <section class="group">
    <h3 class="group__title">邀请码</h3>
    <p class="note">
      朋友注册时要填这个。留空等于关掉邀请限制，谁拿到地址都能注册。
    </p>

    <div v-if="lockedByEnv" class="invite">
      <input class="invite__input" :value="saved" readonly />
      <span class="invite__lock">由环境变量 SHIYIN_INVITE 控制</span>
    </div>

    <template v-else>
      <div class="invite">
        <input
          v-model="invite"
          class="invite__input"
          maxlength="32"
          placeholder="留空 = 关闭邀请限制"
          :disabled="loading"
        />
        <button class="btn btn--sm" title="随机生成" @click="invite = randomCode()">
          <AppIcon name="refresh" :size="13" />
        </button>
        <button v-if="saved" class="btn btn--sm" title="复制" @click="copy">
          <AppIcon name="check" :size="13" />
        </button>
      </div>
      <div class="acts">
        <button class="btn btn--sm btn--primary" :disabled="saving || invite.trim() === saved" @click="save">
          {{ saving ? '保存中…' : '保存邀请码' }}
        </button>
      </div>
    </template>

    <h3 class="group__title group__title--gap">成员（{{ users.length }}）</h3>
    <ul class="members">
      <li v-for="u in users" :key="u.uid" class="member">
        <div class="member__main">
          <span class="member__name">{{ u.name }}</span>
          <span v-if="u.role === 'owner'" class="member__tag">管理员</span>
          <span class="member__date">
            {{ fmtDate(u.created) }} 加入<template v-if="u.lastSeen"> · 最近 {{ fmtAgo(u.lastSeen) }}</template>
          </span>
        </div>
        <div v-if="u.role !== 'owner'" class="member__acts">
          <button class="member__btn" @click="resetPassword(u.uid, u.name)">重置密码</button>
          <button class="member__btn" @click="kick(u.uid, u.name)">踢下线</button>
          <button class="member__del" :disabled="removing === u.uid" @click="removeUser(u.uid, u.name)">
            删除
          </button>
        </div>
      </li>
    </ul>

    <!-- 数据概览单独开一页：数量、自检、磁盘和备份状态 -->
    <a class="overview" href="/admin" target="_blank" rel="noopener">
      <span class="overview__main">
        <span class="overview__title">数据概览</span>
        <span class="overview__sub">收藏 / 歌单 / 绑定数、数据文件自检、磁盘与备份状态</span>
      </span>
      <span class="overview__go">打开 ↗</span>
    </a>
  </section>
</template>

<style scoped>
.overview {
  display: flex; align-items: center; gap: 10px;
  margin-top: 18px; padding: 12px 14px;
  border: 1px solid var(--line); border-radius: 12px;
  background: var(--bg-root); text-decoration: none;
}
.overview:hover { border-color: var(--line-strong); background: var(--bg-hover); }
.overview__main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.overview__title { font-size: 13px; color: var(--text-1); }
.overview__sub { font-size: 11.5px; color: var(--text-4); }
.overview__go { flex: none; font-size: 12px; color: var(--brand); }

.invite { display: flex; align-items: center; gap: 8px; }
.invite__input {
  flex: 1;
  min-width: 0;
  height: 32px;
  padding: 0 12px;
  border: 1px solid var(--line-strong);
  border-radius: 8px;
  background: var(--bg-panel);
  color: var(--text-1);
  font-family: var(--font-num);
  font-size: 13px;
  letter-spacing: 0.08em;
  outline: none;
}
.invite__input:focus { border-color: var(--brand); }
.invite__input:disabled { background: var(--bg-sunken); }
.invite__lock { font-size: 11px; color: var(--text-4); flex: none; }

.acts { display: flex; gap: 8px; margin-top: 10px; }

.group__title--gap { margin-top: 22px; }

.members { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
.member {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  padding: 4px 8px;
  border-radius: 6px;
  font-size: 12px;
}
.member:hover { background: var(--bg-hover); }
.member__main { display: flex; align-items: center; gap: 8px; min-width: 0; flex: 1; }
.member__name { color: var(--text-1); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.member__tag {
  font-size: 10px;
  color: var(--brand);
  background: var(--brand-soft);
  padding: 1px 6px;
  border-radius: 999px;
  flex: none;
}
.member__date {
  margin-left: auto;
  color: var(--text-5);
  font-size: 11px;
  white-space: nowrap;
  flex: none;
}
.member__acts { display: flex; align-items: center; gap: 2px; flex: none; }
.member__btn,
.member__del {
  border: 0;
  background: none;
  color: var(--text-4);
  font-size: 11px;
  cursor: pointer;
  padding: 2px 5px;
  border-radius: 4px;
  white-space: nowrap;
}
.member__btn:hover { color: var(--brand); background: var(--brand-soft); }
.member__del:hover { color: var(--danger); }
.member__del:disabled { opacity: 0.5; cursor: default; }

/* 手机上面板窄，操作按钮换行排 */
@media (max-width: 768px) {
  .member { flex-wrap: wrap; }
  .member__main { flex-basis: 100%; }
  .member__acts { margin-left: auto; }
}
</style>
