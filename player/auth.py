'''
Function:
    WeChat (微信) login for QQ Music, then QR login for NetEase Cloud Music, plus
    "list my playlists / read playlist tracks" helpers.

    WeChat flow (exactly what y.qq.com's own wx-login does, see the SDK in
    y.qq.com/lib/commercial/h5/music-react-2.3.0.min.js):

        step 1  https://open.weixin.qq.com/connect/oauth2/authorize
                    ?appid=wx2b878669d2ea531c              <- QQ Music's public WeChat appid
                    &redirect_uri=https://y.qq.com/m/login/redirect.html?login_type=2&surl=...
                    &scope=snsapi_userinfo#wechat_redirect
                scanned inside WeChat -> WeChat redirects to
                https://y.qq.com/m/login/redirect.html?login_type=2&code=CODE&surl=SURL

        step 2  POST https://u.y.qq.com/cgi-bin/musicu.fcg
                    {module: music.login.LoginServer, method: Login,
                     param: {strAppid: wx2b878669d2ea531c, code: CODE}}
                -> {openid, wxaccess_token, musicid, ...}

        step 3  the page continues to SURL with ?access_token=..., and QQ Music
                turns that into its own session

    Everything is done through the browser here (no WX API keys needed): QR points at
    step 1, WeChat lands on step 2, and we capture the credential before step 3.
'''
import os
import sys
# musicdl 和依赖库跟着项目走，不写死绝对路径（线上和 Windows 都能跑）
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(_HERE, '..', 'libs'), os.path.join(_HERE, '..', 'musicdl')):
    _p = os.path.normpath(_p)
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import io
import re
import json
import time
import base64
import random
import string
from urllib.parse import quote, urlencode, parse_qs, urlparse

import requests

BROWSER_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36')
WECHAT_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 '
             '(KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.49(0x18003137) NetType/WIFI Language/zh_CN')

QQMUSIC_WX_APPID = 'wx2b878669d2ea531c'
QQMUSIC_WX_REDIRECT = 'https://y.qq.com/m/login/redirect.html?login_type=2'
QQ_LOGIN_SERVER = 'https://u.y.qq.com/cgi-bin/musicu.fcg'
# 微信扫码后回跳到这个地址收尾。部署到公网时用环境变量指到真实域名，
# 否则回调会打到 127.0.0.1（只在开发机上有意义）。
PLAYER_BASE = (os.environ.get('SHIYIN_BASE_URL') or 'http://127.0.0.1:8765').rstrip('/')

NETEASE_STATE = {800: 'expired', 801: 'waiting', 802: 'scanned', 803: 'success',
                 # 8821 是网易云服务端对扫码登录的风控拒绝，跟客户端无关
                 8821: 'blocked'}

# --- 网易云 weapi 加密 ---------------------------------------------------
# 网易云的 weapi 接口要求加密参数：AES-CBC 两层 + RSA。这是公开协议的固定实现。
_NE_MODULUS = ('00e0b509f6259df8642dbc35662901477df22677ec152b5ff68ace615bb7'
               'b725152b3ab17a876aea8a5aa76d2e417629ec4ee341f56135fccf695280'
               '104e0312ecbda92557c93870114af6c9d05c4f7f0c3685b7a46bee255932'
               '575cce10b424d813cfe4875d3e82047b97ddef52741d546b8e289dc6935b'
               '3ece0462db0a22b8e7')
_NE_PUBKEY = '010001'
_NE_NONCE = b'0CoJUm6Qyw8W8jud'
_NE_IV = b'0102030405060708'
_NE_ALPHABET = string.ascii_letters + string.digits
_NE_WEB_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')


def _ne_aes(text: bytes, key: bytes) -> bytes:
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    padder = padding.PKCS7(128).padder()
    data = padder.update(text) + padder.finalize()
    enc = Cipher(algorithms.AES(key), modes.CBC(_NE_IV)).encryptor()
    return base64.b64encode(enc.update(data) + enc.finalize())


def _ne_rsa(secret: bytes) -> str:
    rev = secret[::-1]
    value = int.from_bytes(rev, 'big')
    return format(pow(value, int(_NE_PUBKEY, 16), int(_NE_MODULUS, 16)), 'x').zfill(256)


def netease_weapi(payload: dict, csrf_token: str = '') -> dict:
    '''把 dict 加密成 weapi 需要的 params / encSecKey'''
    secret = ''.join(random.choice(_NE_ALPHABET) for _ in range(16)).encode()
    # 新版网页登录/发码请求都会带 csrf_token 字段；缺了它容易被网易云风控（8821/10004）。
    text = json.dumps({**payload, 'csrf_token': csrf_token}, separators=(',', ':')).encode()
    return {'params': _ne_aes(_ne_aes(text, _NE_NONCE), secret).decode(),
            'encSecKey': _ne_rsa(secret)}


class NeteaseSMSLogin:
    '''手机验证码登录：走网页 weapi，但补齐新版 csrf_token 与正确字段类型。'''

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': _NE_WEB_UA, 'Referer': 'https://music.163.com/',
            'Content-Type': 'application/x-www-form-urlencoded',
        })
        self.phone = None
        self.cookies = {}
        self.user = None

    def _post(self, api_path: str, payload: dict) -> dict:
        csrf = self.session.cookies.get('__csrf', '')
        resp = self.session.post(f'https://music.163.com/weapi{api_path}',
                                 data=netease_weapi(payload, csrf), timeout=15)
        try:
            return resp.json()
        except Exception:
            return {'code': -1, 'message': f'网易云返回了非 JSON（{resp.status_code}）'}

    def send(self, phone: str) -> dict:
        phone = re.sub(r'\D', '', phone or '')
        if len(phone) != 11 or not phone.startswith('1'):
            return {'state': 'failed', 'message': '手机号格式不对，要 11 位大陆号码'}
        self.phone = phone
        data = self._post('/sms/captcha/sent', {'cellphone': phone, 'ctcode': '86'})
        code = data.get('code')
        if code == 200:
            return {'state': 'sent', 'message': '验证码已发送，注意查收短信'}
        msg = data.get('message') or data.get('msg') or f'发送失败（{code}）'
        # 这几种是频率限制，说清楚用户才知道该怎么办
        if '超过限制' in msg or '间隔' in msg:
            return {'state': 'failed', 'message': f'发送太频繁：{msg}，等一会儿再试'}
        return {'state': 'failed', 'message': msg}

    def login(self, phone: str, captcha: str) -> dict:
        phone = re.sub(r'\D', '', phone or '')
        captcha = re.sub(r'\D', '', captcha or '')
        if not phone or not captcha:
            return {'state': 'failed', 'message': '手机号和验证码都要填'}
        data = self._post('/login/cellphone', {
            'phone': phone, 'countrycode': '86', 'captcha': captcha,
            'rememberLogin': True,
        })
        if data.get('code') != 200:
            code = data.get('code')
            msg = data.get('message') or data.get('msg') or f'登录失败（{code}）'
            if code in (10004, 8821) or '安全风险' in msg or '切换其他登录方式' in msg:
                msg = f'{msg}（错误码 {code}）；可稍后再试或改用「Cookie 绑定」'
            return {'state': 'failed', 'message': msg}
        self.cookies = {c.name: c.value for c in self.session.cookies}
        self.user = {'nickname': (data.get('profile') or {}).get('nickname'),
                     'user_id': (data.get('profile') or {}).get('userId')}
        if not self.user.get('nickname'):
            self.user = self._profile() or self.user
        return {'state': 'success', 'message': '登录成功', 'cookies': self.cookies, 'user': self.user}

    def _profile(self) -> dict:
        try:
            r = self.session.get('https://music.163.com/api/nuser/account/get', timeout=15)
            p = (r.json() or {}).get('profile') or {}
            return {'nickname': p.get('nickname'), 'user_id': p.get('userId'), 'avatar': p.get('avatarUrl')}
        except Exception:
            return {}
QQ_STATE = {65: 'expired', 66: 'waiting', 67: 'scanned', 68: 'denied'}


def _data_uri(png: bytes) -> str:
    return 'data:image/png;base64,' + base64.b64encode(png).decode()


# ---------------------------------------------------------------------------
# 微信网站应用扫码（QQ音乐官方内嵌登录组件用的就是这套，不跳转）
# appid 来自 y.qq.com/ryqq/js/common.chunk 里 qrconnect 的构造参数：
#   appid=wx48db31d50e334801  scope=snsapi_login
#   redirect_uri=https://y.qq.com/portal/wx_redirect.html?login_type=2&surl=<页面>
# 流程：qrconnect 出 uuid → connect/qrcode/<uuid> 取二维码 → long.open.weixin 轮询
#       → 成功时回调 URL 里带 code → music.login.LoginServer/Login 换 QQ音乐凭证
# ---------------------------------------------------------------------------
QQMUSIC_WX_SITE_APPID = 'wx48db31d50e334801'
QQMUSIC_WX_SITE_REDIRECT = 'https://y.qq.com/portal/wx_redirect.html?login_type=2'
WX_QRCODE_BASE = 'https://open.weixin.qq.com/connect/qrcode/'
WX_LONGPOLL = 'https://long.open.weixin.qq.com/connect/l/qrconnect'


def _extract_code(text: str) -> str:
    '''微信 long-poll 的成功响应形如：
        window.wx_errcode=405;window.wx_redirecturl='https://y.qq.com/portal/wx_redirect.html?login_type=2&surl=...&code=CODE&state=STATE';window.wx_nickname='xxx';
    code 既可能在 wx_code 变量里，也可能在 wx_redirecturl 里 —— 三种都抓。'''
    for pat in (
        r"wx_code\s*=\s*'([^']+)'",
        r'wx_code\s*=\s*"([^"]+)"',
        r"wx_redirecturl\s*=\s*'[^']*?[?&]code=([0-9A-Za-z_\-]{6,})",
        r'wx_redirecturl\s*=\s*"[^"]*?[?&]code=([0-9A-Za-z_\-]{6,})',
        r"[?&]code=([0-9A-Za-z_\-]{6,})",
    ):
        m = re.search(pat, text)
        if m:
            return m.group(1)
    return ''


class WeChatSiteQRLogin:
    '''QQ音乐网站应用的微信扫码：uuid 握手 + 长轮询，全程不跳出页面'''

    def __init__(self, scope_surl: str = 'https://y.qq.com/'):
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': BROWSER_UA, 'Referer': 'https://y.qq.com/'})
        self.uuid = ''
        self.qr_url = ''
        self.state = 'waiting'
        self.last = ''
        self.scope_url = scope_surl
        self.code = ''
        self.user = None
        self.message = ''
        # 每一次长轮询的原始响应都留档，出错时能直接看微信到底回了什么
        self.trace = []

    def begin(self) -> dict:
        redir = QQMUSIC_WX_SITE_REDIRECT + '&surl=' + quote(self.scope_url, safe='')
        url = 'https://open.weixin.qq.com/connect/qrconnect?' + urlencode({
            'appid': QQMUSIC_WX_SITE_APPID, 'redirect_uri': redir, 'response_type': 'code',
            'scope': 'snsapi_login', 'state': 'STATE'}) + '#wechat_redirect'
        html = self.session.get(url, timeout=20).text
        m = re.search(r'G="([0-9a-zA-Z_\-]{8,})"', html) or re.search(r'uuid=([0-9a-zA-Z_\-]{8,})', html)
        if not m:
            banner = re.search(r'<h4 class="weui_msg_title">(.*?)</h4>', html, re.S)
            raise RuntimeError('qrconnect 失败：' + (banner.group(1).strip() if banner else html[:120]))
        self.uuid = m.group(1)
        self.qr_url = WX_QRCODE_BASE + self.uuid
        return {'provider': 'wechat', 'state': 'waiting', 'uuid': self.uuid,
                'qr': self.qr_url, 'image': self.fetch_qr()}

    def fetch_qr(self) -> str:
        '''微信返回的是 JPEG，直接转 data-uri 交给前端'''
        try:
            resp = self.session.get(self.qr_url, timeout=20)
            mime = 'image/jpeg' if resp.content[:2] == b'\xff\xd8' else 'image/png'
            return f'data:{mime};base64,' + base64.b64encode(resp.content).decode()
        except Exception:
            return ''

    def _poll_once(self) -> str:
        resp = self.session.get(WX_LONGPOLL, params={'uuid': self.uuid, 'last': self.last,
                                                     'f': 'url', '_': str(int(time.time() * 1000))},
                                timeout=35)
        return resp.text or ''

    def _set_last(self, text: str):
        '''微信让前端把上一次响应里的 wx_code / 昵称作为 last 带回去，持续跟踪同一个会话'''
        m = re.search(r"""wx_code\s*=\s*['"]([^'"]*)['"]""", text)
        if m and m.group(1):
            self.last = m.group(1)
            return
        m = re.search(r"""wx_redirecturl\s*=\s*'[^']*?[?&]code=([0-9A-Za-z_\-]+)""", text)
        if m:
            self.last = m.group(1)

    def poll(self) -> dict:
        if not self.uuid:
            return {'provider': 'wechat', 'state': 'expired', 'message': '没有有效 uuid'}
        # 一次调用最多连等到「有状态变化」或 22 秒，避免前端每秒打一次
        deadline = time.time() + 22
        text = ''
        while time.time() < deadline:
            try:
                text = self._poll_once()
            except requests.Timeout:
                continue
            except Exception as err:
                return {'provider': 'wechat', 'state': 'error', 'message': f'{type(err).__name__}: {err}'}
            self.trace.append(text[:300])
            if not text.strip():
                continue
            err_code = re.search(r'wx_errcode=(\d+)', text)
            code = int(err_code.group(1)) if err_code else -1
            if code in (0, 408):
                self._set_last(text)
                continue
            return self._handle(text, code)
        return {'provider': 'wechat', 'state': 'waiting'}

    def _handle(self, text: str, code: int) -> dict:
        if code == 404:
            return {'provider': 'wechat', 'state': 'scanned'}
        if code == 403:
            return {'provider': 'wechat', 'state': 'denied', 'message': '手机端取消了授权'}
        if code == 402:
            return {'provider': 'wechat', 'state': 'expired', 'message': '二维码已过期，请重新生成'}
        if code != 405:
            return {'provider': 'wechat', 'state': 'waiting', 'code': code, 'raw': text[:200]}
        # ---- 405：微信认为授权已完成 ----
        wx_code = _extract_code(text)
        self.code = wx_code
        if not wx_code:
            self.state = 'failed'
            self.message = '405 里没有 wx_code'
            return {'provider': 'wechat', 'state': self.state, 'message': self.message,
                    'trace': self.trace[-3:]}
        cred = wechat_code_to_credential(wx_code)
        token = cred.get('wxaccess_token') or cred.get('access_token')
        if not token:
            self.state = 'failed'
            self.message = '换 token 失败：' + json.dumps(cred, ensure_ascii=False)[:200]
            return {'provider': 'wechat', 'state': self.state, 'message': self.message,
                    'trace': self.trace[-3:]}
        self.state = 'success'
        self.user = {'nickname': cred.get('nick') or cred.get('nickname') or cred.get('openid'),
                     'user_id': cred.get('musicid') or cred.get('str_musicid')}
        return {'provider': 'wechat', 'state': 'success',
                'cookies': credential_to_cookies(cred), 'user': self.user}


# ---------------------------------------------------------------------------
# WeChat -> QQ Music（OAuth 跳转版，保留作备用）
# ---------------------------------------------------------------------------
def wechat_authorize_url(surl: str | None = None) -> str:
    '''the URL to encode in the QR. The user scans it with WeChat (it is a #wechat_redirect page).
    `surl` is where the flow continues afterwards; it is URL-encoded into y.qq.com's redirect.'''
    target = QQMUSIC_WX_REDIRECT
    if surl:
        target += '&surl=' + quote(surl, safe='')
    return ('https://open.weixin.qq.com/connect/oauth2/authorize?appid=' + QQMUSIC_WX_APPID
            + '&redirect_uri=' + quote(target, safe='')
            + '&response_type=code&scope=snsapi_userinfo#wechat_redirect')


def render_qr(text: str) -> str:
    '''any URL -> scannable SVG data-uri (纯标准库，不需要 Pillow；生产 venv 也没有 PIL)'''
    try:
        import qrcode
    except ImportError:
        return ''
    try:
        from qrcode.image.svg import SvgPathImage
        img = qrcode.make(text, image_factory=SvgPathImage)
        buf = io.BytesIO()
        img.save(buf)
        svg = buf.getvalue()
        # SVG 默认只有透明底的黑色码点，放在暗色弹窗里几乎不可扫；显式垫白底。
        svg_open = svg.find(b'<svg')
        svg_gt = svg.find(b'>', svg_open)
        if svg_gt >= 0:
            svg = svg[:svg_gt + 1] + b'<rect width="100%" height="100%" fill="#ffffff"/>' + svg[svg_gt + 1:]
        return 'data:image/svg+xml;base64,' + base64.b64encode(svg).decode()
    except Exception:
        try:
            buf = io.BytesIO()
            qrcode.make(text).save(buf, format='PNG')
            return _data_uri(buf.getvalue())
        except Exception:
            return ''


def wechat_code_to_credential(code: str) -> dict:
    '''step 2: wx code -> QQ Music credential
    严格照 y.qq.com/portal/wx_redirect.html 的做法：
      POST //u.y.qq.com/cgi-bin/musicu.fcg
      Content-Type: application/x-www-form-urlencoded
      body: JSON.stringify({comm:{tmeAppID:"qqmusic",tmeLoginType:"1",platform:"yqq",ct:24,cv:0,g_tk:...},
                            req:{module:"music.login.LoginServer",method:"Login",
                                 param:{strAppid:"wx48db31d50e334801",code:<code>}}})
    少了 platform/ct/cv 这三个字段，服务器会给回空凭证。'''
    s = requests.Session()
    s.headers.update({'User-Agent': BROWSER_UA, 'Referer': 'https://y.qq.com/',
                      'Origin': 'https://y.qq.com', 'Content-Type': 'application/x-www-form-urlencoded'})
    body = {
        'comm': {'tmeAppID': 'qqmusic', 'tmeLoginType': '1', 'platform': 'yqq',
                 'ct': 24, 'cv': 0, 'g_tk': 5381},
        'req': {'module': 'music.login.LoginServer', 'method': 'Login',
                'param': {'strAppid': QQMUSIC_WX_SITE_APPID, 'code': code}},
    }
    r = s.post(QQ_LOGIN_SERVER, data=json.dumps(body, ensure_ascii=False, separators=(',', ':')),
               timeout=25)
    payload = r.json() if r.text.strip().startswith('{') else {}
    return (payload.get('req') or {}).get('data') or {}


def credential_to_cookies(cred: dict) -> dict:
    '''翻成 QQ音乐客户端认的键名（musicdl 的 Credential.fromcookiesdict 会读这些）'''
    mapping = {
        'openid': cred.get('openid'),
        'access_token': cred.get('access_token') or cred.get('wxaccess_token'),
        'refresh_token': cred.get('refresh_token'),
        'expired_at': cred.get('expired_at'),
        'unionid': cred.get('unionid'),
        'musicid': cred.get('str_musicid') or cred.get('musicid'),
        'musickey': cred.get('musickey'),
        'refresh_key': cred.get('refresh_key'),
        'encryptUin': cred.get('encryptUin'),
        'loginType': cred.get('loginType') or cred.get('login_type') or 2,
        'nick': cred.get('nick'),
        'qqmusic_key': cred.get('musickey'),        # 网页端歌单接口要的键名
        'uin': cred.get('str_musicid') or cred.get('musicid'),
    }
    return {k: str(v) for k, v in mapping.items() if v not in (None, '', 0)}


class QQMusicWeChatLogin:
    '''一次微信登录尝试：出码 -> 浏览器完成 OAuth -> 把 credential 收进来'''

    def __init__(self, surl: str | None = None):
        self.state = 'waiting'
        self.url = wechat_authorize_url(surl)
        self.created = time.time()
        self.credential = None
        self.cookies = {}
        self.user = None
        self.message = ''

    def qr(self) -> dict:
        return {'provider': 'wechat', 'state': self.state, 'qr': self.url, 'image': render_qr(self.url),
                'message': '用微信扫码。微信只允许回调 y.qq.com，所以会先落到 QQ音乐的登录中转页，'
                           '如果你把中转页跳回 http://127.0.0.1:8765/wechat-callback?code=... 就自动完成绑定。'}

    def accept_code(self, code: str) -> dict:
        '''浏览器把微信回的 code 带回来时调用（我们替 y.qq.com 做第 2 步，token 不落到 URL）'''
        if not code:
            self.state = 'failed'
            self.message = '回调里没有 code（微信授权失败或用户取消）'
            return self.result()
        cred = wechat_code_to_credential(code)
        token = cred.get('wxaccess_token') or cred.get('access_token')
        if not token:
            self.state = 'failed'
            self.message = '换取 token 失败：' + json.dumps(cred, ensure_ascii=False)[:180]
            return self.result()
        self.credential = cred
        self.cookies = credential_to_cookies(cred)
        self.state = 'success'
        self.user = {'nickname': cred.get('nickname') or cred.get('openid'),
                     'user_id': cred.get('musicid') or cred.get('str_musicid')}
        self.message = 'ok'
        return self.result()

    def accept_credential(self, payload: dict) -> dict:
        '''浏览器（中转页）已经把 credential 拿到时直接收下，避免二次消耗 code'''
        token = payload.get('wxaccess_token') or payload.get('access_token') or payload.get('musickey')
        if not token:
            self.message = '中转账号里没有可用凭证'
            return self.result()
        self.credential = payload
        self.cookies = credential_to_cookies(payload)
        self.state = 'success'
        self.user = {'nickname': payload.get('nickname') or payload.get('openid'),
                     'user_id': payload.get('musicid') or payload.get('str_musicid')}
        self.message = 'ok'
        return self.result()

    def result(self) -> dict:
        return {'provider': 'wechat', 'state': self.state, 'message': self.message,
                'cookies': self.cookies if self.state == 'success' else {}, 'user': self.user}


# ---------------------------------------------------------------------------
# NetEase QR
# ---------------------------------------------------------------------------
class NeteaseQRLogin:
    '''网易云扫码登录：新版官方 Web 扫码协议（weapi + chainId），避免旧接口的 8821 风控。'''

    UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 '
          '(KHTML, like Gecko) NeteaseMusicDesktop/2.3.17.1034')

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': self.UA, 'Referer': 'https://music.163.com/',
            'Origin': 'https://music.163.com', 'Accept': '*/*',
            'Accept-Language': 'zh-CN,zh-Hans;q=0.9',
        })
        self.key = None
        self.chain_id = ''
        self.state = 'init'
        self.cookies = {}
        self.user = None
        # 网易云网页端标识 Cookie：缺少这些字段时新版扫码接口会判成异常客户端。
        ts = int(time.time() * 1000)
        nuid = os.urandom(16).hex()
        wnid = ''.join(random.choice(string.ascii_lowercase) for _ in range(6))
        for name, value in (
            ('__remember_me', 'true'), ('_ntes_nuid', nuid),
            ('_ntes_nnid', f'{nuid}%2C{ts}'),
            ('WNMCID', f'{wnid}.{ts}.01.0'), ('WEVNSM', '1.0.0'),
            ('_iuqxldmzr_', '33'), ('ntes_kaola_ad', '1'),
        ):
            self.session.cookies.set(name, value, domain='music.163.com', path='/')

    def qr(self) -> dict:
        resp = self.session.post('https://music.163.com/weapi/login/qrcode/unikey?csrf_token=',
                                 data=netease_weapi({'type': 1, 'noCheckToken': True}), timeout=15)
        data = resp.json() or {}
        self.key = data.get('unikey')
        if not self.key:
            raise RuntimeError(data.get('message') or data.get('msg') or f'网易云未返回扫码 key（{data.get("code")}）')
        self.state = 'waiting'
        self.chain_id = f'v1_unknown-{random.randint(100000, 999999)}_web_login_{int(time.time() * 1000)}'
        url = (f'https://music.163.com/st/platform/scanlogin?codekey={self.key}'
               f'&chainId={self.chain_id}&hdw_device=web&hdw_appid=web&hitExp=1')
        return {'provider': 'netease', 'state': self.state, 'qr': url, 'image': render_qr(url)}

    def poll(self) -> dict:
        if not self.key:
            return {'provider': 'netease', 'state': 'expired', 'message': 'no key'}
        resp = self.session.post('https://music.163.com/weapi/login/qrcode/client/login?csrf_token=',
                                 data=netease_weapi({'key': self.key, 'type': 1,
                                                     'noCheckToken': True, 'chainId': self.chain_id}),
                                 headers={'X-Login-Chain-Id': self.chain_id, 'X-Loginmethod': 'QrCode'},
                                 timeout=15)
        data = resp.json() or {}
        code = data.get('code')
        self.state = NETEASE_STATE.get(code, 'unknown')
        if self.state == 'success':
            self.cookies = {c.name: c.value for c in self.session.cookies}
            self.user = self._profile() or {
                'nickname': data.get('nickname') or '', 'user_id': data.get('userId') or ''}
        out = {'provider': 'netease', 'state': self.state, 'code': code,
               'cookies': self.cookies if self.state == 'success' else {}, 'user': self.user}
        # 8821：网易云服务端风控，扫码这条路走不通，必须明确告诉用户换方式
        if code == 8821:
            out['message'] = '网易云拒绝了这次扫码授权（8821 风控），请重新出码；如持续失败可稍后再试或改用 Cookie 绑定'
        elif self.state == 'unknown':
            out['message'] = data.get('message') or f'网易云返回了未知状态（{code}）'
        return out

    def _profile(self) -> dict:
        try:
            r = self.session.get('https://music.163.com/api/nuser/account/get', timeout=15)
            p = (r.json() or {}).get('profile') or {}
            return {'nickname': p.get('nickname'), 'user_id': p.get('userId'), 'avatar': p.get('avatarUrl')}
        except Exception:
            return {}


# ---------------------------------------------------------------------------
# playlists
# ---------------------------------------------------------------------------
def netease_account(cookies: dict) -> dict:
    '''用一份网易云 Cookie 读取账号资料；MUSIC_U 无效时明确失败（供 Cookie 绑定校验）。'''
    s = requests.Session()
    s.headers.update({'User-Agent': BROWSER_UA, 'Referer': 'https://music.163.com/'})
    s.cookies.update(cookies or {})
    try:
        r = s.get('https://music.163.com/api/nuser/account/get', timeout=15)
        data = r.json() or {}
    except Exception as err:
        raise RuntimeError(f'请求网易云失败：{type(err).__name__}') from err
    p = data.get('profile') or {}
    if not p.get('userId'):
        raise ValueError('Cookie 无效或已过期，需要包含有效的 MUSIC_U')
    return {'nickname': p.get('nickname') or '', 'user_id': p.get('userId'),
            'avatar': p.get('avatarUrl') or ''}


def netease_playlists(cookies: dict) -> list:
    if not cookies:
        return []
    s = requests.Session()
    s.headers.update({'User-Agent': BROWSER_UA, 'Referer': 'https://music.163.com/'})
    s.cookies.update(cookies)
    uid = ((s.get('https://music.163.com/api/nuser/account/get', timeout=15).json() or {}).get('profile') or {}).get('userId')
    if not uid:
        # 拿不到 uid 说明 MUSIC_U 失效了，要让用户知道，而不是显示成「没有歌单」
        raise RuntimeError('网易云 cookie 已失效，请重新扫码或用 Cookie 绑定')
    r = s.get('https://music.163.com/api/user/playlist', params={'uid': uid, 'limit': 200, 'offset': 0}, timeout=15)
    return [{'id': str(p.get('id')), 'name': p.get('name'), 'count': p.get('trackCount'),
             'cover': p.get('coverImgUrl'), 'creator': (p.get('creator') or {}).get('nickname')}
            for p in (r.json() or {}).get('playlist') or []]


def netease_song_detail(session, song_ids: list) -> list:
    '''按 id 批量取歌曲详情，保持传入顺序。

    网易云的歌单详情接口只返回前 N 首（实测 /api/v6/playlist/detail 的 tracks 只有 10 首），
    完整的 id 在 playlist.trackIds 里，所以要再补一次批量详情。
    '''
    if not song_ids:
        return []
    out = []
    # v3/song/detail 一次能吃 500 个
    for i in range(0, len(song_ids), 500):
        chunk = song_ids[i:i + 500]
        try:
            r = session.get('https://music.163.com/api/v3/song/detail',
                            params={'c': json.dumps([{'id': sid} for sid in chunk])}, timeout=30)
            out.extend((r.json() or {}).get('songs') or [])
        except Exception:
            continue
    order = {sid: idx for idx, sid in enumerate(song_ids)}
    out.sort(key=lambda so: order.get(so.get('id'), len(song_ids)))
    return out


def netease_song_to_track(song: dict) -> dict:
    '''把网易云的 song 结构转成统一字段（v6 的 tracks 和 v3 的 songs 形状一致）'''
    artists = song.get('ar') or song.get('artists') or []
    album = song.get('al') or song.get('album') or {}
    duration_ms = song.get('dt') or song.get('duration') or 0
    try:
        duration = int(int(duration_ms) / 1000)
    except Exception:
        duration = 0
    return {
        'name': song.get('name') or '',
        'artists': ', '.join(a.get('name') for a in artists if isinstance(a, dict) and a.get('name')),
        'album': album.get('name') if isinstance(album, dict) else '',
        'duration': duration,
        'id': str(song.get('id') or ''),
    }


def netease_playlist_tracks(cookies: dict, playlist_id: str) -> list:
    s = requests.Session()
    s.headers.update({'User-Agent': BROWSER_UA, 'Referer': 'https://music.163.com/'})
    s.cookies.update(cookies or {})
    r = s.get('https://music.163.com/api/v6/playlist/detail', params={'id': playlist_id}, timeout=15)
    detail = ((r.json() or {}).get('playlist') or {})

    tracks = detail.get('tracks') or []
    track_ids = [t.get('id') for t in (detail.get('trackIds') or []) if isinstance(t, dict) and t.get('id')]
    # tracks 被截断时按 trackIds 把剩下的补齐
    if len(track_ids) > len(tracks):
        full = netease_song_detail(s, track_ids)
        if full:
            tracks = full
    return [netease_song_to_track(t) for t in tracks]


def qq_playlists(cookies: dict) -> list:
    if not cookies:
        return []
    s = requests.Session()
    s.headers.update({'User-Agent': BROWSER_UA, 'Referer': 'https://y.qq.com/'})
    s.cookies.update(cookies)
    r = s.get('https://c.y.qq.com/rsc/fcgi-bin/fcg_user_created_diss',
              params={'hostuin': cookies.get('uin', '') or cookies.get('musicid', ''), 'format': 'json',
                      'utf8': '1', 'sin': 0, 'size': 200}, timeout=15)
    # 这个接口不声明 charset，requests 会用 latin-1 解，中文会变乱码
    r.encoding = 'utf-8'
    try:
        data = r.json()
    except Exception:
        data = {}
    out = []
    for p in (data.get('data') or {}).get('disslist') or []:
        name = p.get('dirName') or p.get('diss_name') or ''
        count = p.get('song_cnt') or p.get('songnum') or ''
        if not name:
            continue
        out.append({'id': str(p.get('tid')), 'name': name, 'count': count, 'cover': p.get('coverUrl') or ''})
    return out


def _clean_text(value) -> str:
    '''QQ/酷我的接口会用字符串 "NULL"/"None" 占位，统一清成空串'''
    text = str(value or '').strip()
    return '' if text.upper() in {'NULL', 'NONE', 'NAN', 'UNDEFINED'} else text


def qq_playlist_tracks(cookies: dict, playlist_id: str) -> list:
    s = requests.Session()
    s.headers.update({'User-Agent': BROWSER_UA, 'Referer': f'https://y.qq.com/n/ryqq/playlist/{playlist_id}'})
    s.cookies.update(cookies or {})
    r = s.get('https://c.y.qq.com/qzone/fcg-bin/fcg_ucc_getcdinfo_byids_cp.fcg',
              params={'disstid': str(playlist_id), 'type': '1', 'json': '1', 'utf8': '1', 'onlysong': '0', 'format': 'json'},
              timeout=20)
    r.encoding = 'utf-8'
    try:
        data = r.json()
    except Exception:
        data = {}

    def album_field(t: dict, key: str) -> str:
        '''这个接口返回的是扁平字段 albumname/albummid，不是嵌套的 album 对象；
        老代码读 t['album']['name'] 一直拿到 None，所以专辑列全空。'''
        return _clean_text(t.get(key)) or _clean_text((t.get('album') or {}).get(key.removeprefix('album')))

    return [{'name': _clean_text(t.get('songname') or t.get('name')),
             'artists': ', '.join(x.get('name') for x in (t.get('singer') or []) if x.get('name')),
             'album': album_field(t, 'albumname'),
             # 专辑 mid 能直接拼出高清封面（T002R500x500M000<mid>.jpg），别丢
             'album_mid': album_field(t, 'albummid'),
             'duration': int(t.get('interval') or 0),
             'id': str(t.get('songmid') or t.get('mid')), 'raw': t}
            for t in ((data.get('cdlist') or [{}])[0].get('songlist') or [])]


# ---------------------------------------------------------------------------
# B 站扫码：登录后能读到「收藏夹」，把它当作歌单来用
# 视频标题里通常就是「歌名 / 歌手」，匹配免费音源时按同一套打分逻辑处理
# ---------------------------------------------------------------------------
BILIBILI_STATE = {0: 'success', 86101: 'waiting', 86090: 'scanned', 86038: 'expired'}
BILIBILI_UA = {'User-Agent': BROWSER_UA, 'Referer': 'https://www.bilibili.com/'}


class BilibiliQRLogin:
    '''B站 passport 扫码：先拿 qrcode_key，再轮询，成功后 cookie 直接落在 session 里'''

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(BILIBILI_UA)
        self.key = ''
        self.state = 'init'
        self.cookies = {}
        self.user = None

    def qr(self) -> dict:
        resp = self.session.get('https://passport.bilibili.com/x/passport-login/web/qrcode/generate', timeout=15)
        resp.raise_for_status()
        body = resp.json() or {}
        data = body.get('data') or {}
        self.key = data.get('qrcode_key') or ''
        if not self.key:
            raise RuntimeError(f'生成二维码失败: {body.get("message") or body}')
        self.state = 'waiting'
        # url 已经是一条可直接扫码的链接，前端统一按文本渲染二维码
        return {'provider': 'bilibili', 'state': self.state, 'qr': data.get('url') or '',
                'image': render_qr(data.get('url') or '')}

    def poll(self) -> dict:
        if not self.key:
            return {'provider': 'bilibili', 'state': 'expired', 'message': '没有二维码'}
        resp = self.session.get('https://passport.bilibili.com/x/passport-login/web/qrcode/poll',
                                params={'qrcode_key': self.key, 'source': 'main-fe-header'}, timeout=15)
        data = (resp.json() or {}).get('data') or {}
        code = data.get('code')
        if code is None:
            return {'provider': 'bilibili', 'state': 'waiting', 'cookies': {}, 'user': None}
        self.state = BILIBILI_STATE.get(code, 'waiting')
        if self.state == 'success':
            self.cookies = {c.name: c.value for c in self.session.cookies}
            self.user = self._profile()
        return {'provider': 'bilibili', 'state': self.state, 'code': code,
                'message': data.get('message'),
                'cookies': self.cookies if self.state == 'success' else {}, 'user': self.user}

    def _profile(self) -> dict:
        try:
            r = self.session.get('https://api.bilibili.com/x/web-interface/nav', timeout=15)
            body = r.json() or {}
            data = body.get('data') or {}
            return {'nickname': data.get('uname'), 'user_id': data.get('mid'),
                    'avatar': data.get('face')} if data.get('isLogin') else {}
        except Exception:
            return {}


def bilibili_playlists(cookies: dict) -> list:
    '''B站的「收藏夹」当歌单用'''
    if not cookies:
        return []
    s = requests.Session()
    s.headers.update(BILIBILI_UA)
    s.cookies.update(cookies)
    nav = (s.get('https://api.bilibili.com/x/web-interface/nav', timeout=15).json() or {}).get('data') or {}
    mid = nav.get('mid')
    if not mid:
        return []
    r = s.get('https://api.bilibili.com/x/v3/fav/folder/created/list-all',
              params={'up_mid': mid, 'jsonp': 'jsonp'}, timeout=15)
    folders = ((r.json() or {}).get('data') or {})
    # 接口在不同版本里返回 list 或 直接数组
    items = folders.get('list') if isinstance(folders, dict) else folders
    out = []
    for f in items or []:
        out.append({'id': str(f.get('id')), 'name': f.get('title'),
                    'count': f.get('media_count'), 'cover': f.get('cover') or ''})
    return out


def bilibili_playlist_tracks(cookies: dict, playlist_id: str) -> list:
    '''读收藏夹里的视频，把标题按「歌名 - 歌手」的常见写法拆开'''
    s = requests.Session()
    s.headers.update(BILIBILI_UA)
    s.cookies.update(cookies or {})
    out = []
    for page in range(1, 6):
        r = s.get('https://api.bilibili.com/x/v3/fav/resource/list',
                  params={'media_id': playlist_id, 'pn': page, 'ps': 20, 'platform': 'web'}, timeout=20)
        medias = (((r.json() or {}).get('data') or {}).get('medias')) or []
        if not medias:
            break
        for m in medias:
            title = (m.get('title') or '').strip()
            if not title:
                continue
            name, artists = _split_bili_title(title, (m.get('upper') or {}).get('name') or '')
            out.append({'name': name, 'artists': artists, 'album': 'B站收藏夹',
                        'id': str(m.get('id')), 'duration': int(m.get('duration') or 0)})
        if len(medias) < 20:
            break
    return out


def _split_bili_title(title: str, uploader: str) -> tuple:
    '''B站音乐向视频的标题五花八门，这里只做最常见的几种拆法'''
    text = re.sub(r'【[^】]*】|\[[^\]]*\]|（[^）]*）|\([^)]*\)', ' ', title)
    text = re.sub(r'\s*(官方|高清|1080P|4K|MV|歌词|无损|完整版|翻唱|cover|动态歌词|Hi[- ]?Res)\s*', ' ', text, flags=re.I)
    text = re.sub(r'\s+', ' ', text).strip(' -_|')
    for sep in (' - ', ' – ', ' — ', '－'):
        if sep in text:
            left, right = text.split(sep, 1)
            return left.strip(), right.strip()
    # 没有分隔符时，把上传者当歌手（多数音乐搬运号的名字就是歌手名）
    return text, uploader or ''


# ---------------------------------------------------------------------------
# 汽水音乐（抖音音乐版）
# 没有网页版，也没有公开扫码接口；只能从 App 抓凭证。
# 拿到 iid / device_id / X-Helios / X-Medusa 后，这些 luna 接口才可用。
# ---------------------------------------------------------------------------
SODA_API = 'https://api.qishui.com/luna'
SODA_APP_PARAMS = {
    'aid': '386088', 'app_name': 'luna', 'device_platform': 'android', 'os': 'android',
    'version_code': '100198030', 'version_name': '19.8.0', 'channel': 'xiaomi_8478_64',
}


def _soda_session(cookies: dict) -> requests.Session:
    '''用导入的凭证拼一个带签名的汽水会话'''
    s = requests.Session()
    jar = cookies.get('cookies') if isinstance(cookies.get('cookies'), dict) else {}
    s.cookies.update(jar or {})
    s.headers.update({
        'User-Agent': 'LunaPC/3.4.0(388267242)',
        'Content-Type': 'application/json; charset=utf-8',
        'X-Luna-Background-Type': 'foreground',
        'X-Luna-Is-Background-Req': '0',
        'X-Luna-Is-Local-User': '1',
        'Accept-Encoding': 'gzip, deflate',
    })
    if cookies.get('x_helios'):
        s.headers['X-Helios'] = cookies['x_helios']
    if cookies.get('x_medusa'):
        s.headers['X-Medusa'] = cookies['x_medusa']
    return s


def _soda_params(cookies: dict, extra: dict | None = None) -> dict:
    params = dict(SODA_APP_PARAMS)
    params['iid'] = cookies.get('iid') or ''
    params['device_id'] = cookies.get('device_id') or ''
    params.update(extra or {})
    return params


def soda_playlists(cookies: dict) -> list:
    '''读汽水的「我的歌单」。没有凭证时接口只会返回空，所以先做前置判断'''
    if not cookies or not cookies.get('x_helios'):
        return [{'error': '缺少 X-Helios 签名，汽水接口会返回空；请重新从 App 抓取完整凭证'}]
    s = _soda_session(cookies)
    r = s.get(f'{SODA_API}/user/playlist', params=_soda_params(cookies, {'cursor': 0, 'count': 50}), timeout=15)
    if r.status_code != 200 or not r.text.strip():
        return [{'error': f'汽水接口返回 {r.status_code}，内容为空（签名可能已过期）'}]
    data = r.json() or {}
    groups = (data.get('data') or {}).get('playlists') or data.get('playlists') or []
    out = []
    for p in groups:
        out.append({'id': str(p.get('id') or p.get('playlist_id') or ''),
                    'name': p.get('name') or p.get('title') or '汽水歌单',
                    'count': p.get('track_count') or p.get('song_count') or 0,
                    'cover': (p.get('cover') or {}).get('url_list', [''])[0] if isinstance(p.get('cover'), dict) else (p.get('cover') or '')})
    return out or [{'error': '汽水返回的歌单为空'}]


def soda_playlist_tracks(cookies: dict, playlist_id: str) -> list:
    s = _soda_session(cookies)
    r = s.get(f'{SODA_API}/playlist/track',
              params=_soda_params(cookies, {'playlist_id': playlist_id, 'cursor': 0, 'count': 100}), timeout=15)
    if r.status_code != 200 or not r.text.strip():
        return []
    data = r.json() or {}
    tracks = (data.get('data') or {}).get('tracks') or []
    out = []
    for t in tracks:
        entity = (t.get('entity') or {}).get('track') or t.get('track') or t
        name = entity.get('name') or entity.get('title') or ''
        if not name:
            continue
        artists = entity.get('artists') or entity.get('singer') or []
        names = [a.get('name') for a in artists if isinstance(a, dict) and a.get('name')]
        out.append({'name': name, 'artists': '/'.join(names),
                    'album': (entity.get('album') or {}).get('name') if isinstance(entity.get('album'), dict) else '',
                    'id': str(entity.get('id') or '')})
    return out


# ---------------------------------------------------------------------------
# QQ ptlogin QR (kept as an alternative to the WeChat channel)
# ---------------------------------------------------------------------------
class QQMusicQRLogin:
    PTLOGIN_APPID = '716027609'
    PT_3RD_AID = '100497308'

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': BROWSER_UA, 'Referer': 'https://xui.ptlogin2.qq.com/'})
        self.qrsig = ''
        self.ptqrtoken = ''
        self.state = 'init'
        self.cookies = {}
        self.user = None

    @staticmethod
    def _hash33(s: str) -> int:
        e = 0
        for ch in s:
            e += (e << 5) + ord(ch)
        return e & 0x7fffffff

    def qr(self) -> dict:
        params = {'appid': self.PTLOGIN_APPID, 'e': '2', 'l': 'M', 's': '3', 'd': '72', 'v': '4',
                  't': '0.1', 'daid': '383', 'pt_3rd_aid': self.PT_3RD_AID}
        resp = self.session.get('https://ssl.ptlogin2.qq.com/ptqrshow', params=params, timeout=15)
        resp.raise_for_status()
        self.qrsig = self.session.cookies.get('qrsig', '')
        self.ptqrtoken = str(self._hash33(self.qrsig))
        self.state = 'waiting'
        return {'provider': 'qq', 'state': self.state, 'image': _data_uri(resp.content)}

    def poll(self) -> dict:
        '''轮询扫码状态。ptlogin2 有时对本 appid 直接回空 body（还没有头部支持），
        这不应被当成「等待」，否则用户扫完也看不到任何进展'''
        import re
        if not self.qrsig:
            return {'provider': 'qq', 'state': 'expired', 'message': 'no qrsig'}
        params = {'u1': 'https://graph.qq.com/oauth2.0/login_jump', 'ptqrtoken': self.ptqrtoken, 'ptredirect': '0',
                  'h': '1', 't': '1', 'g': '1', 'from_ui': '1', 'ptlang': '2052', 'action': '0-0-0',
                  'js_ua': '{"force_qr_login":1}', 'pt_3rd_aid': self.PT_3RD_AID,
                  'login_sig': self.session.cookies.get('pt_login_sig', '')}
        try:
            text = self.session.get('https://ssl.ptlogin2.qq.com/ptqrlogin', params=params, timeout=15).text
        except Exception as err:
            return {'provider': 'qq', 'state': 'error', 'code': None,
                    'message': f'轮询失败：{type(err).__name__}', 'cookies': {}, 'user': None}
        m = re.search(r"ptuiCB\('(\d+)','\d+','([^']*)'", text)
        code = int(m.group(1)) if m else -1
        if code == 0:
            self.session.get(m.group(2), timeout=15)
            self.cookies = {c.name: c.value for c in self.session.cookies}
            self.state = 'success'
            return {'provider': 'qq', 'state': 'success', 'cookies': self.cookies, 'user': {}}
        if not text.strip():
            # 空响应：说明这个 appid 在 pc 扫码接口上没有被支持，前端会据此提示用户换通道
            self.state = 'unsupported'
            return {'provider': 'qq', 'state': 'unsupported', 'code': code, 'cookies': {}, 'user': None,
                    'message': '这个入口当前拿不到扫码结果（ptlogin 返回空响应）；扫码后可直接点「完成」，'
                               '或在 QQ音乐网页版登录后把地址栏贴给我'}
        if code == 7:
            self.state = 'unsupported'
            return {'provider': 'qq', 'state': 'unsupported', 'code': code, 'cookies': {}, 'user': None,
                    'message': '参数被 ptlogin 拒绝（code 7）'}
        self.state = QQ_STATE.get(code, 'waiting')
        return {'provider': 'qq', 'state': self.state, 'code': code, 'cookies': {}, 'user': None}


if __name__ == '__main__':
    print('wechat authorize url:\n ', wechat_authorize_url())
    print('qr bytes:', len(render_qr(wechat_authorize_url())))
