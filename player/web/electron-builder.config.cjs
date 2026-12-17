/**
 * electron-builder 打包配置。
 * 产物：dist-app/夜航 Setup x.y.z.exe（安装器） + win-unpacked/（免安装目录）
 *
 * 打包内容：
 *   app/main.js        ← 主进程
 *   app/backend/       ← Flask 后端 + 依赖（libs / musicdl）
 *   app/dist/          ← Vue 构建产物（Flask 从这里托管）
 */
module.exports = {
  appId: 'com.nightdeck.music',
  productName: '夜航',
  copyright: 'Nightdeck',
  directories: {
    output: 'dist-app',
    buildResources: 'electron/resources',
  },
  files: [
    'electron/main.js',
    'package.json',
  ],
  extraResources: [
    { from: '../../dist', to: 'app/dist' },
    { from: '../../static', to: 'app/static', filter: ['**/*'] },
    { from: '../../app.py', to: 'app/app.py' },
    { from: '../../auth.py', to: 'app/auth.py' },
    { from: '../../sessions.py', to: 'app/sessions.py' },
    { from: '../../../libs', to: 'app/libs' },
    { from: '../../../musicdl/musicdl', to: 'app/musicdl' },
  ],
  win: {
    target: [{ target: 'nsis', arch: ['x64'] }],
    icon: 'electron/resources/icon.ico',
  },
  nsis: {
    oneClick: false,
    perMachine: false,
    allowToChangeInstallationDirectory: true,
    createDesktopShortcut: true,
    createStartMenuShortcut: true,
    shortcutName: '夜航',
    uninstallDisplayName: '夜航 · 无损音乐',
  },
}
