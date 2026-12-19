'''
Function:
    A tiny search / stream / download API on top of musicdl's lossless-capable sources.
    Only Flask + musicdl are needed; the front end lives in ./static and is served by this same app.
    Run:  python app.py --port 8765     then open http://127.0.0.1:8765
'''
import os
import sys
# musicdl 和依赖库跟着项目走，不写死绝对路径（线上和 Windows 都能跑）
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(_HERE, '..', 'libs'), os.path.join(_HERE, '..', 'musicdl')):
    _p = os.path.normpath(_p)
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import re
import random
import uuid
import json
import time
import queue
import base64
import hashlib
import argparse
import itertools
import threading
import warnings
import ipaddress
import socket
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from urllib.parse import quote, urlparse, urljoin

import requests
from flask import Flask, request, jsonify, Response, send_from_directory, g
from werkzeug.middleware.proxy_fix import ProxyFix

warnings.filterwarnings('ignore')

from musicdl.modules.sources import MusicClientBuilder
from musicdl.modules.utils.data import SongInfo
import sessions as sessionstore
import users
import cloudplaylists
import shared as sharedstore
from adminpage import ADMIN_HTML
import favorites as favstore
import auth
import soda
from soda import SodaError
import audio_quality as audioq

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / 'static'
DIST_DIR = BASE_DIR / 'dist'
DOWNLOAD_DIR = BASE_DIR / 'downloads'
# 生产默认校验 TLS；只有本地调试遇到坏证书时才用 SHIYIN_TLS_VERIFY=0
TLS_VERIFY = os.environ.get('SHIYIN_TLS_VERIFY', '1') != '0'
# 允许落盘的下载扩展名；绝不允许 html/js 这类会被同源渲染的扩展
DOWNLOAD_EXTS = {
    'flac', 'mp3', 'm4a', 'aac', 'wav', 'ogg', 'opus',
    'ape', 'wv', 'tta', 'dsf', 'dff', 'alac', 'bin',
}

LOSSLESS_EXTS = audioq.LOSSLESS_EXTS
# 搜索默认音源。实测（2026-12）：
#   酷我   1.6s 12/12 FLAC  ← 主力，单独跑就够用
#   波点   5.0s  0 FLAC（并发时拿不到无损，只作补充）
#   咪咕  19.3s  0 FLAC
#   B站   47.4s  0 FLAC
#   千千  34.0s  0 可播
#   网易云 150s  12 FLAC ← 太慢，默认不参与，可通过 ?sources= 手动指定
# 结论：默认只并发「快且有价值」的源；网易云这种慢源按需开启
KNOWN_DEAD = {'QQMusicClient'}
# 默认并发搜的源。结果边搜边出（前端轮询增量拿），所以慢源也值得带上：
# 快的先显示，慢的随后补进来，不会让用户干等。
# 下面这些是 2026-12 实测「能真出可播结果」的源，其余源要么 403/401 要么返回空。
DEFAULT_SOURCES = [
    # 酷我分两批取：先 12 条把首屏撑起来（约 1.5s），再 80 条补齐。
    # 只取一批 80 条要 5.7s 才出第一条，用户会觉得慢。
    # 两批都要排在前面：信号量只有几个名额，排后面会一直被别的源挤掉。
    'KuwoMusicClient:12',
    # 目录源：曲库全，只负责「搜得全」，点播时再匹配可播音源
    'NetEaseCatalog',
    'QQCatalog',
    'KuwoMusicClient:80',
    'BodianMusicClient',      # 补充，偶有 FLAC
    'MiguMusicClient',        # 曲库全，基本有损
    'BilibiliMusicClient',    # 冷门/搬运
]
# 「更多音源」：第三方站和聚合站，能多挖出一些冷门歌，但单个要 10-20s，
# 全开会把默认搜索拖到 30s+，所以做成用户主动开启的开关。
EXTRA_SOURCES = [
    'QianqianMusicClient',    # 老歌多，但实测 0 产出，挪到这里免得拖慢默认搜索
    'TwoT58MusicClient',      # 结果少但无损比例高
    'JBSouMusicClient',       # 聚合站，一次覆盖网易/QQ/酷狗/酷我
    'YinyuekuMusicClient',    # 补充曲库
    'MituMusicClient',        # 补充曲库
]
# 每个源单独配搜索分页大小。
# 早先为了「首条结果快」把单源压到 6-8 条，代价是 5 个源去重后只剩十几首，
# 搜「周杰伦」只出 14 条，明显不够用。现在改成每源多要一些：
# 实测 Kuwo 8 条 1.4s / 25 条约 3s，多花 1.5 秒换来结果翻几倍，划算。
SOURCE_SEARCH_SIZE = {
    # 酷我实测线性：30→30 条 3.2s，50→50 条 3.5s，80→80 条 5.7s，120→120 条 8.8s
    # 取 80：一首歌的搜索结果基本一屏到两屏，再多也是翻页噪音
    'KuwoMusicClient': 80,
    # B站分页是串行抓视频详情，size 14 要 40s，必须压小否则永远赶不上收尾
    'BilibiliMusicClient': 8,
    'BodianMusicClient': 18,
    'MiguMusicClient': 22,
    'QianqianMusicClient': 14,
    'TwoT58MusicClient': 10,
    'JBSouMusicClient': 8,
    'YinyuekuMusicClient': 14,
    'MituMusicClient': 14,
    'SodaMusicClient': 30,
}
DEFAULT_SEARCH_SIZE = 14
# 极慢或产出为零的源，默认不开；?sources= 手动指定
SLOW_SOURCES = ['NeteaseMusicClient', 'KugouMusicClient', 'SoundCloudMusicClient']
# Kuwo's CDN rejects requests with no User-Agent at all (403), so every relay needs one
BROWSER_UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'}
SOURCE_LABEL = {
    # 目录源：只提供歌单信息，点播时再匹配可播音源
    'NetEaseCatalog': '网易云',
    'QQCatalog': 'QQ音乐',
    'NeteaseMusicClient': '网易云',
    'QQMusicClient': 'QQ音乐',
    'KuwoMusicClient': '酷我',
    'BodianMusicClient': '波点',
    'MiguMusicClient': '咪咕',
    'BilibiliMusicClient': 'B站',
    'QianqianMusicClient': '千千',
    'KugouMusicClient': '酷狗',
    'JBSouMusicClient': '聚合',
    'SodaMusicClient': '汽水',
    'TwoT58MusicClient': '58听',
    'YinyuekuMusicClient': '音乐库',
    'MituMusicClient': '米兔',
    'StreetVoiceMusicClient': '街声',
    'AudiusMusicClient': 'Audius',
    'JamendoMusicClient': 'Jamendo',
    'SoundCloudMusicClient': 'SoundCloud',
}
# 各音源的大致单次搜索耗时（秒），用于给用户排序展示；实测值，接入新源时更新
SOURCE_LATENCY = {
    'BilibiliMusicClient': 3.2,
    'QianqianMusicClient': 7.3,
    'KuwoMusicClient': 7.8,
    'MiguMusicClient': 9.9,
    'TwoT58MusicClient': 11.8,
    'BodianMusicClient': 12.3,
    'YinyuekuMusicClient': 12.6,
    'MituMusicClient': 16.8,
    'JBSouMusicClient': 20.4,
    'NeteaseMusicClient': 60.0,
    'KugouMusicClient': 100.0,
    'SoundCloudMusicClient': 56.0,
}
# which musicdl client accepts the cookie of which logged-in account
_SESSION_KEY = {'NeteaseMusicClient': 'netease', 'QQMusicClient': 'qq', 'SodaMusicClient': 'soda'}

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path='/static')
# 管理概览要显示进程运行时长
_STARTED_AT = time.time()
# 汽水推荐池：上游一次只给 12 张，攒成池子按批轮换，
# 避免每次打开发现页都看到同一组卡片。
_SODA_POOL = {'at': 0.0, 'cards': [], 'cursor': 0, 'last': set(), 'shown': set()}
_SODA_POOL_TTL_S = 300
_SODA_POOL_MAX = 96
_SODA_BATCH = 12
_soda_pool_lock = threading.Lock()

# 线上跑在 Caddy/Nginx 后面：不套 ProxyFix 的话 Flask 以为自己是 http，
# request.is_secure 永远是 False —— 登录 Cookie 就带不上 Secure 标记。
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)


# ---------------------------------------------------------------------------
# 出站 URL 校验（防 SSRF）
#
# /api/stream、/api/cover、/api/download 都接受客户端传来的 URL 并由服务器去请求。
# 不校验的话，任何登录用户都能拿这台机器当跳板：
#   http://169.254.169.254/...          云厂商元数据（能读到实例凭证）
#   http://127.0.0.1:6379/              内网服务
# 规则：只允许 http/https，且域名解析出来的每个 IP 都必须是公网地址。
# ---------------------------------------------------------------------------
_url_host_cache = {}
_url_cache_lock = threading.Lock()
URL_HOST_TTL_S = 600


def _host_is_public(host: str) -> bool:
    '''域名解析出的所有地址都得是公网 IP；有任何一个是内网就直接拒。'''
    now = time.time()
    with _url_cache_lock:
        hit = _url_host_cache.get(host)
        if hit and now - hit[1] < URL_HOST_TTL_S:
            return hit[0]
    try:
        infos = socket.getaddrinfo(host, None)
    except Exception:
        return False
    ok = True
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            ok = False
            break
        # is_global 同时排掉私有网段、回环、链路本地（含 169.254 元数据地址）、保留地址
        if not ip.is_global:
            ok = False
            break
    with _url_cache_lock:
        if len(_url_host_cache) > 500:
            _url_host_cache.clear()
        _url_host_cache[host] = (ok, now)
    return ok


def safe_remote_url(url: str) -> str:
    '''校验客户端给的出站 URL；不合法抛 ValueError。'''
    if not url or len(url) > 2000:
        raise ValueError('地址为空或过长')
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https'):
        raise ValueError('只允许 http/https')
    host = parsed.hostname
    if not host:
        raise ValueError('地址缺少域名')
    if not _host_is_public(host):
        raise ValueError('不允许访问内网或保留地址')
    return url


def _safe_fetch(url: str, headers: dict | None = None, timeout: int = 20,
                stream: bool = False, max_redirects: int = 5):
    '''出站请求：每一跳都重新校验，禁止直接跟随 302。'''
    current = safe_remote_url(url)
    for _ in range(max_redirects + 1):
        resp = requests.get(
            current,
            headers=headers or {},
            timeout=timeout,
            stream=stream,
            allow_redirects=False,
            verify=TLS_VERIFY,
        )
        if resp.is_redirect and resp.headers.get('location'):
            nxt = resp.headers.get('location') or ''
            resp.close()
            current = safe_remote_url(urljoin(current, nxt))
            continue
        return resp
    raise ValueError('重定向次数过多')


@app.errorhandler(ValueError)
def _on_value_error(err):
    '''safe_remote_url 抛的 ValueError 统一转成 400，别把堆栈漏出去'''
    return jsonify({'error': str(err)}), 400


@app.after_request
def _security_headers(resp):
    resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
    resp.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    resp.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    resp.headers.setdefault('Permissions-Policy', 'geolocation=(), microphone=(), camera=()')
    resp.headers.setdefault(
        'Content-Security-Policy',
        "default-src 'self'; base-uri 'self'; object-src 'none'; "
        "frame-ancestors 'self'; img-src 'self' data: blob:; "
        "media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; font-src 'self' data:",
    )
    # 只在真 HTTPS 下发 HSTS，避免本地 http 调试时被浏览器记住
    if request.is_secure:
        resp.headers.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
    return resp


# 请求体上限：接口只收小 JSON，别让人用大 body 打内存
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024

_clients = {}
_clients_lock = threading.Lock()
_search_pool = ThreadPoolExecutor(max_workers=12)
_download_jobs = {}
_searches = {}
_matches = {}
# 匹配结果池：键是「歌名::歌手」的归一化串，全局共享。
# 同一首歌在任意歌单/搜索里只需匹配一次。
_match_ready = {}
_match_queued = set()
_match_seq = itertools.count()
_match_queue = queue.PriorityQueue()
_match_lock = threading.Lock()
_match_workers = 0
_match_dirty_at = 0.0
# 用户点击触发的单曲匹配：不进队列，走专属线程，最多同时 2 个（再多会抢主力源的带宽）
_match_fast_running = set()
_match_fast_slots = threading.Semaphore(2)
# 有用户在等的时候，后台批量先别发起新请求：酷我/波点的带宽全给这一首，
# 否则 3 个批量 worker 一起抢，用户那首反而要 10s+
_fast_active = 0
# 歌单 → 免费源匹配用到的源。按「能出无损 + 够快」排序：
#   酷我/波点：主力，直接给 FLAC（官方优先后 1-2s 一首）
#   千千：偶尔能出 FLAC，7s；咪咕/B站：基本只有 m4a，作补充
# 网易云镜像解析单首 50s+，会把整批拖垮，不参与匹配（搜索接口仍然可以用它）
MATCH_SOURCES = ['BodianMusicClient', 'KuwoMusicClient', 'QianqianMusicClient']
# 前两个源是主力的无损来源，命中就收工；后两个只在前面都没拿到时才值得等
MATCH_PRIMARY_SOURCES = ['BodianMusicClient', 'KuwoMusicClient']
MATCH_WORKERS = int(os.environ.get('PLAYER_MATCH_WORKERS', '8'))
# 后台批量匹配的优先级（数字越小越先跑）；用户点开某首时插到 0，抢在批量前面
MATCH_PRIO_USER = 0
MATCH_PRIO_BULK = 10
# 用户点开某首后愿意等多久。主力源实测 2-8s，这里留到 12s 兜底；
# 正常情况下 wait() 会在两个主力源都返回时立刻结束，不会真等满。
MATCH_FAST_TIMEOUT_S = float(os.environ.get('PLAYER_MATCH_FAST_TIMEOUT', '12'))
# fast 路径里一旦已经有能播的结果，最多再等这么久看能不能等来无损；
# 别为了音质把一个有损结果拖到另一个慢源返回（用户已经点下去了）。
MATCH_FAST_GRACE_S = float(os.environ.get('PLAYER_MATCH_FAST_GRACE', '1.5'))
# 每个源只取前 4 个候选就够匹配；更多候选只是把慢的搜索接口拖长
MATCH_SEARCH_SIZE = 4

# 一次匹配多少首。冷启动 167 首要 10 分钟以上，但用户真正在看的只有屏幕上那几十行，
# 所以先匹配一个窗口，滚到底再追加（POST /api/playlist/match/<token>/more）。
MATCH_WINDOW = int(os.environ.get('PLAYER_MATCH_WINDOW', '24'))

# 匹配结果落盘：歌单下次打开秒出。
# 缓存里的直链会过期，但过期不该让整首歌被判定「没匹配过」——
# 播放时撞到死链会自动重新匹配那一条（见前端 handlePlayFailure + ?fresh=1）。
# 所以这里把 TTL 放长：重新匹配 167 首要 10 分钟，宁可让链接偶尔失效再补。
MATCH_CACHE = BASE_DIR / '.matches.json'
MATCH_TTL_S = int(os.environ.get('PLAYER_MATCH_TTL', str(7 * 24 * 3600)))   # 7 天
_cache_lock = threading.Lock()
# 搜索总超时。结果边搜边出，调小分页后快的源 1-2s 就有东西，
# 剩下慢源（千千/咪咕）给到 12s 还不回就这次不要了——再多等也换不来多少条。
SEARCH_TIMEOUT_S = float(os.environ.get('PLAYER_SEARCH_TIMEOUT', '22'))
# 第一源独占多久再把其余源放出去（见 create_search）
SEARCH_STAGE_DELAY_S = float(os.environ.get('PLAYER_SEARCH_STAGE_DELAY', '2.0'))
# 搜索结果缓存：同一个词短时间内再搜直接秒回，也少给音源添堵
SEARCH_CACHE_TTL_S = int(os.environ.get('PLAYER_SEARCH_CACHE_TTL', '300'))
_search_cache = {}
# 「更多音源」是用户主动开的，多等一会儿可以接受（第三方站单个就要 10-20s）
SEARCH_TIMEOUT_MORE_S = float(os.environ.get('PLAYER_SEARCH_TIMEOUT_MORE', '50'))
# 提前收工的门槛。调高是因为用户抱怨「结果太少」——
# 与其拿到 10 首无损就停，不如等慢源把曲目补齐（有损也能听）。
SEARCH_EARLY_EXIT_LOSSLESS = int(os.environ.get('PLAYER_SEARCH_EARLY_EXIT', '60'))


def _split_source(spec: str) -> tuple:
    '''把 'KuwoMusicClient:12' 拆成 ('KuwoMusicClient', 12)。

    同一个源允许分两批取：先小批快速出结果稳住首屏，再大批把剩下的补齐。
    不带冒号时 size 返回 None，表示用 SOURCE_SEARCH_SIZE 里的默认值。
    '''
    if ':' in spec:
        base, _, tail = spec.partition(':')
        try:
            return base, int(tail)
        except ValueError:
            return base, None
    return spec, None



def _source_label_of(spec: str) -> str:
    """把内部音源标识换成给用户看的名字。

    搜索状态里的 pending 原来是 'KuwoMusicClient:80' 这种内部类名，
    直接拼进进度文案会漏给用户看，而且特别长。
    """
    base = _split_source(spec)[0]
    return SOURCE_LABEL.get(base, base.replace('MusicClient', ''))

def get_client(source: str, for_match: bool = False, uid: str = ''):
    '''one musicdl client per source, built once

    for_match=True 用更小的结果集：匹配只需要前几个候选就够打分，
    实测酷我 size=16 要 2.9s、size=4 只要 2.5s，单曲点击场景差别明显。

    uid 决定用谁的登录 cookie：搜索按发起人取，匹配是全局共享的（哪个账号的
    cookie 都能搜到同样的歌，没必要按用户拆开）。
    '''
    base, size_override = _split_source(source)
    with _clients_lock:
        saved = sessionstore.get_session(uid, _SESSION_KEY.get(base, '')) or {}
        session_cookies = saved.get('cookies') or {}
        # 缓存键要带上值的指纹，不能只用字段名：
        # 汽水的签名几天就过期，用户重新导入后值和字段名一样，
        # 只按名字做键会一直复用旧凭证，导入看起来「没生效」。
        fingerprint = hashlib.md5(
            repr(sorted(session_cookies.items())).encode('utf-8')
        ).hexdigest()[:12]
        cache_key = (base, fingerprint, for_match, size_override)
        # 搜索只重试一次：音源被限流时重试两次会白烧 6 秒，把整个搜索拖到超时。
        # 匹配场景可以多试一次（它本来就在后台跑）。
        retries = 2 if for_match else 1
        if cache_key not in _clients:
            if for_match:
                size = MATCH_SEARCH_SIZE
            elif size_override:
                size = size_override
            else:
                # 每个源按自己的特点配分页大小：酷我大一点更快出结果，
                # 第三方站必须小，否则分页串行抓会卡死。
                size = SOURCE_SEARCH_SIZE.get(base, DEFAULT_SEARCH_SIZE)
            # cfg['type'] 必须是真实客户端名，:size 后缀只给缓存用
            cfg = dict(type=base, search_size_per_source=size, search_size_per_page=size, disable_print=True,
                       work_dir=str(BASE_DIR / 'outputs'), logger_handle=None, max_retries=retries)
            # a logged-in cookie jar switches the client from mirror parsing to the official API
            if session_cookies:
                if base == 'SodaMusicClient':
                    # 汽水要的是 {cookies: {...}, iid, device_id, x_helios, x_medusa} 这种形状：
                    # 导入时是一坨扁平字段（含整条 Cookie 字符串），这里拆成客户端认识的结构，
                    # 否则 Cookie 头发不出去，接口只会回空。
                    cookie_dict = {}
                    raw_cookie = session_cookies.get('cookie') or session_cookies.get('cookies') or ''
                    if isinstance(raw_cookie, str) and raw_cookie:
                        for part in raw_cookie.split(';'):
                            if '=' in part:
                                ck, cv = part.split('=', 1)
                                cookie_dict[ck.strip()] = cv.strip()
                    elif isinstance(raw_cookie, dict):
                        cookie_dict = dict(raw_cookie)
                    for ck, cv in session_cookies.items():
                        if ck not in ('iid', 'device_id', 'x_helios', 'x_medusa', 'cookie',
                                      'cookies', 'url', 'method', 'host', 'path', 'headers',
                                      'query', 'is_search') and isinstance(cv, str) and '=' not in ck:
                            cookie_dict.setdefault(ck, cv)
                    auth = {
                        'iid': session_cookies.get('iid', ''),
                        'device_id': session_cookies.get('device_id', ''),
                        'x_helios': session_cookies.get('x_helios', ''),
                        'x_medusa': session_cookies.get('x_medusa', ''),
                        'cookies': cookie_dict,
                    }
                    cfg['default_search_cookies'] = auth
                    cfg['default_parse_cookies'] = auth
                    cfg['default_download_cookies'] = auth
                else:
                    cfg['default_search_cookies'] = session_cookies
                    cfg['default_parse_cookies'] = session_cookies
                    cfg['default_download_cookies'] = session_cookies
            _clients[cache_key] = MusicClientBuilder().build(module_cfg=cfg)
        return _clients[cache_key]


def parse_lrc(lrc: str) -> list:
    '''turn an LRC text into [{t: seconds, text: str}]'''
    out = []
    for line in (lrc or '').splitlines():
        stamps = re.findall(r'\[(\d{1,2}):(\d{1,2})(?:[.:](\d{1,3}))?\]', line)
        text = re.sub(r'\[.*?\]', '', line).strip()
        for m, s, frac in stamps:
            ms = int((frac or '0').ljust(3, '0')[:3])
            out.append({'t': int(m) * 60 + int(s) + ms / 1000.0, 'text': text})
    out.sort(key=lambda x: x['t'])
    return [x for x in out if x['text']]


def parse_duration(text: str) -> int:
    try:
        parts = [int(p) for p in (text or '0:00').split(':')]
        return parts[-3] * 3600 + parts[-2] * 60 + parts[-1] if len(parts) >= 2 else parts[0]
    except Exception:
        return 0


def sniff_audio(url: str, headers: dict | None = None, timeout: float = 15) -> dict:
    '''fetch the first bytes of the stream URL to confirm what it really serves.

    除了格式名，还会解析真实规格（采样率/位深/声道/码率）供音质分层。
    '''
    try:
        r = _safe_fetch(url, headers={**BROWSER_UA, **(headers or {})},
                        stream=True, timeout=timeout)
        head = r.raw.read(8192)
        status = r.status_code
        r.close()
        analysis = audioq.analyze_audio_header(head)
        return {'status': status, 'ok': status in (200, 206), **analysis}
    except Exception as err:
        return {'status': None, 'format': 'UNKNOWN', 'ok': False, 'verified': False,
                'lossless': False, 'error': str(err)}


def clean_text(value) -> str:
    '''音源常把空值写成字符串 "NULL"/"None"，统一清成空串'''
    text = str(value or '').strip()
    return '' if text.upper() in {'NULL', 'NONE', 'NAN', 'UNDEFINED'} else text


def to_track(info: SongInfo, verify: bool = True) -> dict:
    '''serialize a musicdl SongInfo into the player's track shape'''
    ext = (info.ext or '').lower().removeprefix('.')
    title = re.sub(r'^《(.*)》$', r'\1', (info.song_name or '').strip()) or '未知曲目'
    track = {
        'id': uuid.uuid4().hex[:12],
        'title': title,
        'artists': clean_text(info.singers),
        'album': clean_text(info.album),
        'source': info.source,
        'source_label': SOURCE_LABEL.get(info.source, info.source or ''),
        'ext': ext,
        'lossless': ext in LOSSLESS_EXTS,
        'size': info.file_size or '',
        'duration': parse_duration(info.duration),
        'duration_text': info.duration or '',
        'cover': info.cover_url or '',
        'lrc': parse_lrc(info.lyric),
        'bitrate': info.bitrate,
        'samplerate': info.samplerate,
        'url': info.download_url if isinstance(info.download_url, str) else None,
        'headers': info.default_download_headers or {},
        'protocol': info.protocol or 'HTTP',
    }
    if not track['lossless']:
        track['lrc'] = track['lrc'][:0]
    audioq.refresh_quality_fields(track)
    return track


# 同时最多跑这么多个音源。每个源内部还有 5-6 个并发请求，
# 9 个源一起上会把网络挤爆——结果就是一个都跑不完，只有最快的酷我能出结果。
_SEARCH_CONCURRENCY = int(os.environ.get('PLAYER_SEARCH_CONCURRENCY', '3'))
_search_sem = threading.Semaphore(_SEARCH_CONCURRENCY)


# ---------------------------------------------------------------- 目录源搜索
#
# 酷我这类音源是「能放但曲库不全」，搜小众歌手经常只有个位数。
# 网易云 / QQ 音乐曲库全得多，而且搜索接口匿名就能调，那就让它们只管
# 「搜得全」：返回的歌名/歌手/专辑拿来做目录，点播时再按这些信息去
# 免费音源里匹配一条能放的（和歌单点播走同一套 matchOne）。
#
# 汽水音乐的搜索接口要客户端签名，匿名调用 404，所以这里不接。

_CATALOG_UA = {
    'User-Agent': BROWSER_UA['User-Agent'],
}
_NETEASE_LIMIT = int(os.environ.get('PLAYER_NETEASE_LIMIT', '40'))
_QQ_LIMIT = int(os.environ.get('PLAYER_QQ_LIMIT', '40'))


def _catalog_track(title, artists, album, duration, cover, source, label, mid='', origin_mid=''):
    '''目录结果统一成「待匹配曲目」：没有 url，点播时再去配对可播音源'''
    title = (title or '').strip()
    artists = (artists or '').strip()
    if not title:
        return None
    tid = 'cat-' + hashlib.md5(f'{source}|{title}|{artists}|{album}'.encode()).hexdigest()[:14]
    return {
        'id': tid,
        'title': title,
        'artists': artists,
        'album': album or '',
        'duration': int(duration or 0),
        'cover': cover or '',
        'source': source,
        'source_label': label,
        'ext': '',
        'lossless': False,
        'url': None,
        'headers': {},
        'lrc': [],
        'unresolved': True,
        'origin_title': title,
        'origin_artists': artists,
        'mid': mid,
        'origin_album_mid': origin_mid,
        'added_at': int(time.time()),
    }


def _search_soda_catalog(keyword: str, uid: str = '') -> list:
    '''汽水搜索。

    和网易云/QQ 不同，汽水的接口要字节系设备签名（X-Helios / X-Medusa + iid / device_id），
    匿名调用只会拿到 200 + 空响应体，所以必须先用 /api/credentials/soda 导入自己抓的凭证。
    没有凭证就直接返回空，不拖慢搜索。
    '''
    if not sessionstore.get_session(uid, 'soda'):
        return []
    try:
        infos = get_client('SodaMusicClient', uid=uid).search(keyword=keyword)
    except Exception as err:
        app.logger.warning('soda catalog failed: %s', err)
        return []
    out = []
    for info in infos:
        track = _catalog_track(
            info.song_name, info.singers, info.album,
            info.duration_s or 0, info.cover_url or '',
            'soda', '汽水',
        )
        if track:
            out.append(track)
    return out


def _search_netease_catalog(keyword: str, uid: str = '') -> list:
    '''网易云搜索（匿名可用，0.4s 左右）'''
    try:
        resp = requests.get(
            'https://music.163.com/api/search/get',
            params={'s': keyword, 'type': 1, 'limit': _NETEASE_LIMIT, 'offset': 0},
            headers={**_CATALOG_UA, 'Referer': 'https://music.163.com/'},
            timeout=8,
        )
        resp.raise_for_status()
        songs = (((resp.json() or {}).get('result') or {}).get('songs')) or []
    except Exception as err:
        app.logger.warning('netease catalog failed: %s', err)
        return []
    out = []
    for s in songs:
        album = s.get('album') or {}
        artists = '/'.join(a.get('name') or '' for a in (s.get('artists') or []) if a.get('name'))
        track = _catalog_track(
            s.get('name'), artists, album.get('name'),
            (s.get('duration') or 0) // 1000, album.get('picUrl') or '',
            'netease', '网易云',
        )
        if track:
            out.append(track)
    return out


def _search_qq_catalog(keyword: str, uid: str = '') -> list:
    '''QQ 音乐搜索（匿名可用，1.1s 左右）'''
    try:
        resp = requests.get(
            'https://c.y.qq.com/soso/fcgi-bin/client_search_cp',
            params={'w': keyword, 'format': 'json', 'n': _QQ_LIMIT, 'p': 1, 'cr': 1,
                    'g_tk': 5381, 't': 0, 'flag_qc': 0, 'aggr': 1, 'lossless': 0, 'new_json': 1},
            headers={**_CATALOG_UA, 'Referer': 'https://y.qq.com/'},
            timeout=8,
        )
        resp.raise_for_status()
        text = resp.text.strip()
        # 有时候会包一层 callback(...)
        if text.startswith('callback(') and text.endswith(')'):
            text = text[9:-1]
        songs = ((((json.loads(text) or {}).get('data') or {}).get('song') or {}).get('list')) or []
    except Exception as err:
        app.logger.warning('qq catalog failed: %s', err)
        return []
    out = []
    for s in songs:
        album = s.get('album') or {}
        artists = '/'.join(x.get('name') or '' for x in (s.get('singer') or []) if x.get('name'))
        album_mid = album.get('mid') or ''
        cover = f'https://y.gtimg.cn/music/photo_new/T002R300x300M000{album_mid}.jpg' if album_mid else ''
        track = _catalog_track(
            s.get('name') or s.get('title'), artists, album.get('name'),
            s.get('interval') or 0, cover, 'qq', 'QQ音乐',
            mid=s.get('mid') or '', origin_mid=album_mid,
        )
        if track:
            out.append(track)
    return out


CATALOG_SOURCES = {
    'NetEaseCatalog': _search_netease_catalog,
    'QQCatalog': _search_qq_catalog,
    'SodaCatalog': _search_soda_catalog,
}


def search_one(source: str, keyword: str, uid: str = '') -> tuple:
    started = time.time()
    catalog = CATALOG_SOURCES.get(source)
    if catalog is not None:
        # 目录源直接产出成品曲目字典（没有 url），不用再过 to_track
        try:
            items = catalog(keyword, uid)
        except Exception as err:
            app.logger.warning('catalog failed on %s: %s', source, err)
            items = []
        return source, items, int((time.time() - started) * 1000)
    with _search_sem:
        try:
            infos = get_client(source, uid=uid).search(keyword=keyword)
        except Exception as err:
            app.logger.warning('search failed on %s: %s', source, err)
            return source, [], int((time.time() - started) * 1000)
    valid = [info for info in infos if isinstance(info, SongInfo) and info.with_valid_download_url]
    return source, valid, int((time.time() - started) * 1000)


# ---------------------------------------------------------------- 歌词补全

_NETEASE_UA = {'User-Agent': BROWSER_UA['User-Agent'], 'Referer': 'https://music.163.com/'}


def fetch_lyric(title: str, artists: str) -> str:
    '''按歌名+歌手去网易云查一次歌词。
    先搜索拿到 song id，再取 lrc。整个过程是匿名的，只读歌词不会受限。'''
    keyword = f'{title} {artists}'.strip()
    resp = requests.get('https://music.163.com/api/search/get',
                        params={'s': keyword, 'type': 1, 'limit': 5},
                        headers=_NETEASE_UA, timeout=10)
    resp.raise_for_status()
    songs = ((resp.json() or {}).get('result') or {}).get('songs') or []
    if not songs:
        return ''
    # 歌名要对得上，避免把翻唱的词塞给原曲
    want = _norm(title)
    song = next((s for s in songs if _norm(s.get('name')) == want), songs[0])
    lyric_resp = requests.get('https://music.163.com/api/song/lyric',
                              params={'os': 'pc', 'id': song['id'], 'lv': 1, 'kv': 1, 'tv': -1},
                              headers=_NETEASE_UA, timeout=10)
    lyric_resp.raise_for_status()
    body = lyric_resp.json() or {}
    return ((body.get('lrc') or {}).get('lyric') or '') or ((body.get('tlyric') or {}).get('lyric') or '')


# ---------------------------------------------------------------- 别的平台的歌单

_PLAYLIST_PATTERNS = [
    ('netease', re.compile(r'music\.163\.com.*[?&#]id=(\d+)')),
    ('netease', re.compile(r'music\.163\.com/playlist/(\d+)')),
    ('qq', re.compile(r'y\.qq\.com.*[?&#]id=(\d+)')),
    ('qq', re.compile(r'y\.qq\.com/n/ryqq/playlist/(\d+)')),
    ('kuwo', re.compile(r'kuwo\.cn/playlist/(\d+)')),
    ('kuwo', re.compile(r'kuwo\.cn/.*[?&#]id=(\d+)')),
]


def detect_playlist(url: str) -> tuple:
    '''把一个歌单链接认成 (provider, playlist_id)'''
    for provider, pattern in _PLAYLIST_PATTERNS:
        if (hit := pattern.search(url)):
            return provider, hit.group(1)
    return None, None


def public_playlist_tracks(provider: str, playlist_id: str) -> list:
    '''读取无需登录的公开歌单（网易云）。酷我/QQ 需要账号，走 sessionstore。'''
    if provider != 'netease':
        raise RuntimeError(f'{provider} 的歌单需要登录后才能读取')
    session = requests.Session()
    session.headers.update(_NETEASE_UA)
    detail = session.get('https://music.163.com/api/v6/playlist/detail',
                         params={'id': playlist_id, 'n': 1000, 's': 0}, timeout=15)
    detail.raise_for_status()
    playlist = (detail.json() or {}).get('playlist') or {}
    tracks = playlist.get('tracks') or []
    # 详情接口只给前 10 首，完整 id 在 trackIds 里，按它补齐
    track_ids = [t.get('id') for t in (playlist.get('trackIds') or []) if isinstance(t, dict) and t.get('id')]
    if len(track_ids) > len(tracks):
        full = auth.netease_song_detail(session, track_ids)
        if full:
            tracks = full
    # 顺手带上封面：导入流程用不到，但发现页推荐歌单要用
    out = []
    for t in tracks:
        base = auth.netease_song_to_track(t)
        album = t.get('album') or t.get('al') or {}
        if isinstance(album, dict):
            base['cover'] = album.get('picUrl') or ''
        out.append(base)
    return out


@app.get('/')
def index():
    '''优先提供 Vue 构建产物（web/ → dist/），没有构建时退回旧版 vanilla 前端'''
    if (DIST_DIR / 'index.html').exists():
        return send_from_directory(DIST_DIR, 'index.html')
    return send_from_directory(STATIC_DIR, 'index.html')


@app.get('/dist/<path:filename>')
def dist_files(filename):
    return send_from_directory(DIST_DIR, filename)


# 品牌图标、PWA 清单、Service Worker 都放在 dist 根目录，
# 页面从 / 加载，所以要按根路径放行（/dist/xxx 之外再来一套）。
@app.get('/<path:filename>')
def dist_root_file(filename):
    '''把 dist 根目录里的静态文件直接暴露在根路径。

    Flask 的静态规则（/api/...）优先于这个通配规则，不会互相抢。
    限制后缀，避免这个路由变成任意文件读取。'''
    suffix = Path(filename).suffix.lower()
    if suffix not in {'.svg', '.png', '.webmanifest', '.js', '.ico', '.webp', '.json', '.txt', '.apk'}:
        return jsonify({'error': 'not found'}), 404
    target = (DIST_DIR / filename).resolve()
    if DIST_DIR.resolve() not in target.parents or not target.is_file():
        return jsonify({'error': 'not found'}), 404
    return send_from_directory(DIST_DIR, filename)


@app.get('/api/health')
def health():
    return jsonify({'ok': True, 'sources': DEFAULT_SOURCES, 'lossless_only': True,
                    'needs_setup': users.user_count() == 0})


# ---------------------------------------------------------------------------
# 账号：注册 / 登录 / 登出
#
# 鉴权走 Cookie 而不是 Authorization 头：音频用 <audio src> 拉取，
# 浏览器不会给它加自定义头，只有 Cookie 会自动带上（播放、封面、下载都依赖这一点）。
# ---------------------------------------------------------------------------
COOKIE_NAME = 'shiyin_token'
PUBLIC_PATHS = {
    '/api/health', '/api/auth/status', '/api/auth/login', '/api/auth/register',
    # 封面是公开的专辑图，且已强制 image/* + 内网校验；安卓 Coil 不跟随 OkHttp CookieJar
    '/api/cover',
    # 微信授权回调来自中转页（另一个站点），浏览器不会带我们的 Cookie；
    # 入口放行，但必须带一次性 ticket（或已登录 Cookie）才能认人。
    '/api/login/wechat/callback', '/api/wechat/complete',
}


_wx_tickets: dict[str, tuple[str, float]] = {}
_wx_ticket_lock = threading.Lock()
WX_TICKET_TTL = 300


def _issue_wx_ticket(uid: str) -> str:
    '''登录发起时签发，绑定 uid，5 分钟、一次性。'''
    ticket = uuid.uuid4().hex
    now = time.time()
    with _wx_ticket_lock:
        for key, (_, exp) in list(_wx_tickets.items()):
            if exp <= now:
                _wx_tickets.pop(key, None)
        _wx_tickets[ticket] = (uid, now + WX_TICKET_TTL)
    return ticket


def _consume_wx_ticket(ticket: str) -> str:
    if not ticket:
        return ''
    with _wx_ticket_lock:
        uid, exp = _wx_tickets.pop(ticket, ('', 0.0))
    return uid if uid and exp > time.time() else ''


def _callback_uid(ticket: str = '') -> str:
    '''回调里确认是谁：一次性 ticket 优先，其次是同浏览器的登录 Cookie。'''
    return _consume_wx_ticket(ticket) or current_uid()


def current_user() -> dict | None:
    return getattr(g, 'user', None)


def current_uid() -> str:
    user = current_user()
    return (user or {}).get('uid') or ''


def _set_auth_cookie(resp, token: str):
    resp.set_cookie(COOKIE_NAME, token, max_age=users.TOKEN_TTL_S, httponly=True,
                    samesite='Lax', secure=bool(request.is_secure))
    return resp


# ---------------------------------------------------------------- 登录防爆破
# 按「来源 IP」和「用户名」两个维度分别计数：
#  - 只按 IP：同一出口的人会互相拖累（朋友共用一个 NAT 就可能被误伤）
#  - 只按用户名：攻击者换个名字就绕过去了
# 两个都算，任一超标就锁。
_login_fails = {}
_login_lock = threading.Lock()
LOGIN_MAX_FAILS = 5
LOGIN_WINDOW_S = 600


def _login_keys(ip: str, name: str) -> list:
    keys = [f'ip:{ip}']
    if name:
        keys.append(f'user:{name.lower()}')
    return keys


def _login_locked_for(ip: str, name: str) -> int:
    now = time.time()
    with _login_lock:
        for key in _login_keys(ip, name):
            stamps = [t for t in (_login_fails.get(key) or []) if now - t < LOGIN_WINDOW_S]
            if stamps:
                _login_fails[key] = stamps
            else:
                _login_fails.pop(key, None)
            if len(stamps) >= LOGIN_MAX_FAILS:
                return int(LOGIN_WINDOW_S - (now - stamps[0])) + 1
    return 0


def _note_login_fail(ip: str, name: str) -> None:
    now = time.time()
    with _login_lock:
        if len(_login_fails) > 5000:
            _login_fails.clear()
        for key in _login_keys(ip, name):
            stamps = [t for t in (_login_fails.get(key) or []) if now - t < LOGIN_WINDOW_S]
            stamps.append(now)
            _login_fails[key] = stamps


def _clear_login_fails(ip: str, name: str) -> None:
    with _login_lock:
        for key in _login_keys(ip, name):
            _login_fails.pop(key, None)


@app.before_request
def _guard():
    '''除了少数公开路径，/api 一律要求登录；静态页面和图标放行。'''
    path = request.path
    if not path.startswith('/api/'):
        return None
    if path in PUBLIC_PATHS:
        return None
    token = request.cookies.get(COOKIE_NAME) or ''
    if not token:
        header = request.headers.get('Authorization') or ''
        if header.lower().startswith('bearer '):
            token = header[7:].strip()
    user = users.resolve(token)
    if not user:
        return jsonify({'error': 'unauthorized', 'login_required': True}), 401
    g.user = user
    g.token = token
    return None


@app.get('/api/auth/status')
def auth_status():
    '''前端启动时问一次：要不要初始化、当前登录了谁、注册需不需要邀请码'''
    token = request.cookies.get(COOKIE_NAME) or ''
    user = users.resolve(token)
    return jsonify({
        'needs_setup': users.user_count() == 0,
        'invite_required': bool(users.invite_code()),
        'user': user,
    })


@app.post('/api/auth/register')
def auth_register():
    data = request.get_json(silent=True) or {}
    try:
        result = users.register(data.get('name') or '', data.get('password') or '',
                                data.get('invite') or '')
    except ValueError as err:
        return jsonify({'error': str(err)}), 400
    # 第一个账号顺手接管升级前的单人登录态，省得重新扫码
    if result.get('role') == 'owner':
        claimed = sessionstore.claim_legacy(result['uid'])
        if claimed:
            result['claimed'] = claimed
    return _set_auth_cookie(jsonify({'user': result}), result['token'])


@app.post('/api/auth/login')
def auth_login():
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    ip = request.remote_addr or '?'
    # 防爆破：同一来源连续失败过多就锁一段时间
    wait_s = _login_locked_for(ip, name)
    if wait_s:
        return jsonify({'error': f'尝试太频繁，请 {wait_s} 秒后再试'}), 429
    try:
        result = users.login(name, data.get('password') or '')
    except ValueError as err:
        _note_login_fail(ip, name)
        return jsonify({'error': str(err)}), 401
    _clear_login_fails(ip, name)
    return _set_auth_cookie(jsonify({'user': result}), result['token'])


@app.post('/api/auth/logout')
def auth_logout():
    users.logout(getattr(g, 'token', '') or '')
    resp = jsonify({'ok': True})
    resp.delete_cookie(COOKIE_NAME)
    return resp


@app.get('/api/me')
def me():
    return jsonify({'user': current_user()})


# ---------------------------------------------------------------------------
# 收藏（我喜欢的音乐）
#
# 以前只存在浏览器 localStorage，换设备就没了，原生端也读不到。
# 现在按用户存服务端，网页和 App 共用同一份。
# ---------------------------------------------------------------------------
@app.get('/api/local/playlists')
def local_playlists_list():
    """跨端歌单：网页和 App 共用一份"""
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    return jsonify({'playlists': cloudplaylists.list_for(uid)})


@app.put('/api/local/playlists/<pid>')
def local_playlist_save(pid):
    """整份覆盖一个歌单（last-write-wins）"""
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    body = request.get_json(silent=True) or {}
    body['id'] = pid
    try:
        saved = cloudplaylists.upsert(uid, body)
    except ValueError as err:
        return jsonify({'error': str(err)}), 400
    return jsonify({'playlist': saved})


@app.delete('/api/local/playlists/<pid>')
def local_playlist_delete(pid):
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    cloudplaylists.remove(uid, pid)
    return jsonify({'ok': True})


@app.post('/api/local/playlists/bulk')
def local_playlists_bulk():
    """整包替换：浏览器第一次把本地歌单迁移到服务端时用"""
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    body = request.get_json(silent=True) or {}
    items = body.get('playlists')
    if not isinstance(items, list):
        return jsonify({'error': 'playlists 必须是数组'}), 400
    return jsonify({'playlists': cloudplaylists.replace_all(uid, items)})


@app.get('/api/favorites')
def favorites_list():
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    items = favstore.list_for(uid)
    # _fav_at 只用于排序，别传给客户端
    clean = [{k: v for k, v in t.items() if not k.startswith('_')} for t in items]
    return jsonify({'tracks': clean, 'count': len(clean)})


@app.post('/api/favorites')
def favorites_add():
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    data = request.get_json(silent=True) or {}
    track = data.get('track') or {}
    if not (track.get('title') or '').strip():
        return jsonify({'error': '缺少曲目信息'}), 400
    favstore.add(uid, track)
    return jsonify({'ok': True, 'count': len(favstore.list_for(uid))})


@app.delete('/api/favorites')
def favorites_remove():
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    data = request.get_json(silent=True) or {}
    key = (data.get('key') or '').strip()
    if not key:
        return jsonify({'error': '缺少 key'}), 400
    favstore.remove(uid, key)
    return jsonify({'ok': True, 'count': len(favstore.list_for(uid))})


@app.post('/api/me/password')
def change_my_password():
    '''自己改密码：验证旧密码，改完所有设备重新登录'''
    data = request.get_json(silent=True) or {}
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    try:
        users.change_password(uid, data.get('old_password') or '', data.get('new_password') or '')
    except ValueError as err:
        return jsonify({'error': str(err)}), 400
    resp = jsonify({'ok': True})
    resp.delete_cookie(COOKIE_NAME)
    return resp


@app.post('/api/me/delete')
def delete_me():
    '''
    注销自己的账号。

    《个人信息保护法》要求提供便捷的账号注销途径，所以这里做成自助操作：
    校验密码 → 删账号 → 删该用户在各平台的登录态 → 清 Cookie。
    最后一个 owner 注销时，如果还有别的成员，把 owner 转给最早注册的那个。
    '''
    data = request.get_json(silent=True) or {}
    password = data.get('password') or ''
    user = current_user() or {}
    uid = user.get('uid') or ''
    if not uid:
        return jsonify({'error': '未登录'}), 401

    # 要求输入密码，避免别人拿到你已登录的浏览器就能删号
    try:
        users.login(user.get('name') or '', password)
    except ValueError:
        return jsonify({'error': '密码不正确'}), 403

    sessionstore.clear_all(uid)
    favstore.clear_all(uid)
    cloudplaylists.clear_all(uid)
    users.drop_user(uid)

    resp = jsonify({'ok': True})
    resp.delete_cookie(COOKIE_NAME)
    return resp


# ---------------------------------------------------------------------------
# 客户端分发
#
# APK 由服务器自己托管：手机打开 /install 就能下载安装，
# 不用再传到网盘或者让人找你要素安装包。
# ---------------------------------------------------------------------------
INSTALL_HTML = '''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>安装蜂享音乐</title>
<style>
  :root { color-scheme: light; }
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh;
    display: flex; align-items: center; justify-content: center; padding: 24px;
    font-family: -apple-system, 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif;
    background:
      radial-gradient(120% 80% at 50% -10%, rgba(0,203,100,.20) 0%, rgba(0,203,100,.10) 40%, transparent 72%),
      #121212;
    color: #d9d9d9;
  }
  .card {
    width: 100%; max-width: 380px; padding: 32px 24px 24px;
    background: #1c1c1c; border-radius: 18px; border: 1px solid #2b2b2b;
    box-shadow: 0 12px 36px rgba(0,0,0,.65); text-align: center;
  }
  img { width: 64px; height: 64px; border-radius: 15px; }
  h1 { margin: 14px 0 0; font-size: 22px; letter-spacing: .04em; color: #fff; }
  .sub { margin: 4px 0 0; font-size: 11px; color: #7a7a7a; letter-spacing: .14em; }
  .qr {
    display: block; width: 168px; height: 168px; margin: 20px auto 4px;
    padding: 8px; background: #fff; border: 1px solid #2b2b2b; border-radius: 12px;
  }
  .qr-hint { margin: 0 0 4px; font-size: 11px; color: #7a7a7a; }
  .btn {
    display: flex; align-items: center; justify-content: center; gap: 8px;
    height: 46px; margin-top: 12px; border-radius: 999px;
    font-size: 15px; text-decoration: none; font-weight: 500;
  }
  .btn--main { background: linear-gradient(135deg, #0df283 0%, #00cb64 100%); color: #04150c; }
  .btn--ghost { border: 1px solid #383838; color: #d9d9d9; }
  .hint { margin: 16px 0 0; font-size: 12px; line-height: 1.7; color: #7a7a7a; text-align: left; }
  .hint b { color: #a6a6a6; }
  .ways { margin: 18px 0 4px; display: flex; flex-direction: column; gap: 10px; }
  .way {
    padding: 12px 14px; border: 1px solid #2b2b2b; border-radius: 12px;
    background: #1c1c1c; text-align: left;
  }
  .way p { margin: 6px 0 0; font-size: 12px; line-height: 1.75; color: #7a7a7a; }
  .way p b { color: #d9d9d9; }
  .way__tag {
    display: inline-block; padding: 2px 8px; border-radius: 999px;
    font-size: 11px; color: #00cb64; background: rgba(0, 203, 100, .14);
  }
  .way__tag--ios { color: #a6a6a6; background: rgba(255, 255, 255, .08); }
  .hint a { color: #00cb64; }
  code { font-family: ui-monospace, Menlo, monospace; font-size: 11px;
         background: #262626; padding: 1px 5px; border-radius: 3px; color: #a6a6a6; }
</style>
</head>
<body>
  <div class="card">
    <img src="/logo.svg" alt="蜂享音乐">
    <h1>蜂享音乐</h1>
    <p class="sub">多源无损播放器</p>

    <img class="qr" src="/qr.svg" alt="扫码安装" loading="lazy">
    <p class="qr-hint">手机扫码打开本页</p>

    <a class="btn btn--main" href="/app-native.apk">下载安卓客户端 2.2（原生）</a>
    <a class="btn btn--ghost" href="/">直接用网页版</a>

    <div class="ways">
      <div class="way">
        <span class="way__tag">安卓</span>
        <p><b>下载客户端</b>：点上面第一个按钮。装好之后能锁屏播放、离线下载、长按加歌单。</p>
      </div>
      <div class="way">
        <span class="way__tag way__tag--ios">iPhone / iPad</span>
        <p><b>装到主屏</b>：用 <b>Safari</b> 打开本页 → 点底部中间的「分享」→ 找到「添加到主屏幕」→「添加」。<br>
           从桌面图标打开就没有地址栏了，锁屏后音乐继续播放，锁屏上能看歌名和封面。</p>
      </div>
      <div class="way">
        <span class="way__tag">电脑</span>
        <p>直接<b>用网页版</b>，Chrome / Edge 地址栏右侧点「安装」即可。</p>
      </div>
    </div>
    <p class="hint">
      <b>注意</b>：微信 / QQ 的内置浏览器不支持「添加到主屏幕」，请把链接复制到系统浏览器（Safari / Chrome）里打开。<br>
      需要全部功能的话还有 <a href="/app.apk">1.2 网页壳版</a>（界面是网页，功能最全）。
    </p>
  </div>
</body>
</html>'''


@app.get('/admin')
def admin_page():
    """管理概览页；数据本身由 /api/admin/overview 现取，页面里不含任何用户数据"""
    nonce = uuid.uuid4().hex
    html = ADMIN_HTML.replace('<script>', f'<script nonce="{nonce}">', 1)
    resp = Response(html, mimetype='text/html')
    resp.headers['Content-Security-Policy'] = (
        f"default-src 'self'; script-src 'nonce-{nonce}'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'self'"
    )
    return resp


@app.get('/api/shared/playlists')
def shared_playlists():
    """公共歌单：管理员发布、所有人可见"""
    if not current_uid():
        return jsonify({'error': '未登录'}), 401
    return jsonify({'playlists': sharedstore.list_all()})


@app.post('/api/shared/playlists')
def shared_publish():
    """发布一个歌单（只有管理员能操作）"""
    denied = _require_owner()
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    playlist = body.get('playlist') if isinstance(body.get('playlist'), dict) else body
    try:
        saved = sharedstore.publish(playlist, (current_user() or {}).get('name') or '')
    except ValueError as err:
        return jsonify({'error': str(err)}), 400
    return jsonify({'playlist': saved})


@app.delete('/api/shared/playlists/<pid>')
def shared_unpublish(pid):
    denied = _require_owner()
    if denied:
        return denied
    return jsonify({'ok': sharedstore.unpublish(pid)})


@app.get('/api/admin/overview')
def admin_overview():
    """管理后台的总览数据：只对 owner 开放"""
    denied = _require_owner()
    if denied:
        return denied

    import datetime
    import json
    import shutil
    import socket
    import time as _time

    now = _time.time()
    started = globals().get('_STARTED_AT') or now

    # ---- 用户维度：收藏 / 歌单 / 绑定平台各有多少 ----
    all_users = users.list_users()
    rows, fav_total, pl_total, sess_total = [], 0, 0, 0
    fav_users = pl_users = sess_users = 0
    for u in all_users:
        uid = u.get('uid') or ''
        try:
            favs = favstore.list_for(uid)
        except Exception:
            favs = []
        try:
            pls = cloudplaylists.list_for(uid)
        except Exception:
            pls = []
        try:
            sess = sessionstore.all_sessions(uid)
        except Exception:
            sess = {}
        if favs:
            fav_users += 1
        if pls:
            pl_users += 1
        if sess:
            sess_users += 1
        fav_total += len(favs)
        pl_total += len(pls)
        sess_total += len(sess)
        rows.append({
            'name': u.get('name') or '',
            'role': u.get('role') or 'member',
            'created_at': u.get('created') or 0,
            'favorites': len(favs),
            'playlists': len(pls),
            'sessions': len(sess),
        })

    # ---- 数据文件自检：能不能解析 ----
    files = []
    for name in ('.users.json', '.sessions.json', '.matches.json',
                 '.favorites.json', '.playlists.json', '.env'):
        fp = BASE_DIR / name
        item = {'name': name, 'ok': True, 'bytes': 0, 'mtime': 0}
        try:
            if fp.exists():
                st = fp.stat()
                item['bytes'] = st.st_size
                item['mtime'] = int(st.st_mtime)
                if name.endswith('.json'):
                    with open(fp, 'r', encoding='utf-8') as handle:
                        json.load(handle)
        except Exception:
            item['ok'] = False
        files.append(item)

    # ---- 目录体积 ----
    def dir_bytes(path):
        total = 0
        try:
            for root, _dirs, names in os.walk(path):
                for n in names:
                    try:
                        total += os.path.getsize(os.path.join(root, n))
                    except OSError:
                        pass
        except OSError:
            pass
        return total

    downloads = BASE_DIR / 'downloads'
    dl_files = 0
    try:
        dl_files = sum(len(fs) for _r, _d, fs in os.walk(downloads))
    except OSError:
        pass

    with _match_lock:
        match_memory = len(_matches)
    # 重启后内存是空的，但磁盘缓存还在；概览要显示用户实际拥有的量
    match_disk = 0
    try:
        with open(BASE_DIR / '.matches.json', 'r', encoding='utf-8') as handle:
            cached = json.load(handle)
        match_disk = len(cached.get('matches') or cached) if isinstance(cached, dict) else len(cached)
    except Exception:
        match_disk = 0

    du = shutil.disk_usage(str(BASE_DIR))
    backups_dir = BASE_DIR.parent / 'backups'
    try:
        tars = sorted(backups_dir.glob('shiyin-*.tgz'), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        tars = []

    def fmt_dur(sec):
        sec = int(max(0, sec))
        d, rem = divmod(sec, 86400)
        h, rem = divmod(rem, 3600)
        m = rem // 60
        if d:
            return f'{d} 天 {h} 小时'
        if h:
            return f'{h} 小时 {m} 分'
        return f'{m} 分钟'

    return jsonify({
        'server': {
            'time_text': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'uptime_text': fmt_dur(now - started),
            'python': sys.version.split()[0],
            'hostname': socket.gethostname(),
        },
        'users': {
            'count': len(all_users),
            'owners': sum(1 for u in all_users if u.get('role') == 'owner'),
            'list': sorted(rows, key=lambda r: r['created_at']),
        },
        'data': {
            'favorites_total': fav_total,
            'favorites_users': fav_users,
            'playlists_total': pl_total,
            'playlists_users': pl_users,
            'sessions_platforms': sess_total,
            'sessions_users': sess_users,
            'matches': max(match_disk, match_memory),
            'shared_playlists': sharedstore.stats()['count'],
            'shared_tracks': sharedstore.stats()['tracks'],
            'matches_memory': match_memory,
            'downloads_files': dl_files,
            'downloads_bytes': dir_bytes(downloads),
        },
        'storage': {
            'disk_total': du.total,
            'disk_free': du.free,
            'disk_used_pct': round((du.total - du.free) * 100.0 / du.total, 1) if du.total else 0,
            'app_bytes': dir_bytes(BASE_DIR),
        },
        'backups': {
            'count': len(tars),
            'bytes': dir_bytes(backups_dir),
            'latest': tars[0].name if tars else '',
            'latest_at': int(tars[0].stat().st_mtime) if tars else 0,
        },
        'files': files,
    })


@app.get('/install')
def install_page():
    '''手机扫码安装页：给出 APK 下载和网页版入口'''
    host = request.host or '127.0.0.1:8765'
    html = INSTALL_HTML.replace('__SERVER__', f'{request.scheme}://{host}')
    return Response(html, mimetype='text/html; charset=utf-8')


# ---------------------------------------------------------------------------
# 法律页面
#
# 应用商店上架会逐页核对隐私政策和用户协议，且必须能从 App 内打开。
# 隐私政策里写的权限和数据项，要和 AndroidManifest 里实际申请的一致。
# ---------------------------------------------------------------------------
LEGAL_SHELL = '''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__ · 蜂享音乐</title>
<style>
  body {
    margin: 0; padding: 24px 20px 60px; background: #121212;
    font: 15px/1.85 -apple-system, 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif;
    color: #d9d9d9;
  }
  main { max-width: 720px; margin: 0 auto; background: #1c1c1c; border: 1px solid #2b2b2b;
         border-radius: 14px; padding: 28px 24px; }
  h1 { margin: 0 0 4px; font-size: 21px; color: #fff; }
  h2 { margin: 26px 0 8px; font-size: 15px; color: #fff; }
  .meta { margin: 0 0 22px; font-size: 12px; color: #7a7a7a; }
  p, li { font-size: 14px; color: #a6a6a6; }
  b { color: #d9d9d9; }
  ul { padding-left: 20px; }
  li { margin: 4px 0; }
  table { width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 13px; }
  th, td { border: 1px solid #2b2b2b; padding: 8px 10px; text-align: left; vertical-align: top; }
  th { background: #262626; font-weight: 500; color: #d9d9d9; }
  .back { display: inline-block; margin-top: 26px; color: #00cb64; text-decoration: none; font-size: 14px; }
  code { background: #262626; padding: 1px 5px; border-radius: 3px; font-size: 12px; color: #a6a6a6; }
</style>
</head>
<body><main>__BODY__</main></body></html>'''

PRIVACY_BODY = '''
<h1>隐私政策</h1>
<p class="meta">更新日期：2026 年 12 月 14 日 ｜ 生效日期：2026 年 12 月 9 日</p>

<p>蜂享音乐是一个可以自己部署的音乐播放器。本政策说明我们在你使用过程中如何处理你的信息。
与常见商业音乐 App 不同，蜂享音乐的所有数据都保存在<b>你自己（或服务提供方）部署的服务器</b>上，
我们不会把这些数据上传或共享给任何第三方。</p>

<h2>一、我们处理哪些信息</h2>
<table>
  <tr><th>信息</th><th>用途</th><th>是否必需</th></tr>
  <tr><td>账号名、密码（PBKDF2 加盐哈希，不保存明文）</td><td>登录、区分不同用户的歌单</td><td>必需</td></tr>
  <tr><td>第三方平台登录凭证（QQ 音乐 / 网易云 / 汽水等）</td><td>读取你授权范围内的歌单与播放链接</td><td>你主动授权时</td></tr>
  <tr><td>你自建的歌单（名称与其中的歌曲信息）、收藏、播放记录</td><td>展示你的音乐库；自建歌单会同步到服务器，让你在网页和手机上看到同一份</td><td>必需</td></tr>
  <tr><td>登录时间、IP 地址</td><td>防止暴力破解、排查故障</td><td>必需</td></tr>
</table>

<h2>二、我们不收集什么</h2>
<ul>
  <li>通讯录、通话记录、短信</li>
  <li>精确或粗略地理位置</li>
  <li>相册、文件（除非你主动点击「下载」保存歌曲）</li>
  <li>IMEI、MAC、Android ID 等设备唯一标识</li>
  <li>麦克风录音（本应用没有听歌识曲功能）</li>
</ul>

<h2>三、App 申请的权限</h2>
<table>
  <tr><th>权限</th><th>用途</th><th>可以拒绝吗</th></tr>
  <tr><td>网络访问（INTERNET / ACCESS_NETWORK_STATE）</td><td>加载页面、播放音频、判断是否离线</td><td>拒绝则无法使用</td></tr>
  <tr><td>通知（POST_NOTIFICATIONS）</td><td>在通知栏和锁屏显示正在播放的歌曲</td><td>可以，不影响播放</td></tr>
  <tr><td>前台服务（FOREGROUND_SERVICE / MEDIA_PLAYBACK）</td><td>切到后台后继续播放</td><td>系统自动授予</td></tr>
  <tr><td>唤醒锁（WAKE_LOCK）</td><td>息屏时不中断音频</td><td>系统自动授予</td></tr>
  <tr><td>存储（WRITE_EXTERNAL_STORAGE，仅安卓 9 及以下）</td>
      <td>把登录二维码存进相册，方便用平台 App 的「相册扫码」完成绑定</td>
      <td>可以，改用另一台设备扫码</td></tr>
</table>
<p>未在上表出现的权限，本应用不会申请。</p>

<h2>四、信息如何保存</h2>
<p>数据保存在部署本应用的服务器上，目录权限为 <code>600</code>（仅服务进程可读），
服务器每日自动备份并保留 14 天。传输过程使用 HTTPS 加密。</p>

<h2>五、你的权利</h2>
<ul>
  <li><b>查阅、更正</b>：登录后在「设置」中查看账号信息。</li>
  <li><b>删除</b>：登录后进入「设置 → 账号」，点击「注销账号」，账号及其歌单、播放记录会被立即删除，不可恢复。</li>
  <li><b>撤回授权</b>：在系统设置中关闭通知权限，或在「设置 → 平台账号」中断开第三方平台授权。</li>
</ul>

<h2>六、未成年人</h2>
<p>本应用不面向 14 周岁以下儿童单独提供服务。若你是未成年人，请在监护人指导下使用。</p>

<h2>七、政策变更</h2>
<p>本政策更新时会修改页面顶部的日期。涉及权利实质变更的，会在应用内提示。</p>

<h2>八、联系我们</h2>
<p>对本政策有疑问，可联系部署本服务的运营者。若你是自行部署的使用者，请联系你的服务提供方。</p>
'''

TERMS_BODY = '''
<h1>用户协议</h1>
<p class="meta">更新日期：2026 年 12 月 14 日 ｜ 生效日期：2026 年 12 月 9 日</p>

<h2>一、服务说明</h2>
<p>蜂享音乐是一个开源的多源音乐播放器，本身不存储、不提供任何音乐文件。播放的音频由第三方平台
（如酷我、QQ 音乐、网易云音乐、咪咕等）的公开接口提供，本应用只做检索、整理与播放调度。</p>

<h2>二、账号</h2>
<ul>
  <li>你需要自行保管账号密码，因保管不当造成的损失由你承担。</li>
  <li>邀请码由服务提供方发放，不得转售或公开传播。</li>
  <li>你可以随时在「设置 → 账号」中注销账号，注销后数据不可恢复。</li>
</ul>

<h2>三、使用规范</h2>
<p>你承诺不利用本服务从事下列行为：</p>
<ul>
  <li>违反法律法规或公序良俗</li>
  <li>批量抓取、爬取第三方平台数据</li>
  <li>将服务转售、出租或提供给未授权的第三方</li>
  <li>攻击、探测服务器，或试图绕过访问控制</li>
</ul>

<h2>四、第三方内容</h2>
<p>音频、封面、歌词的版权归各自权利人所有。本应用不主张任何权利，也不对第三方内容的
合法性、准确性、可用性作出保证。链接失效、音质变化、平台限制 VIP 等情况属于第三方行为，
本应用无法控制。</p>

<h2>五、免责</h2>
<p>本服务按「现状」提供。因网络故障、第三方接口变更、不可抗力导致的服务中断或数据丢失，
在法律允许的范围内不承担责任。请自行做好重要数据的备份。</p>

<h2>六、服务变更与终止</h2>
<p>服务提供方可以随时修改或终止服务，重大变更会提前在应用内公告。</p>

<h2>七、协议变更</h2>
<p>本协议更新时会修改页面顶部的日期。继续使用即视为接受更新后的协议。</p>
'''


def _legal_page(title: str, body: str) -> Response:
    html = (LEGAL_SHELL
            .replace('__TITLE__', title)
            .replace('__BODY__', body))
    return Response(html, mimetype='text/html; charset=utf-8')


@app.get('/privacy')
def privacy_page():
    return _legal_page('隐私政策', PRIVACY_BODY)


@app.get('/terms')
def terms_page():
    return _legal_page('用户协议', TERMS_BODY)


@app.get('/qr.svg')
def qr_svg():
    '''
    把任意链接渲染成二维码 SVG。

    内部流通时最方便的分享方式：打开 /install，把这码给对方扫，
    不用念一串 https://域名:端口。
    '''
    target = (request.args.get('d') or '').strip()
    if not target:
        target = f'{request.scheme}://{request.host}/install'
    if len(target) > 500:
        return Response('too long', status=400)
    try:
        import io

        import qrcode
        import qrcode.image.svg
        img = qrcode.make(target, image_factory=qrcode.image.svg.SvgPathImage,
                          box_size=10, border=2)
        buf = io.BytesIO()
        img.save(buf)
        return Response(buf.getvalue(), mimetype='image/svg+xml',
                        headers={'Cache-Control': 'public, max-age=86400'})
    except Exception:
        return Response('qr unavailable', status=503)


@app.get('/app.apk')
def app_apk():
    path = DIST_DIR / 'app.apk'
    if not path.is_file():
        return jsonify({'error': '服务器上还没有放 APK'}), 404
    return send_from_directory(DIST_DIR, 'app.apk',
                               mimetype='application/vnd.android.package-archive',
                               as_attachment=True, download_name='shiyin.apk')


@app.get('/app-native.apk')
def app_native_apk():
    '''2.2 原生客户端'''
    path = DIST_DIR / 'app-native.apk'
    if not path.is_file():
        return jsonify({'error': '服务器上还没有放原生 APK'}), 404
    return send_from_directory(DIST_DIR, 'app-native.apk',
                               mimetype='application/vnd.android.package-archive',
                               as_attachment=True, download_name='shiyin-2.2.apk')


# ---------------------------------------------------------------------------
# 管理员：邀请码 + 成员列表
# ---------------------------------------------------------------------------
def _require_owner():
    user = current_user() or {}
    if user.get('role') != 'owner':
        return jsonify({'error': '只有管理员能改这个'}), 403
    return None


@app.get('/api/admin/invite')
def admin_get_invite():
    denied = _require_owner()
    if denied:
        return denied
    # 环境变量优先：设了 SHIYIN_INVITE 就不允许在界面上改（否则会让人以为改了没生效）
    env_locked = bool((os.environ.get('SHIYIN_INVITE') or '').strip())
    return jsonify({'invite': users.invite_code(), 'locked_by_env': env_locked,
                    'users': users.list_users()})


@app.post('/api/admin/invite')
def admin_set_invite():
    denied = _require_owner()
    if denied:
        return denied
    if (os.environ.get('SHIYIN_INVITE') or '').strip():
        return jsonify({'error': '邀请码由环境变量 SHIYIN_INVITE 控制，请改环境变量后重启'}), 400
    data = request.get_json(silent=True) or {}
    code = (data.get('invite') or '').strip()
    if code and (len(code) < 4 or len(code) > 32):
        return jsonify({'error': '邀请码长度要在 4-32 之间'}), 400
    users.set_invite(code)
    return jsonify({'ok': True, 'invite': users.invite_code()})


@app.delete('/api/admin/users/<uid>')
def admin_drop_user(uid):
    denied = _require_owner()
    if denied:
        return denied
    if uid == current_uid():
        return jsonify({'error': '不能删自己'}), 400
    users.drop_user(uid)
    return jsonify({'ok': True, 'users': users.list_users()})


@app.post('/api/admin/users/<uid>/password')
def admin_reset_password(uid):
    '''
    管理员重置成员密码。

    朋友忘了密码不用删号重建（那样歌单和平台绑定全丢），
    直接给个新的临时密码，让他登录后自己改。
    '''
    denied = _require_owner()
    if denied:
        return denied
    data = request.get_json(silent=True) or {}
    try:
        users.set_password(uid, data.get('password') or '')
    except ValueError as err:
        return jsonify({'error': str(err)}), 400
    return jsonify({'ok': True})


@app.post('/api/admin/users/<uid>/kick')
def admin_kick_user(uid):
    '''把某个人踢下线（token 作废），密码不变'''
    denied = _require_owner()
    if denied:
        return denied
    if uid == current_uid():
        return jsonify({'error': '不能踢自己'}), 400
    users.revoke_tokens(uid)
    return jsonify({'ok': True})


# ---------------------------------------------------------------------------
# account: QR login + playlists
# ---------------------------------------------------------------------------
@app.get('/api/sessions')
def sessions_list():
    return jsonify({'sessions': sessionstore.all_sessions(current_uid()),
                    'providers': sessionstore.PROVIDERS, 'bindable': sessionstore.BINDABLE})


@app.get('/api/accounts')
def accounts():
    '''绑定中心：一次拿全「哪些平台可绑、哪些已绑、绑的是谁」'''
    saved = sessionstore.all_sessions(current_uid())
    has_wechat = bool(saved.get('wechat'))
    out = []
    for item in sessionstore.BINDABLE:
        key = item['key']
        session = saved.get(key) or {}
        user = session.get('user') or {}
        bound = bool(session)
        via = ''
        # 微信通道写的 QQ会话不重复算成「你绑了 QQ」
        if key == 'qq' and bound and has_wechat and session.get('saved_at') == (saved.get('wechat') or {}).get('saved_at'):
            bound = False
            via = 'wechat'
        out.append({**item, 'bound': bound, 'via': via,
                    'nickname': user.get('nickname') or '', 'user_id': user.get('user_id') or '',
                    'saved_at': session.get('saved_at'),
                    'usable': bool(session)})
    return jsonify({'accounts': out})


@app.post('/api/login/<provider>')
def login_start(provider):
    if provider not in sessionstore.PROVIDERS:
        return jsonify({'error': 'unknown provider'}), 400
    uid = current_uid()
    ticket = ''
    if provider == 'wechat':
        ticket = _issue_wx_ticket(uid)
    try:
        info = sessionstore.start_login(uid, provider)
    except Exception as err:
        return jsonify({'error': f'{type(err).__name__}: {err}'}), 502
    resp = jsonify(info)
    if ticket:
        resp.set_cookie(
            'shiyin_wx_ticket', ticket, max_age=WX_TICKET_TTL,
            httponly=True, samesite='Lax', secure=bool(request.is_secure), path='/',
        )
    return resp


@app.post('/api/credentials/<provider>')
def credential_import(provider):
    '''手动导入凭证：汽水这种没有网页版的平台只能走这条。
    body 可以是任意形状的 JSON（cookie 字典 / header 字典 / 整包抓包结果）。'''
    if provider not in sessionstore.PROVIDERS:
        return jsonify({'error': 'unknown provider'}), 400
    payload = request.get_json(silent=True)
    if payload is None:
        # 也接受直接贴一段 cookie 字符串或 key=value 文本
        raw = (request.get_data(as_text=True) or '').strip()
        payload = {}
        for part in re.split(r'[;\n&]', raw):
            if '=' in part:
                k, v = part.split('=', 1)
                payload[k.strip()] = v.strip()
    try:
        result = sessionstore.import_credential(current_uid(), provider, payload or {})
    except Exception as err:
        return jsonify({'error': f'{type(err).__name__}: {err}'}), 400
    # 汽水没有网页版可对照，导完直接试搜一次，立刻告诉用户这套签名能不能用
    if provider == 'soda':
        result['test'] = _soda_selfcheck(current_uid())
    return jsonify(result)


def _soda_selfcheck(uid: str) -> dict:
    '''用刚导入的汽水凭证试搜一首，验证签名是否可用'''
    try:
        items = _search_soda_catalog('周杰伦', uid)
    except Exception as err:
        return {'ok': False, 'count': 0, 'message': f'调用出错：{type(err).__name__}: {err}'}
    if not items:
        return {
            'ok': False, 'count': 0,
            'message': '接口返回空。常见原因：X-Helios / X-Medusa 过期，或 iid / device_id 漏填。重新抓一次再试。',
        }
    return {
        'ok': True, 'count': len(items),
        'message': f'可用，测试搜到 {len(items)} 首',
        'sample': f"{items[0]['title']} - {items[0]['artists']}",
    }


@app.post('/api/login/netease/sms')
def netease_sms_send():
    '''发网易云短信验证码：扫码被 8821 风控挡住时的可靠通道'''
    data = request.get_json(silent=True) or {}
    try:
        return jsonify(sessionstore.netease_sms_send(current_uid(), data.get('phone') or ''))
    except Exception as err:
        return jsonify({'state': 'failed', 'message': f'{type(err).__name__}: {err}'}), 502


@app.post('/api/login/netease/sms/verify')
def netease_sms_verify():
    data = request.get_json(silent=True) or {}
    try:
        result = sessionstore.netease_sms_login(current_uid(), data.get('phone') or '', data.get('code') or '')
    except Exception as err:
        return jsonify({'state': 'failed', 'message': f'{type(err).__name__}: {err}'}), 502
    return jsonify({k: v for k, v in result.items() if k != 'cookies'})


@app.get('/api/login/<provider>/poll')
def login_poll(provider):
    if provider not in sessionstore.PROVIDERS:
        return jsonify({'error': 'unknown provider'}), 400
    try:
        return jsonify(sessionstore.poll_login(current_uid(), provider))
    except Exception as err:
        return jsonify({'state': 'failed', 'message': f'{type(err).__name__}: {err}'}), 200


@app.get('/api/login/wechat/debug')
def wechat_debug():
    '''登录卡住时打开这个看一眼：当前 uuid、最近几次长轮询的原始响应'''
    login = sessionstore._logins.get((current_uid(), 'wechat'))
    if login is None:
        return jsonify({'active': False})
    return jsonify({'active': True, 'uuid': getattr(login, 'uuid', ''),
                    'state': getattr(login, 'state', ''),
                    'code': getattr(login, 'code', ''),
                    'last': getattr(login, 'last', ''),
                    'trace': getattr(login, 'trace', [])[-8:]})


@app.post('/api/login/wechat/callback')
def wechat_callback():
    '''微信授权后微信只会回调 y.qq.com；中转页（或用户手工带上来的 code）把 code 交到这里，
    我们替 y.qq.com 做第 2 步兑换，token 因此不会出现在用户可见 URL 里'''
    payload = request.get_json(silent=True) or {}
    params = {**request.args.to_dict(), **{k: v for k, v in payload.items() if isinstance(v, str)}}
    uid = _callback_uid(params.get('ticket') or '')
    if not uid:
        return jsonify({'provider': 'wechat', 'state': 'failed',
                        'message': '没有进行中的微信登录'}), 401
    try:
        result = sessionstore.complete_wechat(uid, code=params.get('code') or '')
    except Exception as err:
        result = {'provider': 'wechat', 'state': 'failed', 'message': f'{type(err).__name__}: {err}'}
    return jsonify(result)


@app.post('/api/wechat/complete')
def wechat_complete():
    '''yqq_relay.py 在中转页里替浏览器调用：body 为 {code} 或 {wxaccess_token, openid, ...}'''
    payload = request.get_json(silent=True) or {}
    uid = _callback_uid(payload.get('ticket') or '')
    if not uid:
        return jsonify({'provider': 'wechat', 'state': 'failed',
                        'message': '没有进行中的微信登录'}), 401
    try:
        if payload.get('code'):
            result = sessionstore.complete_wechat(uid, code=payload['code'])
        elif any(payload.get(k) for k in ('wxaccess_token', 'access_token', 'musickey')):
            result = sessionstore.complete_wechat(uid, credential=payload)
        else:
            result = {'provider': 'wechat', 'state': 'failed', 'message': '既没有 code 也没有 credential'}
    except Exception as err:
        result = {'provider': 'wechat', 'state': 'failed', 'message': f'{type(err).__name__}: {err}'}
    return jsonify(result)


@app.get('/wechat-callback')
def wechat_callback_page():
    '''QQ音乐 redirect.html 里 surl 指向这里时，微信把 code 带进浏览器，本页再 POST 给后端'''
    code = request.args.get('code') or ''
    ticket = request.args.get('ticket') or request.cookies.get('shiyin_wx_ticket') or ''
    if not re.fullmatch(r'[0-9a-f]{32}', ticket):
        ticket = ''
    nonce = uuid.uuid4().hex
    # json.dumps 不转义 </script>，必须手动处理，否则 code 可以闭合脚本块
    safe_code = json.dumps(code).replace('</', '<\\/')
    safe_ticket = json.dumps(ticket)
    body = ('<!doctype html><meta charset="utf-8"><title>微信登录 · 黑胶夜航</title>'
            '<body style="font-family:system-ui;background:#0b0b0d;color:#ece2d0;display:grid;'
            'place-items:center;height:100vh;margin:0"><div style="text-align:center;max-width:420px">'
            '<h1 style="font-size:18px;letter-spacing:.3em">正在完成微信登录</h1>'
            '<p id="msg" style="color:#a99f8e;font-size:13px;line-height:1.7">正在把授权码换成 QQ音乐凭证…</p>'
            '<a href="/" style="color:#c8a15a;font-size:13px">回到播放器 →</a></div>'
            '<script nonce="' + nonce + '">async function go(){var m=document.getElementById("msg");var c=' + safe_code + ';var t=' + safe_ticket + ';'
            'if(!c){m.textContent="回调里没有 code（可能取消了授权）";return;}'
            'if(!t){m.textContent="登录会话已过期，请回到播放器重新发起微信登录";return;}'
            'try{var r=await fetch("/api/login/wechat/callback",{method:"POST",headers:{"Content-Type":"application/json"},'
            'body:JSON.stringify({code:c,ticket:t})});var j=await r.json();'
            'm.textContent=j.state==="success"?"登录成功，已写入本地会话。":("失败："+(j.message||""));'
            'm.style.color=j.state==="success"?"#7fd6b0":"#b3273a";}catch(e){m.textContent="请求失败："+e;}}go();</script></body>')
    resp = Response(body, content_type='text/html; charset=utf-8')
    resp.headers['Content-Security-Policy'] = (
        f"default-src 'none'; script-src 'nonce-{nonce}'; "
        "style-src 'unsafe-inline'; connect-src 'self'; "
        "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    )
    return resp


@app.delete('/api/session/<provider>')
def session_clear(provider):
    sessionstore.clear_session(current_uid(), provider)
    return jsonify({'ok': True, 'sessions': sessionstore.all_sessions(current_uid())})


@app.get('/api/playlists/<provider>')
def playlists(provider):
    if provider not in sessionstore.PROVIDERS:
        return jsonify({'error': 'unknown provider'}), 400
    items = sessionstore.list_playlists(current_uid(), provider)
    return jsonify({'provider': provider, 'count': len(items), 'playlists': items})


@app.get('/api/playlist/<provider>/<playlist_id>')
def playlist_tracks(provider, playlist_id):
    '''列歌单曲目：先用登录会话拿到曲目清单（秒回），无损链接由 /api/playlist/<p>/<id>/resolve 后台补。
    以前这里直接跑 musicdl.parseplaylist（逐首解析），167 首要几分钟，前端会先超时。'''
    if provider not in sessionstore.PROVIDERS:
        return jsonify({'error': 'unknown provider'}), 400
    source = 'NeteaseMusicClient' if provider == 'netease' else 'QQMusicClient'
    try:
        raw = sessionstore.playlist_tracks(current_uid(), provider, playlist_id)
    except Exception as err:
        return jsonify({'error': f'{type(err).__name__}: {err}'}), 502
    tracks = []
    for t in raw:
        title = t.get('name') or ''
        artists = t.get('artists') or ''
        if not title:
            continue
        tracks.append({
            'id': uuid.uuid4().hex[:12], 'title': title, 'artists': artists,
            'album': t.get('album') or '', 'source': source, 'source_label': SOURCE_LABEL[source],
            'ext': '', 'lossless': False, 'size': '', 'duration': 0, 'duration_text': '',
            'cover': '', 'lrc': [], 'url': None, 'headers': {}, 'protocol': 'HTTP',
            'mid': t.get('id'), 'unresolved': True,
            # 前端按「原曲名::原歌手」对齐匹配结果，初始列表也必须带这两个字段
            'origin_title': title, 'origin_artists': artists,
            # 专辑 mid：播放页用它拼 500x500 高清封面
            'origin_album_mid': t.get('album_mid') or '',
        })
    return jsonify({'provider': provider, 'playlist_id': str(playlist_id), 'count': len(tracks),
                    'lossless_count': 0, 'tracks': tracks, 'note': '无损链接正在后台解析'})


@app.get('/api/playlist/<provider>/<playlist_id>/resolve')
def playlist_resolve(provider, playlist_id):
    '''走平台官方接口逐首解析（只有 VIP/已购曲目才有链接，普通曲目会拿到 pneedbuy=1）'''
    if provider not in sessionstore.PROVIDERS:
        return jsonify({'error': 'unknown provider'}), 400
    source = 'NeteaseMusicClient' if provider == 'netease' else 'QQMusicClient'
    url = (f'https://music.163.com/#/playlist?id={playlist_id}' if provider == 'netease'
           else f'https://y.qq.com/n/ryqq/playlist/{playlist_id}')
    limit = int(request.args.get('limit') or 20)
    try:
        infos = get_client(source).parseplaylist(url)
    except Exception as err:
        return jsonify({'error': f'parseplaylist failed: {type(err).__name__}: {err}'}), 502
    playable = [to_track(i, verify=False) for i in infos
                if isinstance(i, SongInfo) and i.with_valid_download_url]
    return jsonify({'provider': provider, 'playlist_id': str(playlist_id),
                    'count': len(playable), 'limit': limit,
                    'lossless_count': sum(1 for t in playable if t.get('lossless')),
                    'tracks': playable})


# ---------------------------------------------------------------------------
# 歌单 → 免费源匹配（B 方案）
# 平台官方接口对普通曲目返回 pneedbuy，所以把歌单当「歌名索引」，
# 逐首去网易云/酷我/波点搜同名曲，命中即换成可播的无损链接。
# ---------------------------------------------------------------------------
def _norm(text: str) -> str:
    '''歌名归一化：去掉括号标注、live/伴奏等后缀，压缩空白'''
    s = (text or '').lower()
    s = re.sub(r'[（(\[【].*?[)）\]】]', ' ', s)
    s = re.sub(r'\s*[-–—]\s*.*$', ' ', s)
    for junk in ('live', '现场', '伴奏', '翻唱', 'cover', 'dj版', 'remix', 'remaster', '版'):
        s = s.replace(junk, ' ')
    s = re.sub(r'[^\w\u4e00-\u9fff]+', '', s)
    return s.strip()


_VERSION_GROUPS = {
    'dj': ('dj', '舞曲', '慢摇', '电音'),
    'live': ('live', '现场', '演唱会'),
    'instrumental': ('伴奏', '纯音乐', 'instrumental', 'karaoke', '卡拉ok', '消音'),
    'cover': ('翻唱', 'cover'),
    'remix': ('remix', '混音'),
    'acoustic': ('抒情', '钢琴', '吉他', '弹唱', 'acoustic', '不插电'),
    'female': ('女声', '女版'),
    'male': ('男声', '男版'),
    'ringtone': ('铃声', '片段', '高潮'),
    'speed': ('加速', '降调', '升调', '慢速', '0.8x', '1.2x'),
}


def _version_groups(text: str) -> set:
    '''从曲名里提取版本标签。普通「晴天」和「晴天 (Live)」必须是两个缓存键。'''
    s = (text or '').lower()
    found = set()
    for group, tokens in _VERSION_GROUPS.items():
        for token in tokens:
            if re.search(r'[a-z]', token):
                if re.search(r'(?<![a-z])' + re.escape(token) + r'(?![a-z])', s):
                    found.add(group)
                    break
            elif token in s:
                found.add(group)
                break
    return found


def _artist_parts(text: str) -> list:
    '''把「A · 原曲 B」「A feat. B」拆成可比较的歌手片段。'''
    return [
        a.strip() for a in re.split(
            r'[,/&、·×]|(?i:\s(?:feat|ft)\.?\s)', text or ''
        ) if a.strip()
    ]


def _score(candidate: dict, want_title: str, want_artists: list) -> float:
    '''给搜索结果打分：歌名归一化完全相同 0.6，包含 0.4；歌手重叠最多 0.4。

    商用匹配必须同歌手、同版本：
    - 有歌手信息时，候选人至少要有一个歌手对上，否则直接 0 分；
    - 点的是「抒情版」就不拿「DJ版」；点的是「Live」就不拿「伴奏」；
    - 点的是无版本后缀的原版，带 Live/DJ 的候选降权，但仍可作为最后兜底。
    '''
    ct, wt = _norm(candidate.get('title')), _norm(want_title)
    if not ct or not wt:
        return 0.0
    want_groups = _version_groups(want_title)
    cand_groups = _version_groups(candidate.get('title'))
    if want_groups and not want_groups.issubset(cand_groups):
        return 0.0
    if ct == wt:
        score = 0.6
    elif wt in ct or ct in wt:
        score = 0.4
    else:
        return 0.0
    got = _norm(candidate.get('artists'))
    if want_artists:
        hit = sum(1 for a in want_artists if a and _norm(a) in got)
        if hit == 0:
            return 0.0
        score += min(0.4, 0.4 * hit / max(1, len(want_artists)))
    if not want_groups and cand_groups:
        score -= 0.18
    return max(0.0, score)


def _match_one(item: dict, fast: bool = False) -> dict:
    '''一首歌单曲目 → 免费源里的最佳音源（找不到符合条件的返回 unresolved）。

    quality 来自 item['_quality']：
    - smart：保持速度优先，拿到可靠无损就停；
    - high：等主力源结果，实测规格后在同歌同歌手候选里选音质最高的；
    - lossless：只返回通过文件头校验的真无损，否则不播；
    - hires：只返回通过校验的高于 CD 规格（Hi-Res）音源。
    fast=True 只影响等待时长/是否使用补充源；校验与分层规则不变。
    '''
    title, artists_text, mid = item.get('name') or '', item.get('artists') or '', item.get('id')
    quality = audioq.normalize_quality(item.get('_quality'))
    want_artists = _artist_parts(artists_text)
    keyword = f'{title} {want_artists[0]}'.strip() if want_artists else title
    base = {'id': uuid.uuid4().hex[:12], 'title': title, 'artists': artists_text,
            'album': item.get('album') or '', 'source': 'QQMusicClient',
            'source_label': SOURCE_LABEL['QQMusicClient'], 'ext': '', 'lossless': False,
            'size': '', 'duration': 0, 'duration_text': '', 'cover': '', 'lrc': [],
            'url': None, 'headers': {}, 'protocol': 'HTTP', 'mid': mid,
            'origin_title': title, 'origin_artists': artists_text, 'unresolved': True,
            'origin_album_mid': item.get('album_mid') or '', 'matched_by': ''}
    audioq.refresh_quality_fields(base)
    best, best_score, best_source, best_lossless = None, 0.0, '', False
    candidates = []
    candidates_lock = threading.Lock()
    done = threading.Event()

    def consider(cand: dict, raw_score: float, source: str):
        '''记录候选，并维护 smart 模式下的快速早停状态。'''
        nonlocal best, best_score, best_source, best_lossless
        is_lossless = bool(cand.get('lossless'))
        score = raw_score + (0.15 if is_lossless else 0.0)
        better = (score > best_score + 1e-6) or (abs(score - best_score) <= 1e-6 and is_lossless and not best_lossless)
        if better:
            best, best_score, best_source, best_lossless = cand, score, source, is_lossless
        with candidates_lock:
            candidates.append((raw_score, len(candidates), cand, source))

    def collect(source: str):
        '''搜一个源，命中「无损 + 歌名歌手都对齐」就立刻收工'''
        if done.is_set():
            return
        try:
            infos = get_client(source, for_match=True).search(keyword=keyword)
        except Exception:
            return
        for info in infos:
            if not (isinstance(info, SongInfo) and info.with_valid_download_url):
                continue
            cand = to_track(info, verify=False)
            if not cand.get('url'):
                continue
            raw_score = _score(cand, title, want_artists)
            if raw_score <= 0:
                continue
            consider(cand, raw_score, source)
            # 音质优先/仅无损/仅Hi-Res 要等齐主力源并实测规格，不在这里提前收工。
            if quality != 'smart':
                continue
            # 无损源给到「歌名歌手都对齐」的结果就收工：补充源的分数档位更高不了
            # （补充源当前只会产出有损版，等于白等十几秒）
            # 用户点开在等：只要拿到无损且歌名对得上就先播，不再等另一个主力源
            # （波点实测 6-7s，酷我 2-3s；等齐两个源对点击体验来说太慢）
            threshold = 0.70 if fast else 0.85
            # 请求原版时，带 Live/DJ 的候选即使无损也先别收工，给原版一个机会；
            # 实在等不到，它仍会作为兜底结果进入最终 best。
            request_versioned = bool(_version_groups(title))
            candidate_versioned = bool(best and _version_groups(best.get('title')))
            if best_lossless and best_score >= threshold and (request_versioned or not candidate_versioned):
                done.set()
                return

    primary = [s for s in MATCH_SOURCES if s in MATCH_PRIMARY_SOURCES]
    extra = [s for s in MATCH_SOURCES if s not in MATCH_PRIMARY_SOURCES]
    # 第一轮：主力无损源并行
    pool = ThreadPoolExecutor(max_workers=max(1, len(primary)))
    futures = [pool.submit(collect, s) for s in primary]
    if fast:
        # 用户点了在等：拿到「无损 + 歌名歌手都对上」就立刻返回，
        # 不再等另一个源（酷我 5s、波点 7.6s，白等 2.6s 没意义）
        deadline = time.time() + MATCH_FAST_TIMEOUT_S
        grace_deadline = 0.0
        while time.time() < deadline:
            if done.is_set() or all(f.done() for f in futures):
                break
            if quality == 'smart' and best is not None and best_score >= 0.55 and not grace_deadline:
                grace_deadline = time.time() + MATCH_FAST_GRACE_S
            if quality == 'smart' and grace_deadline and time.time() >= grace_deadline:
                break
            time.sleep(0.1)
    else:
        wait(futures)
    pool.shutdown(wait=False)
    # 第二轮：主力没拿到无损结果时，才去补充源补齐「能播」而不追求音质
    # （实测补充源当前只产出有损 m4a，走这一步是为了覆盖主力源找不到的冷门歌）
    # 用户点了在等结果的场景跳过这一轮：几十秒换一首有损，不如直接告诉他没找到
    if extra and not best_lossless and not fast:
        with ThreadPoolExecutor(max_workers=max(1, len(extra))) as pool2:
            list(pool2.map(collect, extra))

    with candidates_lock:
        all_candidates = list(candidates)
    # 先按原有相关度+无损加分排序，最多实测 8 个候选。同一 URL 只测一次。
    all_candidates.sort(key=lambda c: (-(c[0] + (0.15 if c[2].get('lossless') else 0.0)), c[1]))
    shortlist, seen_urls = [], set()
    for raw_score, order, cand, source in all_candidates:
        if len(shortlist) >= 8:
            break
        url = str(cand.get('url') or '')
        if not url or url in seen_urls:
            continue
        if raw_score + (0.15 if cand.get('lossless') else 0.0) < 0.55:
            continue
        if quality in ('lossless', 'hires') and not cand.get('lossless'):
            continue
        seen_urls.add(url)
        shortlist.append((raw_score, order, cand, source))

    if shortlist:
        probe_timeout = 6 if fast else 10

        def probe_candidate(entry):
            try:
                probe = sniff_audio(entry[2]['url'], entry[2].get('headers'), timeout=probe_timeout)
            except Exception:
                probe = None
            audioq.apply_track_probe(entry[2], probe)

        with ThreadPoolExecutor(max_workers=min(6, len(shortlist))) as probe_pool:
            list(probe_pool.map(probe_candidate, shortlist))

    ranked = []
    for raw_score, order, cand, source in shortlist:
        if not cand.get('url'):
            continue
        # smart 给「自称无损但探测网络失败」保留原有加分；确认是假无损的 lossless 已被置 false。
        effective = raw_score + (0.15 if cand.get('lossless') else 0.0)
        if effective < 0.55:
            continue
        if not audioq.quality_accepts(cand, quality, final=True):
            continue
        ranked.append((raw_score, order, cand, source, audioq.quality_rank(cand), effective))

    if not ranked:
        if quality in ('lossless', 'hires'):
            base['error'] = audioq.quality_error(quality)
            base['quality_pref'] = quality
        return base

    if quality == 'smart':
        chosen = max(ranked, key=lambda x: (round(x[5], 6), x[4], -x[1]))
    else:
        chosen = max(ranked, key=lambda x: (x[4], round(x[0], 6), -x[1]))
    raw_score, _, picked, picked_source, _, _ = chosen
    merged = {**base, **{k: v for k, v in picked.items() if v not in (None, '', [], {})}}
    merged.update(origin_title=title, origin_artists=artists_text, mid=mid, unresolved=False,
                  # 专辑 mid 要保住：播放页靠它拼高清封面
                  origin_album_mid=base.get('origin_album_mid') or '',
                  matched_by=SOURCE_LABEL.get(picked_source, picked_source),
                  match_score=round(raw_score, 2), quality_pref=quality, id=base['id'])
    audioq.refresh_quality_fields(merged)
    return merged


def _ensure_match_workers():
    '''按需拉起后台匹配线程。线程常驻，队列空了就阻塞等着，
    这样「空闲时慢慢匹配」和「点开某首立刻插队」共用同一批 worker。'''
    global _match_workers
    with _match_lock:
        while _match_workers < MATCH_WORKERS:
            _match_workers += 1
            threading.Thread(target=_match_loop, name=f'match-{_match_workers}', daemon=True).start()


def _match_loop():
    while True:
        prio, _, key, item, fast = _match_queue.get()
        try:
            with _match_lock:
                cached = _match_ready.get(key)
                # 已经有能播的结果就不用再跑（插队那次可能刚好被别处跑完了）
                if cached and cached.get('url'):
                    _match_queued.discard(key)
                    continue
                waiting = _fast_active
            # 用户在等结果：先把带宽让给他，最多等 15s 免得饿死批量
            waited = 0.0
            while waiting and waited < 15:
                time.sleep(0.2)
                waited += 0.2
                with _match_lock:
                    waiting = _fast_active
            try:
                track = _match_one(item, fast=fast)
            except Exception as err:
                track = {'id': uuid.uuid4().hex[:12], 'title': item.get('name') or item.get('title'),
                         'artists': item.get('artists') or '', 'url': None, 'unresolved': True,
                         'lossless': False, 'error': f'{type(err).__name__}: {err}'}
            _finish_match(key, track)
        except Exception as err:
            app.logger.warning('match worker error: %s', err)
        finally:
            _match_queue.task_done()


def _finish_match(key: str, track: dict):
    '''一首匹配完：写结果池、回填所有在等的歌单、按需落盘'''
    global _match_dirty_at
    with _match_lock:
        _match_ready[key] = track
        _match_queued.discard(key)
        jobs = list(_matches.items())
    for _, job in jobs:
        try:
            idx = job['keys'].index(key)
        except ValueError:
            continue
        except Exception:
            continue
        job['results'][idx] = track
        job['dirty'] = True
    # 增量落盘：每 8 秒最多写一次，避免每首一首都重写整个 JSON
    now = time.time()
    if now - _match_dirty_at < 8:
        return
    _match_dirty_at = now
    for token, job in jobs:
        if job.pop('dirty', False):
            try:
                save_match_cache(job['provider'], job['playlist_id'], job)
            except Exception as err:
                app.logger.warning('incremental cache save failed: %s', err)


def _enqueue_match(item: dict, priority: int, fast: bool = False) -> str:
    '''把一首歌塞进队列。

    fast=True 是「用户点了这首，正在等他播」：**不进队列，直接开专属线程**。
    队列里的批量任务动辄跑十几秒，排它后面即使插到队首也要等 worker 空出来。
    用户点的这一首值得单独占一个线程。
    '''
    key = cache_key(item)
    if fast:
        with _match_lock:
            cached = _match_ready.get(key)
            if cached and cached.get('url'):
                return key
            if key in _match_fast_running:
                return key
            if cached is not None:
                _match_ready.pop(key, None)
            _match_fast_running.add(key)
            _match_queued.add(key)
        threading.Thread(target=_run_fast_match, args=(key, item), daemon=True).start()
        return key

    _ensure_match_workers()
    with _match_lock:
        cached = _match_ready.get(key)
        if key in _match_queued or (cached and cached.get('url')):
            return key
        if cached is not None:
            _match_ready.pop(key, None)
        _match_queued.add(key)
    _match_queue.put((priority, next(_match_seq), key, item, False))
    return key


def _run_fast_match(key: str, item: dict):
    '''用户点开的那一首：走主力源 + 硬超时，跑完立刻回填'''
    global _fast_active
    with _match_lock:
        _fast_active += 1
    try:
        with _match_fast_slots:
            track = _match_one(item, fast=True)
    except Exception as err:
        track = {'id': uuid.uuid4().hex[:12], 'title': item.get('name') or item.get('title'),
                 'artists': item.get('artists') or '', 'url': None, 'unresolved': True,
                 'lossless': False, 'error': f'{type(err).__name__}: {err}'}
    finally:
        with _match_lock:
            _match_fast_running.discard(key)
            _fast_active -= 1
    try:
        _finish_match(key, track)
    except Exception as err:
        app.logger.warning('fast match finish failed: %s', err)


@app.get('/api/match/stats')
def match_stats():
    '''匹配队列自检：卡住时用它看是队列没进、worker 没起，还是全被占住'''
    with _match_lock:
        return jsonify({
            'queue_size': _match_queue.qsize(),
            'queued_keys': len(_match_queued),
            'ready_keys': len(_match_ready),
            'workers': _match_workers,
            'workers_alive': sum(1 for t in threading.enumerate() if t.name.startswith('match-')),
            'fast_active': _fast_active,
            'fast_running': len(_match_fast_running),
            'jobs': len(_matches),
        })


@app.post('/api/match/one')
def match_one():
    '''点开某首未匹配的歌时调用：插到队首，等它匹配完。
    body: {title, artists, album?, mid?, origin_album_mid?, fresh?}

    fresh=1 表示「缓存里的链接已经失效了」，丢掉旧结果重新匹配。
    酷我的直链带时效，放几个小时后会 410，播放器撞上就该走这条路。'''
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    artists = (data.get('artists') or '').strip()
    if not title:
        return jsonify({'error': 'missing title'}), 400
    quality = audioq.normalize_quality(data.get('quality'))
    item = {'name': title, 'artists': artists, 'album': data.get('album') or '',
            'id': str(data.get('mid') or ''), 'album_mid': data.get('origin_album_mid') or '',
            '_quality': quality}
    key = cache_key(item)
    if data.get('fresh'):
        with _match_lock:
            _match_ready.pop(key, None)
            _match_queued.discard(key)
        _drop_match_disk(key)
    else:
        with _match_lock:
            cached = _match_ready.get(key)
            queued = key in _match_queued
        if cached and cached.get('url'):
            return jsonify({'state': 'ready', 'key': key, 'track': _prepare_track(cached), 'quality': quality})
    _enqueue_match(item, MATCH_PRIO_USER, fast=True)
    return jsonify({'state': 'pending', 'key': key, 'quality': quality})


@app.get('/api/match/one')
def match_one_status():
    '''轮询单曲匹配结果：只有「能播」才算 ready，失败的也要如实返回'''
    title = (request.args.get('title') or '').strip()
    artists = (request.args.get('artists') or '').strip()
    quality = audioq.normalize_quality(request.args.get('quality'))
    key = cache_key({'name': title, 'artists': artists, '_quality': quality})
    with _match_lock:
        track = _match_ready.get(key)
        queued = key in _match_queued
    if track is not None and track.get('url'):
        return jsonify({'state': 'ready', 'key': key, 'track': _prepare_track(track), 'quality': quality})
    if queued or track is None:
        return jsonify({'state': 'waiting' if queued else 'unknown', 'key': key, 'quality': quality})
    # 匹配完了但没拿到可播链接：如实告诉前端，让它报错而不是一直转圈
    return jsonify({'state': 'ready', 'key': key, 'track': _prepare_track(track), 'quality': quality})


def _prepare_track(track: dict) -> dict:
    '''单曲返回前把流地址补全（结果池里存的是原始匹配结果）'''
    audioq.refresh_quality_fields(track)
    if not track.get('url'):
        return track
    return track


@app.post('/api/playlist/<provider>/<playlist_id>/match')
def playlist_match(provider, playlist_id):
    '''为歌单里的曲目异步匹配免费源；返回 token，前端轮询 /match/result 拿增量结果。
    force=1 时忽略磁盘缓存重新匹配；否则已存盘的命中项直接复用（秒出）。'''
    if provider not in sessionstore.PROVIDERS:
        return jsonify({'error': 'unknown provider'}), 400
    force = (request.args.get('force') or '0') == '1'
    quality = audioq.normalize_quality(request.args.get('quality'))
    try:
        source_items = sessionstore.playlist_tracks(current_uid(), provider, playlist_id)
    except Exception as err:
        return jsonify({'error': f'{type(err).__name__}: {err}'}), 502
    if not source_items:
        return jsonify({'error': '歌单为空或读取失败'}), 404
    # _quality 属于本次匹配请求，不写回平台歌单；它参与缓存键，避免与其它偏好互相污染。
    items = [{**it, '_quality': quality} for it in source_items]
    token = uuid.uuid4().hex[:12]
    # 先把缓存命中的放进去，剩下的交给后台匹配队列
    cached = {} if force else load_match_cache(provider, playlist_id)
    results, todo, keys = {}, [], []
    # force：连内存结果池也清掉，否则 _enqueue_match 看到「已有可播结果」直接跳过，
    # 点了「重新匹配」却什么都没重跑。
    if force:
        with _match_lock:
            for item in items:
                key = cache_key(item)
                _match_ready.pop(key, None)
                _match_queued.discard(key)

    for idx, item in enumerate(items):
        key = cache_key(item)
        keys.append(key)
        hit = cached.get(key)
        # 磁盘缓存里没有，但内存结果池里可能已经被别的歌单匹配过了。
        # 不认这一条的话，_enqueue_match 会直接跳过（它认为已完成），
        # 而任务又没拿到结果 —— 进度就永远停在那里不动。
        if hit is None:
            with _match_lock:
                mem = _match_ready.get(key)
            if mem and mem.get('url'):
                hit = mem
        if hit is not None:
            results[idx] = hit
            with _match_lock:
                _match_ready.setdefault(key, hit)
        else:
            todo.append((idx, item))

    # 只匹配一个窗口内的曲目。冷启动 167 首要跑十几分钟，
    # 用户真正在看的只有屏幕上那几十行——先给他这几十首，滚到底再要下一批。
    limit = max(1, int(request.args.get('limit') or MATCH_WINDOW))
    window_items = todo[:limit]
    rest = len(todo) - len(window_items)

    job = {'provider': provider, 'playlist_id': str(playlist_id), 'items': items, 'keys': keys,
           'results': results, 'started': time.time(), 'total': len(items), 'reused': len(results),
           'window': len(window_items), 'rest': rest, 'queued': {cache_key(it) for _, it in window_items},
           'dirty': False, 'quality': quality}
    _matches[token] = job
    # 只清理「已经跑完」的旧任务，别把还在跑的那批踢掉（否则 token 一失效前端就 404）
    for stale in [k for k, v in _matches.items()
                  if k != token and (v['total'] - len(v['results'])) == 0][:4]:
        _matches.pop(stale, None)
    # 批量匹配用低优先级排队：用户点开哪首，哪首就插到前面
    for idx, item in window_items:
        _enqueue_match(item, MATCH_PRIO_BULK)
    return jsonify({'token': token, 'total': len(items), 'reused': len(results),
                    'todo': len(window_items), 'rest': rest, 'window': len(window_items),
                    'sources': MATCH_SOURCES, 'quality': quality})


@app.post('/api/playlist/match/<token>/more')
def playlist_match_more(token):
    '''滚动到底时再要一批：复用同一个任务，不重新拉歌单。

    重复调用是安全的：已命中、已入队的都会被跳过。'''
    job = _matches.get(token)
    if job is None:
        return jsonify({'error': 'unknown token'}), 404
    limit = max(1, int(request.args.get('limit') or MATCH_WINDOW))
    todo = []
    with _match_lock:
        for idx, item in enumerate(job['items']):
            if idx in job['results']:
                continue
            key = job['keys'][idx]
            if key in job['queued']:
                continue
            if _match_ready.get(key, {}).get('url'):
                # 别的歌单刚匹配好，直接复用
                job['results'][idx] = _match_ready[key]
                continue
            todo.append((idx, item))
    batch = todo[:limit]
    for idx, item in batch:
        job['queued'].add(job['keys'][idx])
        _enqueue_match(item, MATCH_PRIO_BULK)
    job['window'] += len(batch)
    job['rest'] = max(0, len(todo) - len(batch))
    return jsonify({'token': token, 'queued': len(batch), 'rest': job['rest'],
                    'window': job['window'], 'reused': job.get('reused', 0)})


def cache_key(item: dict) -> str:
    '''歌单内一首歌的稳定键（歌名 + 歌手，归一化后）'''
    name = item.get('name') or ''
    base = f"v2::{_norm(name)}::{_norm(item.get('artists') or '')}"
    groups = _version_groups(name)
    key = f"{base}::<{','.join(sorted(groups))}>" if groups else base
    quality = audioq.normalize_quality(item.get('_quality'))
    # smart 保持旧键兼容已有缓存；其它音质偏好各自成池，避免拿低规格缓存充数。
    return key if quality == 'smart' else f'{key}::q={quality}'


def _drop_match_disk(key: str) -> None:
    '''把某个 key 从所有歌单的磁盘缓存里抹掉（直链失效后重新匹配用）'''
    try:
        data = json.loads(MATCH_CACHE.read_text(encoding='utf-8'))
    except Exception:
        return
    changed = False
    for entry in data.values():
        tracks = entry.get('tracks') or {}
        if tracks.pop(key, None) is not None:
            changed = True
    if not changed:
        return
    try:
        MATCH_CACHE.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    except Exception as err:
        app.logger.warning('drop match cache failed: %s', err)


def load_match_cache(provider: str, playlist_id: str) -> dict:
    '''读磁盘缓存；超过 TTL 的条目视为过期（签名链接会失效），但保留其他字段待重配'''
    try:
        data = json.loads(MATCH_CACHE.read_text(encoding='utf-8'))
    except Exception:
        return {}
    entry = data.get(f'{provider}:{playlist_id}') or {}
    if time.time() - (entry.get('saved_at') or 0) > MATCH_TTL_S:
        return {}
    tracks = entry.get('tracks') or {}
    return {k: v for k, v in tracks.items() if v.get('url')}


def load_match_cache_all() -> dict:
    '''不按歌单过滤，把所有缓存条目摊平：发现页用它算「已匹配过多少首」'''
    try:
        data = json.loads(MATCH_CACHE.read_text(encoding='utf-8'))
    except Exception:
        return {}
    out = {}
    now = time.time()
    for playlist_key, entry in data.items():
        if now - (entry.get('saved_at') or 0) > MATCH_TTL_S:
            continue
        for track_key, track in (entry.get('tracks') or {}).items():
            out[f'{playlist_key}::{track_key}'] = track
    return out


def save_match_cache(provider: str, playlist_id: str, job: dict) -> None:
    '''把匹配结果落盘：下次打开歌单直接秒出，失效链接再单独刷新'''
    try:
        with _cache_lock:
            try:
                data = json.loads(MATCH_CACHE.read_text(encoding='utf-8'))
            except Exception:
                data = {}
            key = f'{provider}:{playlist_id}'
            prev = ((data.get(key) or {}).get('tracks')) or {}
            for idx, track in job['results'].items():
                if track.get('url'):
                    prev[cache_key(job['items'][idx])] = track
            data[key] = {'saved_at': int(time.time()), 'tracks': prev}
            tmp = MATCH_CACHE.with_suffix('.tmp')
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
            tmp.replace(MATCH_CACHE)
        app.logger.warning('match cache saved: %s/%s -> %d tracks', provider, playlist_id, len(prev))
    except Exception as err:
        # 落盘失败不能吞掉：这是「下次秒出」的唯一依赖
        app.logger.warning('match cache save FAILED: %s: %s', type(err).__name__, err)


def _match_worker(token: str):
    '''保留给旧调用方的兼容入口：把任务重新排进队列'''
    job = _matches.get(token)
    if job is None:
        return
    for idx, item in enumerate(job['items']):
        if idx not in job['results']:
            _enqueue_match(item, MATCH_PRIO_BULK)


@app.get('/api/playlist/match/<token>')
def playlist_match_result(token):
    job = _matches.get(token)
    if job is None:
        return jsonify({'error': 'unknown token', 'hint': '服务重启过，请重新点一次歌单'}), 404
    done = len(job['results'])
    tracks = [job['results'][i] for i in sorted(job['results'])]
    # 这一批（缓存命中 + 已入队窗口）是否都跑完了
    target = job.get('reused', 0) + job.get('window', job['total'])
    window_done = done >= target
    payload = {'status': 'done' if window_done else 'running',
               'done': done, 'total': job['total'], 'reused': job.get('reused', 0),
               'window': job.get('window', job['total']), 'rest': job.get('rest', 0),
               'matched': sum(1 for t in tracks if not t.get('unresolved')),
               'lossless': sum(1 for t in tracks if t.get('lossless')),
               'hires': sum(1 for t in tracks if t.get('hi_res')),
               'quality': job.get('quality', 'smart'),
               'tracks': tracks, 'elapsed_ms': int((time.time() - job['started']) * 1000)}
    return jsonify(payload), (200 if window_done else 202)


@app.get('/api/playlist/<provider>/<playlist_id>/cached')
def playlist_cached(provider, playlist_id):
    '''只查磁盘缓存，不触发匹配：歌单是否已经匹配过'''
    cached = load_match_cache(provider, playlist_id)
    return jsonify({'provider': provider, 'playlist_id': str(playlist_id), 'cached': len(cached),
                    'lossless': sum(1 for t in cached.values() if t.get('lossless'))})


# ---------------------------------------------------------------- 发现页

# 发现页的热门关键词：命中率高、覆盖华语/欧美/日韩，且这些歌在免费源里基本都有无损
DISCOVER_KEYWORDS = [
    '周杰伦', '林俊杰', '陈奕迅', '邓紫棋', '薛之谦', '李荣浩',
    '毛不易', '汪苏泷', '许嵩', '孙燕姿', '蔡依林', '张杰',
    'Taylor Swift', 'Ed Sheeran', 'Adele', 'Bruno Mars',
    '久石让', '米津玄师', 'BLACKPINK',
]

# 曲风/场景：点一下直接按这个词搜。
# 关键词都是实测能搜出结果的——「华语流行」「粤语经典」这种组合词各源都返回 0 条。
DISCOVER_GENRES = [
    # 深色主题：tint 用同色 14% 透明（叠在深底上是一层薄光），ink 用提亮后的同色系，
    # 浅底时代的 '#fff1f0' 这类会在深色下变成一块块亮斑。
    {'name': '流行', 'keyword': '流行', 'tint': 'rgba(232,104,95,.16)', 'ink': '#ff8f86'},
    {'name': '摇滚', 'keyword': '摇滚', 'tint': 'rgba(138,106,212,.18)', 'ink': '#b39cf0'},
    {'name': '民谣', 'keyword': '民谣', 'tint': 'rgba(255,92,114,.16)', 'ink': '#ff8f9f'},
    {'name': '古风', 'keyword': '古风', 'tint': 'rgba(165,133,79,.18)', 'ink': '#d3b277'},
    {'name': '粤语', 'keyword': '粤语', 'tint': 'rgba(77,143,224,.18)', 'ink': '#7fb3f0'},
    {'name': '日语', 'keyword': '日语', 'tint': 'rgba(221,106,160,.18)', 'ink': '#f090c0'},
    {'name': '英文歌', 'keyword': '英文歌', 'tint': 'rgba(56,168,194,.18)', 'ink': '#6fc9e0'},
    {'name': '纯音乐', 'keyword': '纯音乐', 'tint': 'rgba(160,160,166,.14)', 'ink': '#b9b9c0'},
    {'name': '电子', 'keyword': '电子', 'tint': 'rgba(91,141,239,.18)', 'ink': '#8aafff'},
    {'name': '经典老歌', 'keyword': '经典老歌', 'tint': 'rgba(224,160,44,.18)', 'ink': '#f0bd63'},
    {'name': '钢琴曲', 'keyword': '钢琴曲', 'tint': 'rgba(154,106,212,.18)', 'ink': '#c2a0f0'},
    {'name': '助眠', 'keyword': '助眠', 'tint': 'rgba(79,143,165,.18)', 'ink': '#84bdd0'},
]


# 排行榜：网易云公开榜单 id → 发现页展示的名称
_CHART_IDS = [
    ('3778678', '热歌榜'),
    ('3779629', '新歌榜'),
    ('19723756', '飙升榜'),
]

# 发现页动态数据缓存：外部接口不稳，缓存住别每次都打
_discover_cache = {'at': 0.0, 'data': None}
DISCOVER_CACHE_TTL_S = 600


def _netease_public(path: str, **params):
    '''调网易云公开接口（不需要登录），失败抛异常交给调用方兜底'''
    resp = requests.get('https://music.163.com' + path, params=params,
                        headers=_NETEASE_UA, timeout=8)
    resp.raise_for_status()
    return resp.json() or {}


def _plain_to_track(item: dict, source: str = 'netease') -> dict | None:
    '''
    把「只有平台侧信息」的曲目（榜单、公开歌单）转成前端 Track 结构。

    这些曲目没有直链，所以标成 unresolved：前端点播时走单曲匹配
    （api.matchOne），去免费源找可播版本。
    '''
    title = (item.get('name') or item.get('title') or '').strip()
    if not title:
        return None
    artists = item.get('artists') or item.get('origin_artists') or ''
    duration = item.get('duration') or 0
    try:
        duration = int(duration)
    except Exception:
        duration = 0
    label = {'netease': '网易云', 'qq': 'QQ音乐', 'kuwo': '酷我'}.get(source, source)
    return {
        'id': f"{source[:2]}_{item.get('id') or ''}",
        'title': title,
        'artists': artists or '未知歌手',
        'album': item.get('album') or '',
        'source': source,
        'source_label': label,
        'ext': '',
        'lossless': False,
        'size': '',
        'duration': duration,
        'duration_text': f'{duration // 60}:{duration % 60:02d}',
        'cover': item.get('cover') or '',
        'lrc': [],
        'url': None,
        'headers': {},
        'protocol': 'HTTP',
        'origin_title': title,
        'origin_artists': artists,
        'unresolved': True,
    }


def _chart_track(song: dict) -> dict | None:
    '''网易云榜单曲目 → Track（带封面）'''
    base = auth.netease_song_to_track(song)
    album = song.get('album') or song.get('al') or {}
    if isinstance(album, dict):
        base['cover'] = album.get('picUrl') or ''
    return _plain_to_track(base, 'netease')


def _discover_charts() -> list:
    '''排行榜：每个榜取前 6 首，点开就能听（未匹配的自动去找可播版本）'''
    def one(pair):
        chart_id, fallback_name = pair
        try:
            body = _netease_public('/api/playlist/detail', id=chart_id)
            result = body.get('result') or {}
            raw = (result.get('tracks') or [])[:6]
            tracks = [t for t in (_chart_track(x) for x in raw) if t]
            if not tracks:
                return None
            return {
                'id': chart_id,
                'name': result.get('name') or fallback_name,
                'cover': result.get('coverImgUrl') or '',
                'update_time': result.get('updateTime') or 0,
                'tracks': tracks,
            }
        except Exception:
            return None

    # 3 个榜并行拉，别让首屏等三倍 RTT
    out = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for item in pool.map(one, _CHART_IDS):
            if item:
                out.append(item)
    return out


def _discover_recommend(limit: int = 8) -> list:
    '''推荐歌单：网易云「个性推荐」公开接口，不需要登录'''
    try:
        body = _netease_public('/api/personalized/playlist', limit=limit)
    except Exception:
        return []
    out = []
    for item in body.get('result') or []:
        if not item.get('id'):
            continue
        out.append({
            'provider': 'netease',
            'id': str(item['id']),
            'name': item.get('name') or '歌单',
            'cover': item.get('picUrl') or '',
            'play_count': item.get('playCount') or 0,
            'track_count': item.get('trackCount') or 0,
        })
    return out


# 发现页的歌单分类。网易云的 catlist 接口匿名拿不到，这里用固定清单，
# 都是 /api/playlist/list 实测能返回结果的分类。
PLAYLIST_CATS = ['全部', '华语', '流行', '电子', '古风', '摇滚', '民谣',
                 '轻音乐', '说唱', '爵士', '怀旧', '夜晚']
PLAYLIST_CACHE_TTL_S = 600
_playlist_cache = {}


def _discover_playlists(cat: str = '全部', offset: int = 0, limit: int = 18) -> dict:
    '''按分类翻歌单。

    「全部」第一次用个性推荐（质量高），翻页时退回分类列表接口，
    因为个性推荐接口不支持分页。
    '''
    key = (cat, offset, limit)
    now = time.time()
    hit = _playlist_cache.get(key)
    if hit and now - hit['at'] < PLAYLIST_CACHE_TTL_S:
        return hit['data']

    raw, total, has_more = [], 0, False
    try:
        if cat == '全部' and offset == 0:
            body = _netease_public('/api/personalized/playlist', limit=limit)
            raw = body.get('result') or []
            has_more = True
        else:
            params = {'limit': limit, 'offset': offset, 'order': 'hot', 'total': 'true'}
            if cat != '全部':
                params['cat'] = cat
            body = _netease_public('/api/playlist/list', **params)
            raw = body.get('playlists') or []
            total = int(body.get('total') or 0)
            has_more = bool(body.get('more'))
    except Exception as err:
        app.logger.warning('discover playlists failed: %s', err)

    playlists = []
    for item in raw:
        pid = item.get('id')
        if not pid:
            continue
        playlists.append({
            'provider': 'netease',
            'id': str(pid),
            'name': item.get('name') or '歌单',
            'cover': item.get('picUrl') or item.get('coverImgUrl') or '',
            'play_count': int(item.get('playCount') or 0),
            'track_count': int(item.get('trackCount') or 0),
            'creator': (item.get('creator') or {}).get('nickname') or '',
        })

    data = {'cat': cat, 'offset': offset, 'total': total,
            'has_more': has_more, 'playlists': playlists}
    if playlists:
        _playlist_cache[key] = {'at': now, 'data': data}
        if len(_playlist_cache) > 80:
            _playlist_cache.clear()
    return data


@app.get('/api/discover/playlists')
def discover_playlists():
    cat = (request.args.get('cat') or '全部').strip() or '全部'
    try:
        offset = max(0, int(request.args.get('offset') or 0))
    except (TypeError, ValueError):
        offset = 0
    try:
        limit = min(30, max(1, int(request.args.get('limit') or 18)))
    except (TypeError, ValueError):
        limit = 18
    data = _discover_playlists(cat, offset, limit)
    return jsonify({**data, 'cats': PLAYLIST_CATS})


def _discover_dynamic() -> dict:
    '''带缓存的动态部分；接口挂了就返回空，页面自己降级'''
    now = time.time()
    if _discover_cache['data'] is not None and now - _discover_cache['at'] < DISCOVER_CACHE_TTL_S:
        return _discover_cache['data']
    data = {'charts': _discover_charts(), 'recommend': _discover_recommend()}
    # 全空说明此刻外部接口都不通，别缓存，下次重试
    if data['charts'] or data['recommend']:
        _discover_cache['data'] = data
        _discover_cache['at'] = now
    return data


def _netease_discover_cards(limit: int = 12) -> list:
    '''汽水上游经常只回同一批，用网易云公开分类歌单补足。

    返回的卡片和汽水卡片同构，多一个 provider 字段，App 点开时据此选接口。
    '''
    try:
        offset = random.randrange(0, 12) * limit
        page = _discover_playlists('全部', offset, limit)
    except Exception as err:
        app.logger.warning('netease discover cards failed: %s', err)
        return []
    out = []
    for p in (page.get('playlists') or []):
        pid = str(p.get('id') or '')
        if not pid:
            continue
        count = int(p.get('track_count') or 0)
        creator = str(p.get('creator') or '').strip()
        out.append({
            'id': pid,
            'title': p.get('name') or '网易云歌单',
            'desc': f'{count} 首' + (f' · {creator}' if creator else ''),
            'cover': p.get('cover') or '',
            'type': 'playlist',
            'provider': 'netease',
        })
    return out


def _card_key(card: dict) -> str:
    return f"{card.get('provider') or 'soda'}:{card.get('id') or ''}"


def _soda_pool(refresh: bool = False) -> list:
    '''取一批汽水推荐（默认 12 张）。

    上游一次只给 12 张，而且同一入口短时间内反复请求经常返回同一组。
    这里把首屏和两条 mix 子流攒成一个 30 张左右的池子，按批轮换；
    refresh=True 时重新抓一次上游，有新卡就优先展示新卡。
    '''
    now = time.time()
    with _soda_pool_lock:
        pool = _SODA_POOL
        stale = refresh or not pool['cards'] or now - pool['at'] >= _SODA_POOL_TTL_S
        added = 0
        if stale:
            try:
                fresh = soda.discover()
            except Exception as err:
                app.logger.warning('soda discover failed: %s', err)
                fresh = []
            # 汽水池子还没攒够时补一批网易云歌单，保证「换一批」有真变化
            netease_have = sum(1 for c in pool['cards'] if c.get('provider') == 'netease')
            if netease_have < 72:
                fresh = list(fresh) + _netease_discover_cards(12)
            known = {_card_key(c) for c in pool['cards']}
            for card in fresh:
                cid = _card_key(card)
                if not card.get('id') or cid in known:
                    continue
                known.add(cid)
                pool['cards'].append(card)
                added += 1
            pool['at'] = now
            # 池子太大就只留最新的，旧卡用户多半已经看过
            if len(pool['cards']) > _SODA_POOL_MAX:
                pool['cards'] = pool['cards'][-_SODA_POOL_MAX:]
                pool['cursor'] = 0
            # 不要每次 refresh 都 shuffle：那样随机 12 张会大量重复上一批；
            # 下面按 cursor 轮转，并优先跳过上一批出现过的卡片。

        cards = pool['cards']
        if not cards:
            return []
        start = pool['cursor'] % len(cards)
        ordered = cards[start:] + cards[:start]
        batch = []
        batch_keys = set()
        previous = pool.get('last') or set()
        shown = pool.get('shown') or set()
        reused = False
        # 先拿从未在这个池子里出现过的卡；用户连续点「换一批」不会看到重复。
        for card in ordered:
            key = _card_key(card)
            if key in previous or key in shown or key in batch_keys:
                continue
            batch.append(card)
            batch_keys.add(key)
            if len(batch) >= _SODA_BATCH:
                break
        # 池子快看完了：允许进入下一轮，但至少避开紧挨着的上一批
        if len(batch) < _SODA_BATCH:
            reused = True
            for card in ordered:
                key = _card_key(card)
                if key in previous or key in batch_keys:
                    continue
                batch.append(card)
                batch_keys.add(key)
                if len(batch) >= _SODA_BATCH:
                    break
        # 池子里已经不足两批时，只能从本轮再补满，避免返回空列表
        if len(batch) < _SODA_BATCH:
            for card in ordered:
                key = _card_key(card)
                if key in batch_keys:
                    continue
                batch.append(card)
                batch_keys.add(key)
                if len(batch) >= _SODA_BATCH:
                    break
        pool['last'] = batch_keys
        pool['shown'] = batch_keys if reused else (shown | batch_keys)
        pool['cursor'] = (start + max(1, len(batch))) % len(cards)
        return batch


def _warm_discover():
    '''启动时后台预热一次，第一个打开发现页的人不用等外部接口'''
    try:
        _discover_dynamic()
        _soda_pool()
    except Exception:
        pass


threading.Thread(target=_warm_discover, daemon=True).start()


@app.get('/api/public/playlist')
def public_playlist():
    '''打开无需登录的公开歌单（发现页的推荐歌单用这个）'''
    provider = (request.args.get('provider') or 'netease').strip()
    playlist_id = (request.args.get('id') or '').strip()
    if not playlist_id:
        return jsonify({'error': '缺少歌单 id'}), 400
    # 汽水推荐卡片（radio）：走 beta-luna 的 luna 接口，返回的是标准 Track 结构
    if provider == 'soda':
        try:
            data = soda.radio_tracks(playlist_id, count=30)
        except Exception as err:
            return jsonify({'error': f'读取失败：{err}'}), 502
        tracks = data.get('tracks') or []
        if not tracks:
            return jsonify({'error': '这个推荐没有曲目'}), 404
        return jsonify({'tracks': tracks})

    try:
        items = public_playlist_tracks(provider, playlist_id)
    except Exception as err:
        return jsonify({'error': f'读取失败：{err}'}), 502
    tracks = [t for t in (_plain_to_track(x, provider) for x in items) if t]
    if not tracks:
        return jsonify({'error': '歌单为空'}), 404
    return jsonify({'tracks': tracks})


@app.get('/api/discover')
def discover():
    '''发现页：动态榜单/推荐歌单 + 歌手热度 + 曲风 + 我的歌单 + 音源概况，一次请求拿全'''
    cached = load_match_cache_all()
    hot = []
    for kw in DISCOVER_KEYWORDS[:12]:
        # 已经从缓存里见过的歌手才带统计，没匹配过的不假装有数据
        hits = [t for k, t in cached.items() if kw.lower() in str(t.get('artists', '')).lower()]
        hot.append({
            'keyword': kw,
            'known': len(hits),
            'lossless': sum(1 for t in hits if t.get('lossless')),
        })

    # 已绑定账号的歌单，当作「我的歌单」推荐位
    my_playlists = []
    provider_label = {'wechat': 'QQ音乐', 'qq': 'QQ音乐', 'netease': '网易云', 'bilibili': 'B站'}
    for provider in ('wechat', 'netease', 'bilibili'):
        if not sessionstore.get_session(current_uid(), provider):
            continue
        try:
            for p in sessionstore.list_playlists(current_uid(), provider)[:6]:
                if p.get('error') or not p.get('id'):
                    continue
                my_playlists.append({
                    'provider': 'qq' if provider == 'wechat' else provider,
                    'id': str(p.get('id')),
                    'name': p.get('name') or '歌单',
                    'count': p.get('count') or 0,
                    'cover': p.get('cover') or '',
                    'label': provider_label.get(provider, provider),
                })
        except Exception:
            continue

    dynamic = _discover_dynamic()
    # 汽水推荐：池子每 5 分钟补一次，每次请求轮换下一批；
    # refresh=1 强制补一次并优先展示新抓到的卡（App 的「换一批」）。
    refresh = (request.args.get('refresh') or '').lower() in ('1', 'true', 'yes', 'on')
    soda_cards = _soda_pool(refresh=refresh)

    return jsonify({'soda': soda_cards, 'keywords': hot, 'genres': DISCOVER_GENRES, 'playlists': my_playlists[:12],
                    # 动态部分：排行榜和推荐歌单实时从网易云拉，带 10 分钟缓存
                    'charts': dynamic['charts'], 'recommend': dynamic['recommend'],
                    'sources': DEFAULT_SOURCES, 'extra_sources': EXTRA_SOURCES,
                    # 汽水：有凭证才能搜索，否则只能链接导入
                    'soda_searchable': bool(sessionstore.get_session(current_uid(), 'soda')),
                    'source_labels': SOURCE_LABEL, 'source_latency': SOURCE_LATENCY})


@app.get('/api/lyric')
def lyric():
    '''按需补歌词：搜索结果里大部分源不带歌词，这里按歌名+歌手去网易云补一次'''
    title = (request.args.get('title') or '').strip()
    artists = (request.args.get('artists') or '').strip()
    if not title:
        return jsonify({'error': 'missing title'}), 400
    try:
        lrc = fetch_lyric(title, artists)
    except Exception as err:
        return jsonify({'error': f'{type(err).__name__}: {err}'}), 502
    return jsonify({'title': title, 'artists': artists, 'lrc': parse_lrc(lrc), 'raw': lrc})


# 封面缓存：同一首歌只查一次网易云
_artwork_cache = {}
_artwork_lock = threading.Lock()
# 翻奏/纯音乐/助眠合辑的封面不是原专辑，出现这些词就排除
COVER_SIGNAL = re.compile(
    r'钢琴|纯音乐|轻音乐|八音盒|吉他|尤克里里|助眠|催眠|白噪音|治愈|'
    r'piano|instrumental|cover|karaoke|tribute|lullaby|music box|harp',
    re.I,
)


def fetch_artwork(title: str, artists: str, size: int = 600, album_mid: str = '') -> str:
    '''取高清封面。三条路，按可靠性从高到低：
    1) 歌单里带的 QQ 专辑 mid —— 直接拼 500x500，最准最清晰
    2) 网易云同名同歌手且不是翻唱 —— 可取 600x600
    3) 都不行就返回空，前端退回音源自带的小图
    '''
    if album_mid:
        return f'https://y.gtimg.cn/music/photo_new/T002R500x500M000{album_mid}.jpg'

    key = f'{_norm(title)}::{_norm(artists)}'
    with _artwork_lock:
        if key in _artwork_cache:
            return _artwork_cache[key]
    url = ''
    try:
        resp = requests.get('https://music.163.com/api/search/get',
                            params={'s': f'{title} {artists}'.strip(), 'type': 1, 'limit': 10},
                            headers=_NETEASE_UA, timeout=8)
        songs = ((resp.json() or {}).get('result') or {}).get('songs') or []
        want_title, want_artists = _norm(title), [a.strip() for a in re.split(r'[,/&、]', artists) if a.strip()]

        def rank(song: dict) -> float:
            score = 0.0
            if _norm(song.get('name')) == want_title:
                score += 1.0
            elif want_title and want_title in _norm(song.get('name')):
                score += 0.4
            names = ' '.join(_norm(a.get('name')) for a in (song.get('artists') or []))
            hits = sum(1 for a in want_artists if _norm(a) and _norm(a) in names)
            score += 0.6 * hits / max(1, len(want_artists))
            # 网易云正版常被屏蔽，搜出来一堆钢琴版/翻唱，这些封面不是原专辑，扣分
            album = str((song.get('album') or {}).get('name') or '') + ' ' + str(song.get('name') or '')
            if COVER_SIGNAL.search(album):
                score -= 1.2
            return score

        song = max(songs, key=rank) if songs else None
        # 分数不够说明没找到同一首原曲，宁可用源里的原图也不用错的
        if song and rank(song) >= 1.2:
            detail = requests.get('https://music.163.com/api/song/detail',
                                  params={'ids': f'[{song["id"]}]'}, headers=_NETEASE_UA, timeout=8)
            found = ((detail.json() or {}).get('songs') or [{}])[0]
            pic = (found.get('album') or {}).get('picUrl') or ''
            if pic:
                url = f'{pic}?param={size}y{size}'
    except Exception as err:
        app.logger.info('artwork lookup failed: %s', err)
    with _artwork_lock:
        if len(_artwork_cache) > 500:
            _artwork_cache.clear()
        _artwork_cache[key] = url
    return url


@app.get('/api/artwork')
def artwork():
    '''给沉浸式播放页取高清封面'''
    title = (request.args.get('title') or '').strip()
    artists = (request.args.get('artists') or '').strip()
    if not title:
        return jsonify({'error': 'missing title'}), 400
    size = int(request.args.get('size') or 600)
    album_mid = (request.args.get('album_mid') or '').strip()
    return jsonify({'title': title, 'url': fetch_artwork(title, artists, size, album_mid)})


@app.get('/api/import')
def import_playlist():
    '''导入其他平台的歌单，分两种情况：
    - 汽水：分享页是公开 SSR，能直接解析出**可播放直链**，导进来就能放，不需要匹配
    - 其余平台：只解析成曲目清单（歌名/歌手），播放靠匹配免费源
    '''
    url = (request.args.get('url') or '').strip()
    if not url:
        return jsonify({'error': 'missing url'}), 400
    try:
        safe_remote_url(url)
    except ValueError as err:
        return jsonify({'error': str(err)}), 400

    # 汽水单曲/专辑/歌单分享链接
    if re.search(r'(?:^|\.)(?:qishui|douyin)\.com', url) and 'qishui' in url:
        try:
            return jsonify(soda_import(url))
        except SodaError as err:
            return jsonify({'error': str(err)}), 400
        except Exception as err:
            return jsonify({'error': f'{type(err).__name__}: {err}'}), 502

    provider, playlist_id = detect_playlist(url)
    if not provider:
        return jsonify({'error': '不认识这个歌单链接，目前支持网易云 / QQ音乐 / 酷我 / 汽水分享链接'}), 400
    try:
        if provider in sessionstore.PROVIDERS:
            items = sessionstore.playlist_tracks(current_uid(), provider, playlist_id)
        else:
            items = public_playlist_tracks(provider, playlist_id)
    except Exception as err:
        return jsonify({'error': f'{type(err).__name__}: {err}'}), 502
    if not items:
        return jsonify({'error': '歌单为空或读取失败'}), 404
    return jsonify({'provider': provider, 'playlist_id': playlist_id,
                    'count': len(items), 'tracks': items})


def soda_import(url: str) -> dict:
    '''汽水分享链接 → 带直链的曲目清单'''
    meta = soda.collect(url)
    now = time.time()
    tracks = []
    for item in meta['tracks']:
        dur = int(item.get('duration') or 0)
        tracks.append({
            'id': uuid.uuid4().hex[:12],
            'title': item.get('name') or '未知曲目',
            'artists': item.get('artists') or '',
            'album': item.get('album') or '',
            'source': 'SodaMusicClient',
            'source_label': SOURCE_LABEL.get('SodaMusicClient', '汽水音乐'),
            'ext': item.get('ext') or 'm4a',
            'lossless': False,
            'size': '',
            'duration': dur,
            'duration_text': f'{dur // 60}:{dur % 60:02d}' if dur else '',
            'cover': item.get('cover') or '',
            'lrc': item.get('lyric') or [],
            'url': item.get('url') or None,
            'headers': item.get('headers') or {},
            'protocol': 'HTTP',
            # 分享页直链带时效，记下曲目 id 以便之后重新解析
            'soda_id': item.get('id') or '',
            'origin_title': item.get('name') or '',
            'origin_artists': item.get('artists') or '',
            'unresolved': not bool(item.get('url')),
            'matched_by': '汽水音乐',
            'added_at': int(now),
        })
    playable = sum(1 for t in tracks if t['url'])
    return {'provider': 'soda', 'kind': meta['kind'], 'playlist_id': meta['id'],
            'name': meta['name'], 'cover': meta['cover'],
            'count': len(tracks), 'playable': playable, 'tracks': tracks}


@app.get('/api/search')
def search():
    '''start a search immediately and return its token; the front end polls /api/search/result'''
    keyword = (request.args.get('q') or '').strip()
    if not keyword:
        return jsonify({'error': 'missing q'}), 400
    sources = [s for s in (request.args.get('sources') or '').split(',') if s.strip()]
    more = (request.args.get('more') or '0') == '1'
    quality = audioq.normalize_quality(request.args.get('quality'))
    if not sources:
        sources = DEFAULT_SOURCES + (EXTRA_SOURCES if more else [])
        # 汽水：接口要设备签名，匿名调是空的，只有导入凭证之后才值得放进搜索
        if sessionstore.get_session(current_uid(), 'soda'):
            sources = sources + ['SodaCatalog', 'SodaMusicClient']
    # 只保留认识的源；带 :size 后缀的按冒号前的真实客户端名判断
    sources = [s for s in sources if _split_source(s)[0] in SOURCE_LABEL]
    # 同一个词 5 分钟内再搜：直接回上次的结果，秒出，也少给音源添堵
    ck = _cache_key(keyword, sources, quality)
    with _cache_lock:
        hit = _search_cache.get(ck)
    if hit and time.time() - hit['at'] <= SEARCH_CACHE_TTL_S:
        return _replay_search(keyword, sources, hit['payload'], quality)
    default_timeout = SEARCH_TIMEOUT_MORE_S if (more and len(sources) > len(DEFAULT_SOURCES)) else SEARCH_TIMEOUT_S
    # 每人同时只能跑有限个搜索：一个人狂点会把音源配额吃光，别人就搜不出来了
    if not _take_search_slot(current_uid()):
        return jsonify({'error': 'busy', 'message': '你同时进行的搜索太多了，等前面的结束再试'}), 429
    token, job = create_search(keyword, sources, (request.args.get('probe') or '1') == '1',
                               float(request.args.get('timeout') or default_timeout), current_uid(), quality)
    return jsonify({'token': token, 'sources': job['sources'], 'cached': False, 'quality': quality})


# ---------------------------------------------------------------- 每人限流
# 记录的是「进行中的搜索」时间戳，超过搜索总超时还没回收就自动作废，
# 免得用户关掉页面后名额永远被占着。
_search_slots = {}
_slots_lock = threading.Lock()
MAX_SEARCHES_PER_USER = int(os.environ.get('SHIYIN_MAX_SEARCHES', '2'))
SEARCH_SLOT_TTL_S = max(SEARCH_TIMEOUT_MORE_S, SEARCH_TIMEOUT_S) + 15


def _take_search_slot(uid: str) -> bool:
    now = time.time()
    with _slots_lock:
        alive = [t for t in (_search_slots.get(uid) or []) if now - t < SEARCH_SLOT_TTL_S]
        if len(alive) >= MAX_SEARCHES_PER_USER:
            _search_slots[uid] = alive
            return False
        alive.append(now)
        _search_slots[uid] = alive
        return True


def _release_search_slot(uid: str) -> None:
    with _slots_lock:
        alive = _search_slots.get(uid) or []
        if alive:
            alive.pop(0)
        if alive:
            _search_slots[uid] = alive
        else:
            _search_slots.pop(uid, None)


def _cache_key(keyword: str, sources: list, quality: str = 'smart') -> str:
    return f"{keyword.strip().lower()}|{','.join(sorted(sources))}|q={audioq.normalize_quality(quality)}"


def _replay_search(keyword: str, sources: list, payload: dict, quality: str = 'smart'):
    '''把缓存的结果包装成一个「已完成」任务，前端轮询一次就拿到全部'''
    token = uuid.uuid4().hex[:12]
    job = {'keyword': keyword, 'sources': sources, 'futures': [], 'with_probe': False,
           'deadline': time.time(), 'done': set(sources), 'tracks': list(payload.get('tracks') or []),
           'seen': set(), 'source_ms': {}, 'result': payload, 'started': time.time(),
           'tail': [], 'from_cache': True, 'quality': audioq.normalize_quality(quality)}
    _searches[token] = job
    for stale in [k for k in _searches if k != token][:10]:
        _searches.pop(stale, None)
    return jsonify({'token': token, 'sources': sources, 'cached': True})


def create_search(keyword: str, sources: list, with_probe: bool, timeout_s: float,
                  uid: str = '', quality: str = 'smart') -> tuple:
    token = uuid.uuid4().hex[:12]
    # 先单独跑「最快且产量最高」的那个源，1.2 秒后再放其余源。
    # 5 个源一起上时它们互相抢带宽，首条结果要 3-4 秒；让酷我独占这一秒，
    # 通常 1.5-2 秒就能把第一批结果推给用户，剩下的随后来。
    head = sources[:1]
    tail = sources[1:]
    futures = [(source, _search_pool.submit(search_one, source, keyword, uid)) for source in head]
    job = {'keyword': keyword, 'sources': sources, 'futures': futures, 'with_probe': with_probe,
           'deadline': time.time() + timeout_s, 'done': set(), 'tracks': [], 'seen': set(),
           'source_ms': {}, 'result': None, 'started': time.time(), 'uid': uid,
           'tail': tail, 'tail_at': time.time() + SEARCH_STAGE_DELAY_S,
           'quality': audioq.normalize_quality(quality)}
    _searches[token] = job
    # keep the cache from growing without bound in a long-lived tab
    for stale in [k for k in _searches if k != token][:10]:
        _searches.pop(stale, None)
    if tail:
        threading.Thread(target=_launch_tail, args=(job,), daemon=True).start()
    return token, job


def _launch_tail(job: dict):
    '''等第一源起跑一会儿，再把剩下的源放出去'''
    while job.get('tail'):
        time.sleep(0.15)
        if time.time() >= job['tail_at'] or job['result'] is not None:
            break
        # 第一源已经回来了：没必要再等
        if job['done']:
            break
    for source in job['tail']:
        if source in job['done']:
            continue
        job['futures'].append((source, _search_pool.submit(search_one, source, job['keyword'],
                                                           job.get('uid') or '')))
    job['tail'] = []


def tidy_search_title(track: dict, keyword: str = '') -> None:
    '''清理搜索结果里的脏标题。

    B站给的是视频标题，长这样：
        【循环歌单Hi-Res无损】刮风这天…《晴天》-周杰伦[动态歌词]
        周杰伦-晴天 - 4K修复 周杰伦 - 晴天MV 2160P修复版_哔哩哔哩_bilibili_1178660733
    直接展示没法看，先尽量抽出真正的歌名。
    '''
    title = (track.get('title') or '').strip()
    if not title:
        return
    primary = _norm((re.split(r'\s+', keyword.strip())[0] if keyword.strip() else ''))
    # 标题里有《书名号》且不长，基本就是歌名
    hits = re.findall(r'[《【]([^》】]{2,40})[》】]', title)
    for cand in hits:
        cand = cand.strip()
        # 跳过「循环歌单Hi-Res无损」这种描述性前缀
        if len(cand) <= 20 and not re.search(r'无损|修复|歌单|MV|4K|Hi-?Res', cand, re.I):
            track['title'] = cand
            return
    cleaned = re.sub(r'【[^】]*】|\[[^\]]*\]', ' ', title)
    cleaned = re.sub(r'_[^_]*哔哩哔哩.*$', ' ', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' -_|')
    # 「歌手-歌名」这种写法：优先保留含搜索词的那段，其次才取短的
    if re.search(r'[-–—]', cleaned):
        parts = [p.strip() for p in re.split(r'[-–—]', cleaned) if p.strip()]
        if parts:
            with_kw = [p for p in parts if primary and primary in _norm(p)]
            cleaned = with_kw[0] if with_kw else min(parts, key=len)
    if cleaned and len(cleaned) < len(title):
        track['title'] = cleaned[:60]


# 曲风/场景类查询词。这类搜索靠的是音源自己的排序——歌名里不会有「摇滚」二字，
# 套歌名相关性会把结果全滤光（实测「摇滚」从 13 条变成 0 条）。
GENRE_QUERY_WORDS = {
    '流行', '摇滚', '民谣', '古风', '粤语', '日语', '英语', '英文歌', '纯音乐',
    '电子', '经典老歌', '钢琴曲', '助眠', '轻音乐', '睡前', '古筝', 'acg', '动漫',
    '经典', '华语', '港台', '怀旧', 'ktv', 'dj', '抖音', '儿歌', '爵士', '说唱',
    '国风', '舞曲', '情歌', '伤感', '治愈', '轻快', '悠闲', '摇滚乐', '电音',
}


def is_relevant(track: dict, keyword: str) -> bool:
    '''判断这条结果跟搜索词有没有关系。

    各家音源在搜不到的时候不会返回空，而是塞一堆「相关推荐」回来：
    搜「zzzzqqqq不存在的东西」也能给你 40 多条。所以每条都要过一遍。
    规则：主关键词（第一个词）必须出现在歌名或歌手里；
    反向也算——歌名整个被搜索词包含时放行（「晴天」搜出「晴天 (Live)」）。
    '''
    tokens = [t for t in re.split(r'\s+', (keyword or '').strip()) if t]
    if not tokens:
        return True
    # 曲风/场景词例外：按「摇滚」搜出来的歌，标题当然不会写「摇滚」，
    # 这里相信音源自己的排序，别把结果全过滤光。
    if _norm(keyword) in GENRE_QUERY_WORDS:
        return True
    primary = _norm(tokens[0])
    if len(primary) < 2:
        return True
    title = _norm(track.get('title'))
    artists = _norm(track.get('artists'))
    if primary in title or primary in artists:
        return True
    if title and title in _norm(keyword):
        return True
    return False


def advance_search(job: dict) -> bool:
    '''fold in every source that has finished; returns True when the job is complete'''
    tracks = job['tracks']
    for source, fut in job['futures']:
        if source in job['done'] or not fut.done():
            continue
        job['done'].add(source)
        try:
            _, infos, ms = fut.result()
        except Exception as err:
            app.logger.warning('source failed: %s', err)
            job.setdefault('failed', []).append(source)
            continue
        job['source_ms'][source] = ms
        for info in infos:
            # 目录源给的是成品字典（无 url，等点播时匹配）
            if isinstance(info, dict):
                track = info
                tidy_search_title(track, job['keyword'])
                if not is_relevant(track, job['keyword']):
                    continue
                key = (track['title'].lower(), track['artists'].lower())
                if key in job['seen']:
                    continue
                job['seen'].add(key)
                tracks.append(track)
                continue
            track = to_track(info)
            if not track['url']:
                continue
            # B站/搬运源的标题是视频标题，先洗干净再判断相关性
            tidy_search_title(track, job['keyword'])
            if not is_relevant(track, job['keyword']):
                continue
            key = (track['title'].lower(), track['artists'].lower())
            if key in job['seen']:
                # 同一首歌别的源已经出过了：优先保留能直接播的。
                # 目录源给的条目没有 url，来了可播的就替换掉；
                # 都是可播的话，无损替换有损。
                for i, existing in enumerate(tracks):
                    if (existing['title'].lower(), existing['artists'].lower()) != key:
                        continue
                    if not existing.get('url'):
                        tracks[i] = track
                    elif track['lossless'] and not existing['lossless']:
                        tracks[i] = track
                    break
                continue
            # 有些第三方站不给歌手名：同名的已经有带歌手版本了就不要再塞一条
            if not track['artists'] and any(
                t['title'].lower() == track['title'].lower() and t['artists'] for t in tracks
            ):
                continue
            job['seen'].add(key)
            tracks.append(track)
    # smart 模式已拿到足够多的无损就提前收工；音质优先/仅无损/仅 Hi-Res
    # 要等所有音源回来再实测规格，不能先到先得。
    quality = audioq.normalize_quality(job.get('quality'))
    if quality == 'smart' and sum(1 for t in tracks if t['lossless']) >= SEARCH_EARLY_EXIT_LOSSLESS:
        job['slow_sources'] = [s for s, _ in job['futures'] if s not in job['done']]
        job['early_exit'] = True
        return True
    # 第二波（其余源）还没发出去，就不能算跑完
    if job.get('tail'):
        return time.time() >= job['deadline']
    if len(job['done']) < len(job['futures']) and time.time() < job['deadline']:
        return False
    job['slow_sources'] = [s for s, f in job['futures'] if s not in job['done']]
    return True


def finalize_search(job: dict) -> dict:
    if job['result'] is not None:
        return job['result']
    tracks = job['tracks']
    quality = audioq.normalize_quality(job.get('quality'))
    # 去掉「同名但没有歌手」的冗余项：58听这类第三方站经常不给歌手，
    # 清理标题后会跟正片撞名，留着只是噪音。
    titles_with_artist = {t['title'].lower() for t in tracks if t['artists']}
    tracks = [t for t in tracks if t['artists'] or t['title'].lower() not in titles_with_artist]
    claimed_lossless = [t for t in tracks if t.get('lossless') and t.get('url')]
    if (job.get('with_probe') or quality in ('lossless', 'hires')) and claimed_lossless:
        # 探测真实编码与规格：CDN 常把 FLAC 标成 audio/mpeg，也有扩展名写 flac
        # 实际却是 mp3 的假无损。smart 只探前 16 个控制等待；其它音质模式
        # 会探测所有无损候选，才能公平比较并执行「仅无损/仅 Hi-Res」硬过滤。
        sample = claimed_lossless if quality != 'smart' else claimed_lossless[:16]

        def probe(track: dict):
            try:
                result = sniff_audio(track['url'], track['headers'])
            except Exception:
                return
            audioq.apply_track_probe(track, result)

        if sample:
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(probe, sample))
    for t in tracks:
        audioq.refresh_quality_fields(t)
    if quality in ('lossless', 'hires'):
        tracks = [t for t in tracks if audioq.quality_accepts(t, quality, final=True)]
    tracks.sort(key=lambda t: (-audioq.quality_rank(t), -(t.get('duration') or 0)))
    # 「一条都没有」和「音源集体抽风」要分开告诉用户：
    # 前者是关键词的问题，后者重试一次就好。
    dead = len(job.get('failed') or []) + len(job.get('slow_sources') or [])
    degraded = (not tracks) and dead >= max(2, len(job['futures']) - 1)
    job['result'] = {
        'keyword': job['keyword'],
        'count': len(tracks),
        'lossless_count': sum(1 for t in tracks if t['lossless']),
        'verified_lossless_count': sum(1 for t in tracks if t.get('lossless_verified')),
        'hires_count': sum(1 for t in tracks if t.get('hi_res')),
        'quality': quality,
        'tracks': tracks,
        'degraded': degraded,
        'failed_sources': [SOURCE_LABEL.get(_split_source(s)[0], s) for s in (job.get('failed') or [])]
                          + [SOURCE_LABEL.get(_split_source(s)[0], s) for s in (job.get('slow_sources') or [])],
    }
    # 存一份，同一个词再搜就秒回；也顺带减少对音源的重复请求（容易被限流）
    if tracks:
        with _cache_lock:
            if len(_search_cache) > 60:
                _search_cache.clear()
            _search_cache[_cache_key(job['keyword'], job['sources'], quality)] = {
                'at': time.time(), 'payload': job['result'],
            }
    return job['result']


@app.get('/api/search/result')
def search_result():
    job = _searches.get((request.args.get('token') or '').strip())
    if not job:
        return jsonify({'error': 'unknown search token'}), 404
    # 只认发起人：token 泄露给别人也用不了（顺带挡住瞎猜 token 的探测）
    owner = job.get('uid') or ''
    if owner and owner != current_uid():
        return jsonify({'error': 'unknown search token'}), 404
    finished = advance_search(job)
    if not finished:
        quality = audioq.normalize_quality(job.get('quality'))
        ready = [t for t in job['tracks'] if audioq.quality_accepts(t, quality, final=False)]
        ready.sort(key=lambda t: (-audioq.quality_rank(t), -(t.get('duration') or 0)))
        return jsonify({
            'status': 'running',
            'got': len(ready),
            'lossless_got': sum(1 for t in ready if t['lossless']),
            'quality': quality,
            'pending': [_source_label_of(s) for s, _ in job['futures'] if s not in job['done']],
            'elapsed_ms': int((time.time() - job['started']) * 1000),
            'tracks': ready,
        }), 202
    result = finalize_search(job)
    if not job.get('slot_released'):
        job['slot_released'] = True
        _release_search_slot(owner)
    return jsonify({
        **result,
        'elapsed_ms': int((time.time() - job['started']) * 1000),
        'source_ms': job['source_ms'],
        'slow_sources': job.get('slow_sources', []),
    })


def _proxy_stream(track: dict):
    '''relay the remote audio so the browser never hits the CDN directly (no CORS, no 403)'''
    if not track.get('url'):
        return jsonify({'error': 'track payload required'}), 400
    headers = {**BROWSER_UA, **track.get('headers', {})}
    if request.headers.get('Range'):
        headers['Range'] = request.headers['Range']
    try:
        resp = _safe_fetch(track['url'], headers=headers, stream=True, timeout=30)
    except ValueError as err:
        return jsonify({'error': str(err)}), 400
    except Exception:
        return jsonify({'error': '音频源暂时不可用'}), 502
    passthrough = {k: v for k, v in resp.headers.items()
                   if k.lower() in ('content-length', 'content-range', 'accept-ranges')}
    passthrough.setdefault('accept-ranges', 'bytes')

    # sniff the first chunk so the browser gets a codec it can actually decode; the CDNs happily
    # label FLAC as audio/mpeg, which Chrome then refuses to play
    first_chunk = b''
    chunks = resp.iter_content(chunk_size=64 * 1024)
    for chunk in chunks:
        if chunk:
            first_chunk = chunk
            break
    if first_chunk[:4] == b'fLaC':
        mime = 'audio/flac'
    elif first_chunk[:4] == b'RIFF':
        mime = 'audio/wav'
    elif first_chunk[:3] == b'ID3' or first_chunk[:1] == b'\xff':
        mime = 'audio/mpeg'
    else:
        mime = resp.headers.get('content-type') or 'application/octet-stream'

    def generate():
        try:
            if first_chunk:
                yield first_chunk
            for chunk in chunks:
                if chunk:
                    yield chunk
        finally:
            resp.close()

    return Response(generate(), status=resp.status_code, headers=passthrough, content_type=mime)


@app.route('/api/stream/<track_id>', methods=['GET', 'POST'])
def stream(track_id):
    payload = request.get_json(silent=True) or {}
    if not payload.get('url'):
        # <audio src> can only GET, so the player passes url + headers as query params
        payload = {'url': request.args.get('u') or '', 'headers': {}}
        raw_headers = request.args.get('h')
        if raw_headers:
            try:
                payload['headers'] = json.loads(base64.urlsafe_b64decode(raw_headers.encode()).decode('utf-8'))
            except Exception:
                payload['headers'] = {}
    try:
        safe_remote_url(payload.get('url') or '')
    except ValueError as err:
        return jsonify({'error': str(err)}), 400
    return _proxy_stream(payload)


def _download_dir_for(uid: str) -> Path:
    '''每个账号一个下载目录，避免互相列/读/删。'''
    safe_uid = re.sub(r'[^A-Za-z0-9_]', '_', uid or 'anon')[:48] or 'anon'
    target = DOWNLOAD_DIR / safe_uid
    target.mkdir(parents=True, exist_ok=True)
    return target


def _download_worker(job_id: str, track: dict, uid: str):
    job = _download_jobs[job_id]
    try:
        try:
            safe_remote_url(track.get('url') or '')
        except ValueError as err:
            job['state'] = 'failed'
            job['error'] = str(err)
            return
        safe = re.sub(r'[\\/:*?"<>|]', '_', f"{track.get('title') or 'track'} - {track.get('artists') or ''}")[:120].strip()
        safe = safe.rstrip('. ') or 'track'
        ext = str(track.get('ext') or 'bin').lower().lstrip('.')
        if ext not in DOWNLOAD_EXTS:
            ext = 'bin'
        target_dir = _download_dir_for(uid)
        target = target_dir / f"{safe}.{ext}"
        idx = 1
        while target.exists():
            target = target_dir / f"{safe} ({idx}).{ext}"
            idx += 1
        resp = _safe_fetch(track['url'], headers={**BROWSER_UA, **track.get('headers', {})},
                           stream=True, timeout=60)
        resp.raise_for_status()
        total = int(resp.headers.get('Content-Length') or 0)
        done = 0
        with open(target, 'wb') as fp:
            for chunk in resp.iter_content(chunk_size=256 * 1024):
                if not chunk:
                    continue
                fp.write(chunk)
                done += len(chunk)
                job['done'] = done
                job['total'] = total or done
        job.update(state='done', file=target.name)
    except Exception as err:
        job.update(state='error', error='下载失败，请稍后重试')


@app.post('/api/download')
def download():
    track = request.get_json(silent=True) or {}
    if not track.get('url'):
        return jsonify({'error': 'track payload required'}), 400
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    DOWNLOAD_DIR.mkdir(exist_ok=True)
    job_id = uuid.uuid4().hex[:10]
    _download_jobs[job_id] = {'state': 'running', 'done': 0, 'total': 0, 'file': None, 'uid': uid}
    threading.Thread(target=_download_worker, args=(job_id, track, uid), daemon=True).start()
    return jsonify({'job': job_id})


@app.get('/api/download/<job_id>')
def download_status(job_id):
    job = _download_jobs.get(job_id)
    if not job or job.get('uid') != current_uid():
        return jsonify({'error': 'unknown job'}), 404
    return jsonify({k: v for k, v in job.items() if k != 'uid'})


@app.get('/api/downloads')
def downloads():
    '''下载中心：列出本地已下载的文件'''
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    user_dir = _download_dir_for(uid)
    items = []
    for p in sorted(user_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not p.is_file() or p.name.startswith('.'):
            continue
        stat = p.stat()
        items.append({
            'name': p.name,
            'size': stat.st_size,
            'size_text': f'{stat.st_size / 1048576:.1f} MB' if stat.st_size > 1048576
                         else f'{stat.st_size / 1024:.0f} KB',
            'mtime': int(stat.st_mtime),
            'ext': p.suffix.lstrip('.').lower(),
            # 「歌名 - 歌手.flac」拆开，列表里直接当曲目用
            'title': re.sub(r'\s*\(\d+\)$', '', p.stem),
        })
    total = sum(i['size'] for i in items)
    return jsonify({'dir': '我的下载', 'count': len(items),
                    'total': total, 'total_text': f'{total / 1048576:.1f} MB', 'items': items})


@app.get('/api/downloads/<path:name>')
def download_file(name):
    '''播放/下载本地文件（浏览器直接点开也能存）'''
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    user_dir = _download_dir_for(uid).resolve()
    target = (user_dir / name).resolve()
    # 防目录穿越：必须直接位于当前账号的下载目录
    if target.parent != user_dir or not target.is_file():
        return jsonify({'error': 'not found'}), 404
    as_attachment = (request.args.get('save') or '0') == '1'
    return send_from_directory(user_dir, target.name, as_attachment=as_attachment, conditional=True)


@app.delete('/api/downloads/<path:name>')
def delete_download(name):
    uid = current_uid()
    if not uid:
        return jsonify({'error': '未登录'}), 401
    user_dir = _download_dir_for(uid).resolve()
    target = (user_dir / name).resolve()
    if target.parent != user_dir or not target.is_file():
        return jsonify({'error': 'not found'}), 404
    try:
        target.unlink()
    except Exception as err:
        return jsonify({'error': f'{type(err).__name__}: {err}'}), 500
    return jsonify({'ok': True})


@app.get('/api/cover')
def cover():
    '''cover relay: the image CDNs send referer checks that break a bare <img src>'''
    url = request.args.get('u')
    if not url or not url.startswith('http'):
        return '', 400
    try:
        resp = _safe_fetch(url, headers={'User-Agent': 'Mozilla/5.0', 'Referer': url}, timeout=15)
    except ValueError:
        return '', 400
    except Exception:
        return '', 502
    ctype = (resp.headers.get('content-type') or '').lower()
    if not ctype.startswith('image/'):
        resp.close()
        return '', 415
    try:
        length = int(resp.headers.get('content-length') or 0)
    except ValueError:
        length = 0
    if length > 12 * 1024 * 1024:
        resp.close()
        return '', 413
    data = resp.content
    if len(data) > 12 * 1024 * 1024:
        return '', 413
    return Response(
        data,
        content_type=ctype,
        headers={'Cache-Control': 'public, max-age=86400'},
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    print(f'蜂享音乐 -> http://{args.host}:{args.port}')
    if args.host not in ('127.0.0.1', 'localhost'):
        # 手机要访问就不能只监听本机回环地址，顺便把局域网地址打出来
        import socket

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.connect(('8.8.8.8', 80))
            lan = sock.getsockname()[0]
            sock.close()
            print(f'手机访问 -> http://{lan}:{args.port}')
        except Exception:
            pass
    app.run(host=args.host, port=args.port, threaded=True, debug=False)
