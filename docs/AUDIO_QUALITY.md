# 真无损校验与音质分层（2026-12-19）

## 解决的问题

此前服务端主要按扩展名把 `flac` / `wav` 标成 `lossless`，搜索收尾只检查文件头是不是 FLAC，不读取实际规格；点播匹配更是在拿到第一个“自称无损”的结果后就返回。因此会出现：

- MP3 改扩展名、MP3 转封装成 FLAC 等假无损也被标成 SQ；
- 同样是 FLAC，16bit/44.1kHz CD 与 24bit/96kHz Hi-Res 被当成同一档；
- “音质优先”没有机会比较各源的真实规格。

本次实现的原则：**不靠扩展名、不靠标题里的无损/Hi-Res字眼，只读取文件头能证明的事实**。

## 判定规则

- **FLAC**：解析第一块 `STREAMINFO`，读取采样率、位深、声道数、总样本数、MD5 是否存在。
- **WAV**：解析 `fmt` chunk；PCM（format=1）和 IEEE float（format=3）才算真无损，压缩 WAV 不当作无损。
- **MP3**：识别 ID3 / MPEG 帧头；若一个“FLAC”实际头是 MP3，会被降级为 `lossless=false`。
- 其它容器：ALAC/APE/WV/DSF 等目前不会被误认证为真无损（仍未纳入可靠校验）；可在后续用对应解析器补齐。
- **Hi-Res**：在本项目中指已通过校验的真无损且 `位深 > 16bit` 或 `采样率 > 44.1kHz`（例如 24bit/44.1kHz、24bit/48kHz、24bit/96kHz）。这是产品分层定义，不等同于某个行业认证。

音质分层字段：

| 字段 | 说明 |
| --- | --- |
| `lossless` | 候选是否无损；只有校验通过或被降级后的结果才应依赖它 |
| `lossless_verified` | 文件头已证明是真无损 |
| `hi_res` | 已校验且高于 CD 规格 |
| `quality_rank` | 0=有损/未知，1=自称无损但探测失败（未校验），2=已校验真无损，3=已校验 Hi-Res |
| `real_format` / `real_codec` | 实际文件头格式（FLAC / WAV / MP3 / UNKNOWN）及编码 |
| `sample_rate` / `bit_depth` / `channels` / `total_samples` | 头解析出的技术规格 |
| `quality_label` | `Hi-Res 24bit/96kHz`、`无损 16bit/44.1kHz`、`无损（未校验）`、`MP3` 等 |
| `audio_checked` / `audio_verified` | 是否做过头探测 / 是否识别出了真实格式 |

## 偏好模式

`quality` 参数（缺省 `smart`，大小写不敏感）：

| 值 | 页面名称 | 行为 |
| --- | --- | --- |
| `smart` | 智能 | 速度优先；搜索检查前 16 个无损候选，匹配校验候选中最多 8 个；确认假无损后不再给无损加分；探测网络失败保留“未校验”而不武断说无损 |
| `high` | 音质优先 | 等主力源返回，搜索时探测所有声称无损的候选；匹配最多实测 8 个候选；在歌名/歌手匹配达标的候选里优先最高真实规格 |
| `lossless` | 仅无损 | 只返回 `lossless_verified=true` 的结果；点播匹配失败会返回明确错误而不是降级播放有损 |
| `hires` | 仅 Hi-Res | 只返回已校验且 `hi_res=true` 的结果；没有就明确告知没有符合要求的音源 |

说明：

- 仅无损/仅 Hi-Res 是硬过滤，不会把未校验结果偷偷放进来。
- `high` 等齐主力源时最多等待 `PLAYER_MATCH_FAST_TIMEOUT`（默认 12 秒），之后对已返回候选并行做限时头探测（用户点播 6 秒；批量 10 秒）。
- `high`/`lossless`/`hires` 搜索不再在凑够 60 首自称无损时提前收工，需要等来源按原超时全部结束，因此会比 `smart` 慢；结果受上游音源可用性影响。
- 搜索结果和点播/歌单匹配缓存键已包含 `quality`（`::q=...`）；`smart` 沿用旧键以兼容历史缓存。切换偏好不会拿到另一种偏好的缓存结果。

## API 接入

- `GET /api/search?q=...&more=...&quality=high`（也支持 `lossless` / `hires` / `smart`）
- `POST /api/match/one` body 增加 `"quality":"hires"`；轮询 `GET /api/match/one?...&quality=hires` 必须使用同一个值（返回的 `key` 已包含偏好）。
- `POST /api/playlist/<provider>/<id>/match?limit=24&quality=high`（`force=1` 可重跑）；后续 `/api/playlist/match/<token>/more` 自动沿用该任务偏好。
- 搜索响应新增 `quality`、`verified_lossless_count`、`hires_count`；匹配进度新增 `hires`、`quality`。
- 旧客户端不传 `quality` 时默认 `smart`，无需改调用即可工作。

## 三端界面

- **Web**：搜索结果上方增加“音质”下拉（智能/音质优先/仅无损/仅 Hi-Res），“Hi-Res N”筛选；结果行显示 `Hi-Res 24bit/96kHz`、`无损 16bit/44.1kHz` 等规格；未校验仅显示 `SQ?`（不再冒充 SQ）。设置弹窗也可切换，选择写入 `localStorage`，搜索、点播补源和歌单匹配都会携带。仅无损/仅 Hi-Res 无结果时给出原因和切回智能的按钮。
- **Windows 桌面端**：设置页新增“音质偏好”下拉并保存到设置；搜索、单曲点播匹配和平台歌单匹配请求携带该偏好；曲目列表把歌手后附上规格（旧缓存显示“无损（未校验）”）。
- **Android 原生端**：搜索页新增音质偏好胶囊；偏好持久化在 `Api.qualityMode`，搜索与未匹配曲目点播请求携带；结果行显示 Hi-Res / SQ / SQ? 与规格。

## 验证记录（2026-12-19，本地）

- `python -m unittest discover -s player\tests -p 'test_audio_quality.py'`：13/13；覆盖 FLAC STREAMINFO、WAV PCM/float/ADPCM、MP3 假无损降级、24bit/96kHz Hi-Res、筛选规则、网络失败不冒充实测通过。
- `dotnet test pc-native\FengxiangMusic.sln -c Debug --no-restore`：16/16（新增 3 个桌面 Track 音质字段/显示测试）。
- `gradle testDebugUnitTest assembleDebug`：17/17，APK 构建成功（Android 端未在真机/模拟器做 UI 验收；本机模拟器无法出设备）。
- `pnpm run build`：Web 构建成功。
- 服务端实测（`uitest` 本地测试库，来源为第三方在线音源，结果数量随上游波动）：
  - `smart` 搜索「周杰伦」：一次返回 103 条、已校验无损 16 条、Hi-Res 3 条；另一次缓存前的运行返回 73 条、已校验无损 12 条、Hi-Res 2 条。
  - `high`：一次返回 103 条、已校验无损 79 条、Hi-Res 16 条；头中看到 24bit/96kHz、24bit/48kHz、24bit/44.1kHz、16bit/44.1kHz 等真实规格。
  - `lossless`：79 条全部 `lossless_verified=true`（rank 2/3），违规 0。
  - `hires`：返回的 2 条全部 `hi_res=true`（rank 3）；违规 0。
  - 单曲匹配：`high`「稻香」约 6 秒返回 16bit/44.1kHz FLAC；`lossless`「七里香」返回校验通过 FLAC；`hires` 在候选没有 Hi-Res 时返回明确错误 `仅 Hi-Res 模式下未找到通过校验的 Hi-Res 音源` 而不是降级。
- Web 真实浏览器（Playwright + Chrome）验证：音质下拉 4 个选项、切换为音质优先后生成 `Hi-Res 24bit/44.1kHz` 等规格并优先排列、页面无 JS 异常；设置弹窗选择写入本地存储。

## 已知限制

- 只读取前 8KB 文件头做快速验证；不下载整曲解码，不能发现“完整的假 Hi-Res 重编码文件”（例如把有损音源重新编码成合法高规格 FLAC，头完全合法但母带来源并不高清）。要识别需要完整解码/频谱/来源认证，成本和误判都更高，本次未做。
- 头探测依赖音频源支持 Range/快速响应；网络失败的候选会留在“未校验”，`smart` 允许继续播放，`lossless`/`hires` 不会放行。
- ALAC/APE/WV/DSF 等其它容器尚未做逐格式规格解析，会被当作未认证而不进入仅无损/仅 Hi-Res 结果。
- 搜索结果数量、是否有 Hi-Res 以及延迟取决于第三方音源的当时可用性和曲库；本功能只提升选择准确性与偏好执行，不生成或恢复原文件不存在的细节。
- 不改变当前代理播放链路（仍原样转发，不重编码），不引入均衡器/空间音效等会改变声音的 DSP。
