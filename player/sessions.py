'''
Function:
    Session store + playlist listing for the login flows. Cookies have exactly one owner
    on disk (player/.sessions.json) so the Flask routes can stay thin.

    多用户：每个账号各自绑自己的平台，存储形如

        {"version": 2, "users": {"u_ab12": {"qq": {...}, "netease": {...}}}}

    老的单人格式（顶层直接是 provider）会被自动收进 "__legacy__"，
    并在第一个账号注册时过户给它——升级后自己的登录态不用重扫。
'''
import os
import sys
# musicdl 和依赖库跟着项目走，不写死绝对路径（线上和 Windows 都能跑）
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(_HERE, '..', 'libs'), os.path.join(_HERE, '..', 'musicdl')):
    _p = os.path.normpath(_p)
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import json
import threading
import time
from pathlib import Path

import auth

BASE_DIR = Path(__file__).resolve().parent
STORE = BASE_DIR / '.sessions.json'
LEGACY = '__legacy__'
PROVIDERS = {
    'wechat': '微信（QQ音乐）',
    'qq': 'QQ音乐',
    'netease': '网易云音乐',
    'bilibili': 'B站',
    'soda': '汽水音乐',
}
# 界面上展示「可绑定」的平台；顺序即推荐顺序
# mode: qr = 内置扫码，manual = 只能手动导入凭证
BINDABLE = [
    {'key': 'wechat', 'label': '微信', 'note': '扫码后自动绑定 QQ音乐，歌单直接同步', 'icon': 'wechat', 'mode': 'qr'},
    {'key': 'netease', 'label': '网易云音乐', 'note': '网易云 App 扫码，读取你的歌单', 'icon': 'netease', 'mode': 'qr'},
    {'key': 'bilibili', 'label': 'B站', 'note': 'B站 App 扫码，把收藏夹当歌单', 'icon': 'bilibili', 'mode': 'qr'},
    {'key': 'soda', 'label': '汽水音乐', 'note': '可粘贴歌单链接直接导入；填了凭证才能参与搜索', 'icon': 'soda', 'mode': 'manual'},
    {'key': 'qq', 'label': 'QQ音乐', 'note': 'QQ 扫码（ptlogin 通道不稳定，建议用微信）', 'icon': 'qq', 'mode': 'qr'},
]
_lock = threading.Lock()
# 扫码中的登录对象：按 (用户, 平台) 隔离，否则两个人同时扫码会互相顶掉
_logins = {}


def _read() -> dict:
    try:
        raw = json.loads(STORE.read_text(encoding='utf-8'))
    except Exception:
        raw = {}
    if raw.get('version') == 2:
        raw.setdefault('users', {})
        return raw
    # 老格式：顶层就是 provider → 整体收进 legacy，等第一个账号来认领
    legacy = {k: v for k, v in raw.items() if k in PROVIDERS and isinstance(v, dict)}
    return {'version': 2, 'users': {LEGACY: legacy} if legacy else {}}


def _write(data: dict) -> None:
    tmp = STORE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(STORE)


def _bucket(data: dict, uid: str) -> dict:
    return data['users'].setdefault(uid, {})


def claim_legacy(uid: str) -> int:
    """把升级前的单人登录态过户给某个账号；返回过户了几个平台。"""
    with _lock:
        data = _read()
        legacy = data['users'].pop(LEGACY, None)
        if not legacy:
            return 0
        bucket = _bucket(data, uid)
        for provider, session in legacy.items():
            bucket.setdefault(provider, session)
        _write(data)
        return len(legacy)


def save_session(uid: str, provider: str, cookies: dict, user: dict) -> dict:
    with _lock:
        data = _read()
        bucket = _bucket(data, uid)
        bucket[provider] = {'cookies': cookies, 'user': user, 'saved_at': int(time.time())}
        _write(data)
    return bucket[provider]


def get_session(uid: str, provider: str) -> dict | None:
    return (_read()['users'].get(uid) or {}).get(provider)


def clear_session(uid: str, provider: str) -> None:
    with _lock:
        data = _read()
        bucket = _bucket(data, uid)
        bucket.pop(provider, None)
        _write(data)


def clear_all(uid: str) -> None:
    '''删号用：把这个用户名下所有平台的登录态一起抹掉'''
    with _lock:
        data = _read()
        data['users'].pop(uid, None)
        for key in [k for k in _logins if k[0] == uid]:
            _logins.pop(key, None)
        _write(data)


def all_sessions(uid: str) -> dict:
    bucket = _read()['users'].get(uid) or {}
    return {p: {'user': v.get('user') or {}, 'saved_at': v.get('saved_at'),
                'cookie_names': sorted((v.get('cookies') or {}).keys())}
            for p, v in bucket.items()}


def start_login(uid: str, provider: str, surl: str | None = None) -> dict:
    '''fresh login attempt; the object stays in memory so the callback/poll share state'''
    player = f'{auth.PLAYER_BASE}/wechat-callback'
    if provider == 'wechat':
        login = auth.WeChatSiteQRLogin(surl or player)  # 内嵌扫码，不跳转
    elif provider == 'netease':
        login = auth.NeteaseQRLogin()
    elif provider == 'bilibili':
        login = auth.BilibiliQRLogin()
    elif provider == 'qq':
        login = auth.QQMusicQRLogin()
    else:
        raise ValueError(f'unknown provider {provider}')
    _logins[(uid, provider)] = login
    return login.begin() if provider == 'wechat' else login.qr()


def poll_login(uid: str, provider: str) -> dict:
    login = _logins.get((uid, provider))
    if login is None:
        return {'state': 'expired', 'message': 'no active qr code'}
    result = login.poll()
    if result['state'] == 'success' and result.get('cookies'):
        save_session(uid, provider, result['cookies'], result.get('user') or {})
        # 只有微信通道拿到的 credential 才能驱动 QQ音乐；别的平台不能写进 qq 会话
        if provider == 'wechat':
            save_session(uid, 'qq', result['cookies'], result.get('user') or {})
    return result


def netease_sms_send(uid: str, phone: str) -> dict:
    '''发短信验证码。扫码被 8821 挡住时，这是最稳的绑定方式。'''
    login = _logins.get((uid, 'netease'))
    if not isinstance(login, auth.NeteaseSMSLogin):
        login = auth.NeteaseSMSLogin()
        _logins[(uid, 'netease')] = login
    return login.send(phone)


def netease_sms_login(uid: str, phone: str, code: str) -> dict:
    login = _logins.get((uid, 'netease'))
    if not isinstance(login, auth.NeteaseSMSLogin):
        login = auth.NeteaseSMSLogin()
        _logins[(uid, 'netease')] = login
    result = login.login(phone, code)
    if result.get('state') == 'success' and result.get('cookies'):
        save_session(uid, 'netease', result['cookies'], result.get('user') or {})
    return result


def adopt_credential(uid: str, cookies: dict, user: dict) -> dict:
    '''把一份现成的 QQ音乐凭证直接写成 wechat/qq 两条会话（用于手工兜底导入）'''
    save_session(uid, 'wechat', cookies, user)
    save_session(uid, 'qq', cookies, user)
    return all_sessions(uid)


def import_credential(uid: str, provider: str, payload: dict) -> dict:
    '''手动导入凭证：汽水这类没有网页版的平台只能走这条路。

    汽水的接口要字节系设备签名（X-Helios / X-Medusa + iid + device_id），
    这些值只能从 App 里抓。把抓到的整包塞进来即可，字段名宽松匹配。
    '''
    if provider not in PROVIDERS:
        raise ValueError(f'unknown provider {provider}')
    if not isinstance(payload, dict) or not payload:
        raise ValueError('凭证内容为空')

    # 扁平化：允许直接给 cookie 字符串、header 字典或嵌套结构
    flat = {}

    def walk(obj, prefix=''):
        for k, v in (obj.items() if isinstance(obj, dict) else []):
            key = str(k).strip()
            if isinstance(v, dict):
                walk(v, prefix)
            elif isinstance(v, (str, int, float)) and str(v).strip():
                flat[key] = str(v).strip()
                # 带连字符的写法也归一到下划线，方便后面取
                flat.setdefault(key.lower().replace('-', '_'), str(v).strip())

    walk(payload)

    # cookie 字符串拆成字典
    if isinstance(cookies_raw := payload.get('cookies') or payload.get('cookie'), str):
        for part in cookies_raw.split(';'):
            if '=' in part:
                k, v = part.split('=', 1)
                flat[k.strip()] = v.strip()

    if provider == 'netease':
        # 只认 MUSIC_U 即可；__csrf 可选。先向后端验证，再保存，避免假绑定。
        music_u = next((v for k, v in flat.items() if k.upper() == 'MUSIC_U' and v), '')
        if not music_u:
            raise ValueError('没有识别到 MUSIC_U：粘贴包含 MUSIC_U=... 的整段 Cookie，或只粘贴它的值')
        csrf = next((v for k, v in flat.items() if k.upper() == '__CSRF' and v), '')
        cookies = {'MUSIC_U': music_u}
        if csrf:
            cookies['__csrf'] = csrf
        user = auth.netease_account(cookies)
        save_session(uid, provider, cookies, user)
        return {'provider': provider, 'state': 'success', 'user': user,
                'fields': sorted(cookies), 'message': f'已绑定网易云：{user.get("nickname") or "已登录"}'}

    if provider == 'soda':
        needed = {'iid', 'device_id', 'x_helios', 'x_medusa'}
        got = {k for k in needed if flat.get(k)}
        if not got:
            raise ValueError('没识别到汽水凭证：需要 iid / device_id / x_helios / x_medusa 中至少一个')
        cookies = {
            'iid': flat.get('iid', ''),
            'device_id': flat.get('device_id', flat.get('device-id', '')),
            'x_helios': flat.get('x_helios', ''),
            'x_medusa': flat.get('x_medusa', ''),
            'cookies': {k: v for k, v in flat.items() if k.lower() in {'sessionid', 'sessionid_ss', 'sid_tt', 'uid_tt', 'passport_csrf_token', 'odin_tt'}},
        }
        user = {'nickname': flat.get('nickname') or flat.get('screen_name') or '汽水账号',
                'user_id': flat.get('uid') or flat.get('user_id') or ''}
        save_session(uid, provider, cookies, user)
        return {'provider': provider, 'state': 'success', 'user': user,
                'fields': sorted(got), 'message': '凭证已保存'}

    # 其它平台：直接按 cookie 存
    cookies = {k: v for k, v in flat.items() if k.lower() not in {'nickname', 'uid', 'user_id'}}
    user = {'nickname': flat.get('nickname') or '', 'user_id': flat.get('uid') or flat.get('user_id') or ''}
    save_session(uid, provider, cookies, user)
    return {'provider': provider, 'state': 'success', 'user': user,
            'fields': sorted(cookies)[:10], 'message': '凭证已保存'}


def complete_wechat(uid: str, code: str = '', credential: dict | None = None) -> dict:
    '''WeChat 回来后收尾：有 code 就替 y.qq.com 做兑换，有现成 credential 就直接收'''
    login = _logins.get((uid, 'wechat'))
    # 扫码对象只有 poll，不接受回调 code；回调路径换成一个可兑换的登录对象
    if login is None or not hasattr(login, 'accept_code'):
        login = auth.QQMusicWeChatLogin(surl=f'{auth.PLAYER_BASE}/wechat-callback')
        _logins[(uid, 'wechat')] = login
    result = login.accept_credential(credential) if credential else login.accept_code(code)
    if result.get('state') == 'success':
        save_session(uid, 'wechat', login.cookies, login.user or {})
        # 同一套 credential 也能直接驱动 QQ音乐客户端（musicdl 的 Credential 认这些字段）
        save_session(uid, 'qq', login.cookies, login.user or {})
    return result


def list_playlists(uid: str, provider: str) -> list:
    provider = 'qq' if provider == 'wechat' else provider
    cookies = ((get_session(uid, provider) or {}).get('cookies')) or {}
    if not cookies:
        return []
    try:
        if provider == 'netease':
            return auth.netease_playlists(cookies)
        if provider == 'bilibili':
            return auth.bilibili_playlists(cookies)
        if provider == 'soda':
            return auth.soda_playlists(cookies)
        return auth.qq_playlists(cookies)
    except Exception as err:
        return [{'error': f'{type(err).__name__}: {err}'}]


def playlist_tracks(uid: str, provider: str, playlist_id: str) -> list:
    provider = 'qq' if provider == 'wechat' else provider
    cookies = ((get_session(uid, provider) or {}).get('cookies')) or {}
    if provider == 'netease':
        return auth.netease_playlist_tracks(cookies, playlist_id)
    if provider == 'bilibili':
        return auth.bilibili_playlist_tracks(cookies, playlist_id)
    if provider == 'soda':
        return auth.soda_playlist_tracks(cookies, playlist_id)
    return auth.qq_playlist_tracks(cookies, playlist_id)
