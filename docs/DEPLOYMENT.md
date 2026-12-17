# 部署教程

本文面向希望把蜂享音乐部署到**自己服务器**的开发者。示例域名、路径、邮箱、邀请码均为占位符，请替换成自己的值；这些配置也不应提交到 Git。

## 1. 准备

- 一台可公网访问的 Linux 服务器（建议 Ubuntu 22.04/24.04）
- 域名 `music.example.com` 的 A/AAAA 记录指向服务器
- 80/443 端口可访问（用于 Let's Encrypt 验证和 HTTPS）；8765 只监听本机回环地址
- Python 3.11+、Node.js 18+、pnpm（仅构建前端时使用）

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nginx certbot python3-certbot-nginx git rsync
git clone https://github.com/<your-github-username>/fengxiang-music.git /opt/fengxiang-music
cd /opt/fengxiang-music
```

可用 Gitee 作为镜像：

```bash
git clone https://gitee.com/<your-gitee-username>/fengxiang-music.git /opt/fengxiang-music
```

## 2. 安装 musicdl 与 Python 依赖

由于 `musicdl` 使用 PolyForm Noncommercial 1.0.0，本仓库不打包它。请先阅读其许可证，按上游说明获取源码并放到 `/opt/fengxiang-music/musicdl/`（`player/app.py` 会自动查找项目根目录下的 `musicdl/` 和 `libs/`），并安装上游自己的要求和许可证允许的依赖。

```bash
python3 -m venv /opt/fengxiang-music/.venv
source /opt/fengxiang-music/.venv/bin/activate
pip install -U pip
pip install -r /opt/fengxiang-music/requirements.txt
# 按上游音乐库的 requirements 补齐其依赖，例如：
# pip install -r /opt/fengxiang-music/musicdl/requirements.txt
```

> 本仓库不包含原项目的 `libs/`（打包的三方依赖）、Cookie、平台凭证和下载文件。需要使用的音乐源账号必须在部署后由管理员自行绑定/导入，不要把这些数据提交到仓库。

## 3. 构建 Web 前端

```bash
cd /opt/fengxiang-music/player/web
pnpm install --frozen-lockfile
pnpm run build
```

产物输出到 `player/dist/`，Flask 会自动托管，无需单独运行 Vite 服务。

## 4. 配置环境变量

应用不会自动加载 `.env` 文件；请用 systemd 的 `EnvironmentFile` 或容器/进程管理器的密钥功能注入。先创建仅 root 可读的环境文件：

```bash
sudo install -d -m 700 /etc/fengxiang-music
sudo nano /etc/fengxiang-music.env
sudo chmod 600 /etc/fengxiang-music.env
```

示例内容（全部替换为你自己的值，`SHIYIN_INVITE` 建议长随机串）：

```ini
SHIYIN_BASE_URL=https://music.example.com
SHIYIN_INVITE=replace-with-a-long-random-invite-code
SHIYIN_TOKEN_TTL=7776000
SHIYIN_MAX_SEARCHES=2
# 可选：PLAYER_SEARCH_CONCURRENCY=3
# 可选：PLAYER_MATCH_WORKERS=8
# 可选：SHIYIN_TLS_VERIFY=1  （仅本地自签调试才关闭；生产保持 1）
```

变量含义：

| 变量 | 说明 |
| --- | --- |
| `SHIYIN_BASE_URL` | 对外访问地址，用于服务端回调和平台登录跳转，不带末尾 `/` |
| `SHIYIN_INVITE` | 注册邀请码；设置后禁止公开注册，由该变量控制 |
| `SHIYIN_TOKEN_TTL` | 登录令牌有效期（秒） |
| `SHIYIN_MAX_SEARCHES` | 每用户并发搜索限制 |
| `PLAYER_SEARCH_CONCURRENCY` | 服务端同时进行的上游搜索数 |
| `PLAYER_MATCH_WORKERS` | 匹配工作线程数 |
| `SHIYIN_TLS_VERIFY` | 上游 TLS 校验；生产不要设为 `0` |

平台 OAuth/Cookie/手机绑定等凭据由应用在运行时存入本地数据文件，**不要**写进环境变量文件后提交；若服务端支持额外环境密钥，请按对应模块源码阅读并放在密钥管理器中。

## 5. 用 Gunicorn + systemd 运行

服务使用进程内队列与本地文件状态，请**使用单 worker + 多线程**（不要开多个 worker 进程，否则轮询、匹配和会话状态可能不一致）。

```bash
sudo tee /etc/systemd/system/fengxiang-music.service >/dev/null <<'EOF'
[Unit]
Description=Fengxiang Music API
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/fengxiang-music/player
EnvironmentFile=/etc/fengxiang-music.env
ExecStart=/opt/fengxiang-music/.venv/bin/gunicorn --workers 1 --threads 8 --timeout 120 --bind 127.0.0.1:8765 app:app
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=true
ReadWritePaths=/opt/fengxiang-music/player

[Install]
WantedBy=multi-user.target
EOF
sudo chown -R www-data:www-data /opt/fengxiang-music/player
sudo systemctl daemon-reload
sudo systemctl enable --now fengxiang-music
sudo systemctl status fengxiang-music --no-pager
```

> 如果音乐库需要访问家目录中的缓存，请按上游说明调整 `ProtectHome`/权限；上面的配置按最小权限、数据都在 `/opt/fengxiang-music/player` 下设计。

## 6. Nginx 反向代理与 HTTPS

先签发证书（把邮箱和域名换成你自己的）：

```bash
sudo certbot --nginx -d music.example.com --email admin@example.com --agree-tos --non-interactive
```

使用如下反向代理配置（路径按实际证书路径调整），放在 `/etc/nginx/sites-available/fengxiang-music` 并软链到 `sites-enabled/`：

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name music.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name music.example.com;

    ssl_certificate     /etc/letsencrypt/live/music.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/music.example.com/privkey.pem;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

    client_max_body_size 64m;

    location / {
        proxy_pass http://127.0.0.1:8765;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
        proxy_buffering off;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/fengxiang-music /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
curl -I https://music.example.com/
```

应用内已启用 `ProxyFix(x_for=1, x_proto=1, x_host=1)`；上线后确认 HTTPS 正常、Cookie 具有 Secure/HttpOnly 属性（协议由反向代理传入 `X-Forwarded-Proto`）。

## 7. 客户端连接你的服务器

- **Web 端 / PWA**：直接用浏览器打开 `https://music.example.com/`。PWA 离线能力依赖 HTTPS。
- **Windows 桌面端**：发布时 `publish.ps1` 会生成自包含包；默认地址为 `http://127.0.0.1:8765/`，启动时传 `--base-url=https://music.example.com/`，或设置环境变量 `FENGXIANG_BASE_URL`。也可修改 `pc-native/FengxiangMusic.Pc/Services/ApiClient.cs` 的 `DefaultBase` 后重新发布。
- **Android 端**：运行时在登录页修改服务器地址（必须是 HTTPS 公网地址；Debug 包允许内网 HTTP 调试）。Debug 构建示例：

```powershell
copy android-native\local.properties.example android-native\local.properties
# 编辑 sdk.dir；不要提交 local.properties
cd android-native
gradle testDebugUnitTest
gradle assembleDebug
```

Android 正式包签名必须使用你自己的 keystore；仓库中的 `local.properties.example` 只有空字段。设置 `SHIYIN_STORE_FILE`、`SHIYIN_STORE_PASSWORD`、`SHIYIN_KEY_ALIAS`、`SHIYIN_KEY_PASSWORD` 或在自己的 `local.properties` 中填写，均不要提交。

## 8. Windows 发布包

在 Windows x64 上安装 .NET 8 SDK（以及可用的 LibVLC 原生包，NuGet 会自动恢复 `VideoLAN.LibVLC.Windows`）：

```powershell
dotnet test pc-native\FengxiangMusic.sln -c Debug
.\pc-native\publish.ps1
```

输出在 `pc-native/dist/win-x64/` 和 `pc-native/dist/FengxiangMusic-PC-win-x64.zip`。发布包包含运行时和原生库，请只从自己的可信构建机分发。

## 9. 密钥、数据与备份

- 绝不把 `.sessions.json`、`.users.json`、`.favorites.json`、`.playlists.json`、`.matches.json`、`downloads/`、登录后的 Cookie、`local.properties`、Android keystore、`.env` 或任何日志提交/公开。
- 需要备份时加密备份，例如仅 root 可读的目录：`/opt/fengxiang-music/player/.users.json` 等。恢复后检查文件权限。
- 防火墙只开放 22/80/443（SSH 按需限制来源）；不要把 Gunicorn 的 8765 暴露公网。
- 平台接口和上游 `musicdl` 可能受使用条款、地区法律和版权约束；公开部署前确认你拥有必要的授权，尤其不要用于未授权内容传播或商业转售。
- 发生密钥泄漏时：先在平台吊销/轮换相关令牌，移除或改写 Git 历史并强制推送；如果仓库已公开，按 `SECURITY.md` 的私下渠道处理安全问题。

## 10. 更新

```bash
cd /opt/fengxiang-music
sudo -u www-data git pull --ff-only
sudo -u www-data .venv/bin/pip install -r requirements.txt
# 若前端有更新：
sudo -u www-data bash -lc 'cd player/web && pnpm install --frozen-lockfile && pnpm run build'
sudo systemctl restart fengxiang-music
```

更新前先备份用户/会话数据；不要把生产数据放到仓库工作树之外又忘记纳入备份。
