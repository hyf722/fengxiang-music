/**
 * Electron 主进程：负责
 * 1. 拉起 Python 后端（Flask，端口 8765），复用已在运行的实例
 * 2. 创建窗口加载本地页面
 * 3. 退出时清理子进程
 *
 * 打包后目录结构（resources/app 下）：
 *   main.js
 *   renderer/          ← Vue 构建产物
 *   backend/           ← app.py / auth.py / sessions.py / libs / musicdl
 */
const { app, BrowserWindow, dialog } = require('electron')
const { spawn } = require('node:child_process')
const net = require('node:net')
const path = require('node:path')
const fs = require('node:fs')

const PORT = 8765
const isDev = !app.isPackaged
let backendProc = null

/** 资源根目录：开发时是仓库里的 player/，打包后是 resources/app/ */
function resourceRoot() {
  return isDev ? path.join(__dirname, '..', '..') : path.join(process.resourcesPath, 'app')
}

function log(msg) {
  try {
    const dir = app.getPath('userData')
    fs.mkdirSync(dir, { recursive: true })
    fs.appendFileSync(path.join(dir, 'main.log'), `[${new Date().toISOString()}] ${msg}\n`)
  } catch {
    /* 日志失败不影响主流程 */
  }
}

function portOpen() {
  return new Promise((resolve) => {
    const socket = net.connect({ host: '127.0.0.1', port: PORT })
    const done = (ok) => {
      socket.destroy()
      resolve(ok)
    }
    socket.once('connect', () => done(true))
    socket.once('error', () => done(false))
    setTimeout(() => done(false), 400)
  })
}

async function waitForBackend(timeoutMs = 30000) {
  const start = Date.now()
  while (Date.now() - start < timeoutMs) {
    if (await portOpen()) return true
    await new Promise((r) => setTimeout(r, 300))
  }
  return false
}

/** 找 Python：优先随包携带的 runtime，其次系统 PATH 上的 python */
function resolvePython(root) {
  const bundled = process.platform === 'win32'
    ? path.join(root, 'runtime', 'python.exe')
    : path.join(root, 'runtime', 'bin', 'python3')
  if (fs.existsSync(bundled)) return bundled
  return process.platform === 'win32' ? 'python' : 'python3'
}

async function startBackend() {
  if (await portOpen()) {
    log('backend already listening, reuse')
    return
  }
  const root = resourceRoot()
  const script = path.join(root, 'app.py')
  if (!fs.existsSync(script)) {
    log(`app.py not found at ${script}`)
    return
  }
  const python = resolvePython(root)
  log(`starting backend: ${python} ${script}`)
  backendProc = spawn(python, [script, '--port', String(PORT)], {
    cwd: root,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONPATH: path.join(root, 'libs') },
    windowsHide: true,
    stdio: 'ignore',
  })
  backendProc.on('error', (err) => log(`backend spawn error: ${err}`))
  backendProc.on('exit', (code) => log(`backend exited code=${code}`))
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 960,
    minHeight: 600,
    backgroundColor: '#1a1a1a',
    show: false,
    title: '夜航 · 无损音乐',
    autoHideMenuBar: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
    },
  })

  win.once('ready-to-show', () => win.show())
  win.loadURL(`http://127.0.0.1:${PORT}/`)
  win.webContents.on('did-fail-load', (_e, code, desc) => {
    log(`did-fail-load ${code} ${desc}`)
  })
  return win
}

app.whenReady().then(async () => {
  log(`boot dev=${isDev}`)
  await startBackend()
  const ok = await waitForBackend()
  if (ok) {
    createWindow()
  } else {
    dialog.showErrorBox(
      '后端启动失败',
      `无法连接 127.0.0.1:${PORT}。\n请确认已安装 Python，或使用便携版运行时。`,
    )
    createWindow() // 仍然开窗口，让用户看到错误页（浏览器会显示连接失败）
  }

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

function killBackend() {
  if (backendProc && !backendProc.killed) {
    log('killing backend')
    try {
      backendProc.kill()
    } catch (err) {
      log(`kill backend failed: ${err}`)
    }
    backendProc = null
  }
}

app.on('window-all-closed', () => {
  killBackend()
  if (process.platform !== 'darwin') app.quit()
})
app.on('before-quit', killBackend)
process.on('exit', killBackend)
