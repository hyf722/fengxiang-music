# 蜂享音乐（Fengxiang Music）

一个**多端音乐播放器**开源项目：同一套 Flask 后端 API，驱动 Vue 3 Web 端、.NET 8 WPF Windows 客户端和 Kotlin / Jetpack Compose Android 原生客户端。

![Fengxiang Music logo](player/web/public/logo-192.png)

## 在线体验

**网页地址：<https://beelab.tech:8765/>**

这是维护者部署的公开网页版入口，电脑浏览器会显示桌面布局，手机浏览器会自动切换为移动布局。登录账号、收藏、歌单及下载缓存保存在该实例服务器，请勿填写或上传敏感信息。

## 高规格在线音乐入口

Web 侧栏的「高规格音乐」、发现页的「高规格在线音乐」按钮、手机底部「高规格」标签，Windows 侧栏/推荐页的同名入口，以及 Android 发现页的金色卡片，都会进入专门的在线 Hi-Res / 真无损查找页（详见 [docs/HIRES_ENTRY.md](docs/HIRES_ENTRY.md)）：

- 默认范围：**仅 Hi-Res（已校验真无损且位深 > 16bit 或采样率 > 44.1kHz）**，也可切换「真无损（含 Hi-Res）」。
- 结果只显示读取真实音频头并通过校验的在线曲目，显示实际采样率/位深，可直接点击播放。
- 在线源随曲库和可用性变化；入口不新增音乐来源、不绕过平台授权、不重编码音频。

## 它能做什么

- **搜索与播放**：多源并发搜索、分页/更多结果、无损与 SQ 标记、播放队列、切歌与进度控制。
- **真无损校验与音质分层**：读取 FLAC STREAMINFO / WAV fmt / MPEG 帧头，识别假无损；显示真实采样率与位深；支持智能、音质优先、仅无损、仅 Hi-Res 四种偏好（见 [docs/AUDIO_QUALITY.md](docs/AUDIO_QUALITY.md)）。
- **账号与收藏**：登录/邀请码注册、服务端收藏同步、历史与本地歌单同步。
- **平台歌单**：扫码绑定支持的平台账号，读取歌单并把曲目匹配到可用音源（不同平台接口可用性取决于第三方服务与合规授权）。
- **下载与缓存**：下载任务、服务器缓存音频，Web/移动/桌面端共享登录态。
- **多端体验**：响应式 Web 与 PWA、Windows 原生 WPF/LibVLC 播放器、Android Compose/Media3 原生播放器。
- **可配置连接**：客户端可连接你自行部署的服务端，默认值均为本地示例，不包含任何私钥或生产地址。

> 详细功能列表与已知限制以各端源码和项目 Issues 为准；第三方平台接口可能变化，使用时请遵守平台条款与内容版权。

> 本项目仅供学习、研究和自有合法内容管理使用。音乐内容、平台账号与第三方接口的权利归各自权利人所有；请遵守所在地法律及各平台的服务条款，不要用它抓取、传播或商业使用未获授权的内容。

## 目录

```
player/                    Flask API + Vue 3 Web 前端
  app.py                   服务端入口与 API
  web/                     Vue 3 + Vite 前端源码
    src/                   页面、组件、composables 与接口封装
    public/                PWA 图标与 manifest
    electron/              Electron 桌面壳源码
    src-tauri/             可选 Tauri 桌面壳源码
pc-native/                 Windows 原生客户端（.NET 8 + WPF + LibVLCSharp）
  FengxiangMusic.Pc/       主程序
  FengxiangMusic.Pc.Tests/ xUnit 单元测试
android-native/            Android 原生客户端（Kotlin + Compose，2.3.0）
```

## 本地运行

### 1. 服务端与 Web 端

需要 Python 3.11+、Node.js 18+、pnpm。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

cd player\web
pnpm install
pnpm run build          # 输出到 player\dist
cd ..\..

python player\app.py --port 8765
```

浏览器打开 `http://127.0.0.1:8765/`，按页面提示登录或使用邀请码注册。

> 服务端还依赖上游 `musicdl` 项目。由于其许可证为 PolyForm Noncommercial，本仓库不重新分发其源码或二进制，请按照 `THIRD_PARTY_NOTICES.md` 的说明自行获取到项目根目录的 `musicdl/`，并按上游要求安装它自己的依赖、遵守许可证。按需补齐 `musicdl` 后，再安装 `requirements.txt` 中列出的其他依赖。也可参考 `.env.example` 在进程管理器中设置服务端变量（应用不会自动读取 `.env` 文件）。

### 2. Windows 原生客户端

需要 .NET 8 SDK；运行或发布时还需要 Windows x64 的 LibVLC 原生库（由 NuGet 包 `VideoLAN.LibVLC.Windows` 提供）。

```powershell
dotnet build pc-native\FengxiangMusic.sln -c Debug
dotnet test pc-native\FengxiangMusic.sln -c Debug
.\pc-native\publish.ps1
```

默认服务器地址是 `http://127.0.0.1:8765/`。连接其他服务时使用启动参数：

```powershell
.\FengxiangMusic.Pc.exe --base-url=https://your-music-server.example/
```

也可通过环境变量 `FENGXIANG_BASE_URL` 覆盖。应用使用 DPAPI 保护登录 Cookie；本地数据默认写入用户目录的 `FengxiangMusic` 文件夹，设置 `FENGXIANG_DATA_DIR` 可改位置。

### 3. Android 原生客户端

需要 JDK 17、Android SDK 34、Gradle 8.7。仓库不包含 `local.properties`、签名密钥或 APK：

```powershell
copy android-native\local.properties.example android-native\local.properties
# 编辑 local.properties 中的 sdk.dir
cd android-native
gradle testDebugUnitTest
gradle assembleDebug
```

Debug 包默认允许在局域网使用 HTTP 调试；正式包只允许 HTTPS。运行时可在登录页的服务器地址入口填写你自己的服务地址。该默认地址是占位符 `https://music.example.com`，不是可用服务。

## 配置与密钥

本仓库是纯源码导出，不包含以下运行时内容（均已由 `.gitignore` 排除）：

- 服务端的 `.sessions.json`、`.users.json`、`.favorites.json`、`.playlists.json`、`.matches.json` 以及下载/输出目录；
- 任何 `.env`、Cookie、访问令牌、私钥、证书、APK、exe、日志、数据库或构建产物；
- Android 的 `local.properties`、签名密钥（keystore）与密码；
- 本机绝对路径与个人服务器地址。

自己部署时，请在自己的环境或密钥管理系统中填写域名、TLS 证书、邀请码和 API 凭据，不要提交到 Git。配置示例见 `.env.example` 与 `android-native/local.properties.example`。

## 测试

```powershell
dotnet test pc-native\FengxiangMusic.sln -c Debug
python -m unittest discover -s player\tests -p "test_audio_quality.py" -v
cd android-native; gradle testDebugUnitTest
cd ..\player\web; pnpm run build
```

> 音质偏好：`smart` 速度优先并避开已识别的假无损；`high` 多等几秒比较各源真实规格；`lossless`/`hires` 只返回通过文件头校验的真无损/Hi-Res，可能没有结果。当前只对 FLAC、PCM/float WAV 与 MP3 文件头作可靠判定；不改变原音频流、不重编码。

私有部署记录、账号数据、验收日志和内部服务器配置不随本开源仓库发布。

## 部署到服务器

生产部署（Python 虚拟环境、Gunicorn、systemd、Nginx 反向代理与 HTTPS、防火墙/备份、Windows 发布包和 Android 签名）请见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。文章中的域名、邮箱、路径和邀请码全部是占位符，请替换成你自己的配置，且不要提交到 Git。

## 许可证

本项目自有代码采用 [MIT License](LICENSE)。第三方依赖和 `musicdl` 的许可证各自独立，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 安全

如果你发现密钥泄漏或安全问题，请不要在公开 Issue 中贴出利用细节，按 [SECURITY.md](SECURITY.md) 的方式私下报告。
