# 高规格在线音乐入口（2026-12-19）

在三端都增加了显眼、独立的入口，不再让用户先知道搜索框里藏着一个“音质偏好”下拉。

## 入口位置

### Web

- 侧栏主导航新增「高规格音乐」（金色波形图标，位于「搜索」下方）。
- 「发现音乐」首页 Hero 区新增按钮「高规格在线音乐 · 真无损 / Hi-Res」。
- 手机端底部标签栏新增「高规格」标签。
- 进入后是专用「高规格在线音乐」页面：独立的数据状态，不会冲掉普通搜索页的结果。
  - 顶部两个范围：**仅 Hi-Res（高于 CD）** / **真无损（CD 无损 + Hi-Res）**。
  - 搜索和结果卡显示 `Hi-Res 24bit/96kHz`、`无损 16bit/44.1kHz` 等真实规格；卡内可点击直接播放。
  - 首次进入默认搜索「周杰伦」（示例关键词）并严格走 Hi-Res 校验；输入框可改成任意歌曲/歌手/专辑，也可点「林俊杰 / 邓紫棋 / 陈奕迅 / 五月天 / Taylor Swift」等快捷词。
  - 严格 Hi-Res 无结果时，页面会建议切到「真无损」；两个范围切换会按当前关键词重搜。
  - 无结果、超时、音源无响应状态都有独立说明与重试/切换按钮；搜索中显示进度。
- 实现位置：`player/web/src/components/HiResView.vue`（页面）、`composables/useHiRes.ts`（状态）、`SideBar.vue`、`DiscoverView.vue`、`MobileTabBar.vue`、`App.vue`。

### Windows 桌面端

- 左侧导航新增金色「高规格在线音乐」入口。
- 「推荐」首屏 Hero 增加文字入口「高规格在线音乐 · 真无损 / Hi-Res」。
- 新页面 `AppPage.HiRes`：展示 HIGH-RES ONLINE 横幅、关键词输入、范围下拉（仅 Hi-Res / 真无损含 Hi-Res）、搜索按钮、校验进度与结果列表；结果列表复用现有曲目行与播放队列逻辑。
- 默认关键词「周杰伦」；点播放会以高规格结果作为当前队列。

### Android 原生端

- 发现页搜索框下方新增金色卡片入口「高规格在线音乐 · 真无损 / Hi-Res · 读取真实音频头校验」。
- 点击入口会设置全局 `Api.qualityMode = "hires"`，并直达搜索页自动搜索示例「周杰伦」；搜索页原有的音质胶囊可以继续切换为「智能 / 音质优先 / 仅无损 / 仅 Hi-Res」。

## 与普通搜索的关系

- 入口只调用已有 `GET /api/search?q=...&quality=hires`（严格只返回已校验 Hi-Res）或 `quality=lossless`（已校验 CD 无损及 Hi-Res，按规格排序）。
- 不新增第三方数据源、不绕过平台授权，也不修改音频流；仍是原有代理原样转发，不重编码。
- 默认关键词只是演示用的热门示例，结果由在线源当时可用性与曲库决定，不保证每次都有 Hi-Res。
- Web 专用页每次首次进入自动跑一次示例；会话内切走再回来保留结果；刷新页面会重新搜索。

## 验证记录（2026-12-19 本地）

- Web `pnpm run build` 成功（125 modules；产物 `index-BiIf4QgF.js` / `index-b4Ff7um2.css`）。
- 实际 Chrome（Playwright，1440×1000）：
  - 发现页「高规格在线音乐」按钮存在；侧栏「高规格音乐」导航存在。
  - 点击 Hero 入口后标题为「高规格在线音乐」，范围按钮为「仅 Hi-Res / 真无损」。
  - 默认严格 Hi-Res 搜索「周杰伦」在该轮返回 **15 首全部 Hi-Res**（24bit/48kHz、24bit/44.1kHz、24bit/96kHz 等规格），`PAGEERRORS=[]`。
  - 点击第一张卡「太阳之子」后，播放器显示该曲，`button.play` 的 aria-label 变为「暂停」，对应卡片出现 `is-playing`，确认真实播放开始。
  - 页面截图已人工查看，无布局溢出/错位。
- Windows 桌面端：`dotnet test ... --no-restore` 通过 16/16；新入口的 XAML 与 ViewModel 编译成功（本轮未再启动 WPF 做 UI 实机点击）。
- Android：`gradle testDebugUnitTest assembleDebug` 成功（BUILD SUCCESSFUL）；本轮无可用模拟器/真机，未做 UI 实机点击。
- 公开仓库同步后 `.gitignore` 不再误忽略 Android `data` 源码目录；敏感扫描零命中。
