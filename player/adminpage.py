"""管理后台的数据概览页。

单独放一个模块，避免 app.py 继续变长；页面本身不含任何数据，
全部靠 /api/admin/overview 这个接口取，接口对非管理员返回 403。
"""

ADMIN_HTML = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>蜂享音乐 · 管理概览</title>
<link rel="icon" href="/favicon.svg">
<style>
  :root {
    --brand: #00cb64; --brand-soft: rgba(0,203,100,.14); --on-brand: #04150c;
    --bg: #121212; --panel: #1c1c1c; --line: #2b2b2b;
    --t1: #fff; --t2: #d9d9d9; --t3: #a6a6a6; --t4: #7a7a7a; --danger: #fe2c55;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 28px 18px 60px;
    background: var(--bg); color: var(--t2);
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 14px; line-height: 1.6;
    -webkit-font-smoothing: antialiased;
  }
  .wrap { max-width: 920px; margin: 0 auto; }
  header { display: flex; align-items: center; gap: 10px; margin-bottom: 6px; }
  header img { width: 30px; height: 30px; border-radius: 8px; }
  h1 { margin: 0; font-size: 20px; color: var(--t1); font-weight: 650; }
  .sub { color: var(--t4); font-size: 12.5px; margin: 0 0 22px; }
  .grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
  @media (min-width: 700px) { .grid { grid-template-columns: repeat(3, 1fr); } }
  .card {
    background: var(--panel); border: 1px solid var(--line);
    border-radius: 14px; padding: 14px 16px;
  }
  .card__k { font-size: 11.5px; color: var(--t4); margin-bottom: 6px; }
  .card__v { font-size: 24px; color: var(--t1); font-weight: 650; letter-spacing: -.3px; }
  .card__v small { font-size: 12px; color: var(--t3); font-weight: 400; margin-left: 4px; }
  h2 { font-size: 14px; color: var(--t3); margin: 30px 0 12px; font-weight: 600; }
  table { width: 100%; border-collapse: collapse; background: var(--panel);
          border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
  th, td { text-align: left; padding: 10px 14px; font-size: 13px; border-bottom: 1px solid var(--line); }
  th { color: var(--t4); font-weight: 500; font-size: 12px; }
  tr:last-child td { border-bottom: 0; }
  td.num { text-align: right; font-variant-numeric: tabular-nums; }
  .ok { color: var(--brand); }
  .bad { color: var(--danger); }
  .pill { display: inline-block; padding: 1px 8px; border-radius: 999px;
          font-size: 11px; background: var(--brand-soft); color: var(--brand); }
  .pill--muted { background: rgba(255,255,255,.07); color: var(--t3); }
  .err { padding: 16px; border-radius: 12px; background: rgba(254,44,85,.1);
         border: 1px solid rgba(254,44,85,.3); color: #ffb3c2; }
  a { color: var(--brand); }
  .foot { margin-top: 26px; font-size: 12px; color: var(--t4); }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <img src="/logo.svg" alt="">
    <h1>管理概览</h1>
  </header>
  <p class="sub" id="sub">正在读取…</p>
  <div id="body"></div>
  <p class="foot">数据只对本机管理员可见 · <a href="/">返回播放器</a> · <a href="/install">安装页</a></p>
</div>

<script>
const fmtBytes = (n) => {
  if (!n) return '0 B'
  const u = ['B','KB','MB','GB','TB']
  let i = 0, v = n
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++ }
  return `${v.toFixed(v >= 100 || i === 0 ? 0 : 1)} ${u[i]}`
}
const fmtTime = (ts) => ts ? new Date(ts * 1000).toLocaleString('zh-CN', { hour12: false }) : '—'
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))

function card(k, v, suffix) {
  return `<div class="card"><div class="card__k">${k}</div>
    <div class="card__v">${v}${suffix ? `<small>${suffix}</small>` : ''}</div></div>`
}

async function load() {
  const body = document.getElementById('body')
  const sub = document.getElementById('sub')
  let d
  try {
    const r = await fetch('/api/admin/overview')
    if (r.status === 403) {
      sub.textContent = ''
      body.innerHTML = '<div class="err">需要管理员权限。请用最初创建的那个账号登录后再打开本页。</div>'
      return
    }
    if (!r.ok) throw new Error('HTTP ' + r.status)
    d = await r.json()
  } catch (e) {
    sub.textContent = ''
    body.innerHTML = `<div class="err">读取失败：${esc(e.message)}</div>`
    return
  }

  sub.innerHTML = `服务器时间 ${esc(d.server.time_text)} · 运行 ${esc(d.server.uptime_text)} · Python ${esc(d.server.python)}`

  const u = d.users, da = d.data, st = d.storage, bk = d.backups
  body.innerHTML = `
    <div class="grid">
      ${card('用户', u.count, u.owners ? `${u.owners} 个管理员` : '')}
      ${card('收藏', da.favorites_total, da.favorites_users + ' 人收藏过')}
      ${card('自建歌单', da.playlists_total, da.playlists_users + ' 人有歌单')}
      ${card('平台绑定', da.sessions_platforms, da.sessions_users + ' 人绑过')}
      ${card('下载缓存', da.downloads_files, fmtBytes(da.downloads_bytes))}
      ${card('匹配缓存', da.matches, '首')}
    </div>

    <h2>数据自检</h2>
    <table>
      <tr><th>数据文件</th><th>状态</th><th class="num">大小</th><th class="num">更新时间</th></tr>
      ${d.files.map((f) => `<tr>
        <td class="mono">${esc(f.name)}</td>
        <td>${f.ok ? '<span class="ok">正常</span>' : '<span class="bad">损坏或无法解析</span>'}</td>
        <td class="num">${fmtBytes(f.bytes)}</td>
        <td class="num">${fmtTime(f.mtime)}</td>
      </tr>`).join('')}
    </table>

    <h2>服务器</h2>
    <table>
      <tr><th>项目</th><th class="num">值</th></tr>
      <tr><td>磁盘总量 / 剩余</td><td class="num">${fmtBytes(st.disk_total)} / ${fmtBytes(st.disk_free)}（已用 ${st.disk_used_pct}%）</td></tr>
      <tr><td>部署目录占用</td><td class="num">${fmtBytes(st.app_bytes)}</td></tr>
      <tr><td>备份份数</td><td class="num">${bk.count} 份 · ${fmtBytes(bk.bytes)}</td></tr>
      <tr><td>最近备份</td><td class="num">${esc(bk.latest || '—')}</td></tr>
      <tr><td>备份时间</td><td class="num">${fmtTime(bk.latest_at)}</td></tr>
    </table>

    <h2>用户</h2>
    <table>
      <tr><th>账号</th><th>角色</th><th class="num">收藏</th><th class="num">歌单</th><th class="num">绑定平台</th><th class="num">注册时间</th></tr>
      ${u.list.map((x) => `<tr>
        <td>${esc(x.name)}</td>
        <td>${x.role === 'owner' ? '<span class="pill">管理员</span>' : '<span class="pill pill--muted">成员</span>'}</td>
        <td class="num">${x.favorites}</td>
        <td class="num">${x.playlists}</td>
        <td class="num">${x.sessions}</td>
        <td class="num">${fmtTime(x.created_at)}</td>
      </tr>`).join('')}
    </table>
  `
}
load()
</script>
</body>
</html>'''
