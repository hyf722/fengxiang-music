"""用户与登录态。

自建的最小账号体系：注册 / 登录 / 校验，不依赖任何第三方。

为什么要自己写：这个应用要挂到公网给朋友用，每个人绑自己的 QQ/网易云账号，
所以必须区分「谁在请求」。用现成的 OAuth 反而更重（朋友不一定有对应账号），
PBKDF2 + 随机 token 足够。

存储（.users.json）：

    {
      "users": {
        "u_ab12": {"name": "alice", "salt": "...", "hash": "...", "created": 1700000000, "role": "owner"}
      },
      "tokens": {
        "<sha256(token)>": {"uid": "u_ab12", "created": 1700000000, "last": 1700000000}
      },
      "invite": "..."          # 邀请码，可为空（空表示允许自由注册）
    }

token 只存哈希：文件泄露也拿不到能用的凭证。
"""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STORE = BASE_DIR / '.users.json'

PBKDF2_ROUNDS = 200_000
TOKEN_TTL_S = int(os.environ.get('SHIYIN_TOKEN_TTL', str(90 * 24 * 3600)))  # 90 天
_lock = threading.Lock()


def _read() -> dict:
    try:
        data = json.loads(STORE.read_text(encoding='utf-8'))
    except Exception:
        data = {}
    data.setdefault('users', {})
    data.setdefault('tokens', {})
    data.setdefault('invite', '')
    return data


def _write(data: dict) -> None:
    tmp = STORE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(STORE)


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), PBKDF2_ROUNDS).hex()


def _token_key(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _issue_token(data: dict, uid: str) -> str:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    data['tokens'][_token_key(token)] = {'uid': uid, 'created': now, 'last': now}
    # 顺手清掉过期 token，别让文件无限长
    for key, info in list(data['tokens'].items()):
        if now - (info.get('created') or 0) > TOKEN_TTL_S:
            data['tokens'].pop(key, None)
    return token


def user_count() -> int:
    return len(_read()['users'])


def invite_code() -> str:
    """邀请码：环境变量优先，其次是文件里存的值。空字符串表示不限制。"""
    env = (os.environ.get('SHIYIN_INVITE') or '').strip()
    if env:
        return env
    return (_read().get('invite') or '').strip()


def set_invite(code: str) -> None:
    with _lock:
        data = _read()
        data['invite'] = (code or '').strip()
        _write(data)


def register(name: str, password: str, invite: str = '') -> dict:
    """注册并直接返回 token。第一个注册的人自动是 owner。"""
    name = (name or '').strip()
    if len(name) < 2 or len(name) > 24:
        raise ValueError('用户名需要 2-24 个字符')
    if len(password or '') < 6:
        raise ValueError('密码至少 6 位')

    with _lock:
        data = _read()
        first = not data['users']
        need = invite_code()
        if not first and need and not hmac.compare_digest(invite.strip(), need):
            raise ValueError('邀请码不对')
        if any(u.get('name', '').lower() == name.lower() for u in data['users'].values()):
            raise ValueError('这个用户名已经有人用了')

        uid = 'u_' + secrets.token_hex(6)
        salt = secrets.token_hex(16)
        data['users'][uid] = {
            'name': name,
            'salt': salt,
            'hash': _hash_password(password, salt),
            'created': int(time.time()),
            'role': 'owner' if first else 'member',
        }
        token = _issue_token(data, uid)
        _write(data)
    return {'uid': uid, 'name': name, 'token': token, 'role': 'owner' if first else 'member'}


def login(name: str, password: str) -> dict:
    name = (name or '').strip().lower()
    with _lock:
        data = _read()
        found = next((u for u in data['users'].values() if u.get('name', '').lower() == name), None)
        if not found:
            raise ValueError('用户名或密码不对')
        if not hmac.compare_digest(found['hash'], _hash_password(password or '', found['salt'])):
            raise ValueError('用户名或密码不对')
        token = _issue_token(data, _uid_of(data, found))
        _write(data)
    return {'uid': _uid_of(data, found), 'name': found['name'], 'token': token,
            'role': found.get('role') or 'member'}


def _uid_of(data: dict, user: dict) -> str:
    for uid, u in data['users'].items():
        if u is user:
            return uid
    return ''


def resolve(token: str) -> dict | None:
    """token → {uid, name, role}；顺便刷新 last 时间"""
    if not token:
        return None
    key = _token_key(token)
    data = _read()
    info = data['tokens'].get(key)
    if not info:
        return None
    if time.time() - (info.get('created') or 0) > TOKEN_TTL_S:
        with _lock:
            fresh = _read()
            fresh['tokens'].pop(key, None)
            _write(fresh)
        return None
    user = data['users'].get(info['uid'])
    if not user:
        return None
    # 每 10 分钟写一次 last，别为了刷新时间频繁落盘
    if time.time() - (info.get('last') or 0) > 600:
        with _lock:
            fresh = _read()
            if key in fresh['tokens']:
                fresh['tokens'][key]['last'] = int(time.time())
                _write(fresh)
    return {'uid': info['uid'], 'name': user.get('name') or '', 'role': user.get('role') or 'member'}


def logout(token: str) -> None:
    if not token:
        return
    key = _token_key(token)
    with _lock:
        data = _read()
        data['tokens'].pop(key, None)
        _write(data)


def list_users() -> list:
    data = _read()
    owners = [uid for uid, u in data['users'].items() if (u.get('role') or '') == 'owner']
    out = []
    for uid, u in data['users'].items():
        # 最后活跃时间：该用户 token 里最新的一次签发
        last = 0
        for info in data['tokens'].values():
            if info.get('uid') == uid and (info.get('created') or 0) > last:
                last = info.get('created') or 0
        out.append({'uid': uid, 'name': u.get('name'), 'role': u.get('role') or 'member',
                    'created': u.get('created'), 'last_seen': last,
                    'is_self_owner': uid in owners and len(owners) == 1})
    return sorted(out, key=lambda x: x.get('created') or 0)


def change_password(uid: str, old_password: str, new_password: str) -> None:
    '''用户自己改密码：必须验证旧密码，改完其他设备全部下线'''
    new_password = (new_password or '').strip()
    if len(new_password) < 6:
        raise ValueError('新密码至少 6 位')
    with _lock:
        data = _read()
        user = data['users'].get(uid)
        if not user:
            raise ValueError('用户不存在')
        if not hmac.compare_digest(user.get('hash', ''),
                                   _hash_password(old_password or '', user.get('salt', ''))):
            raise ValueError('原密码不正确')
        salt = secrets.token_hex(16)
        user['salt'] = salt
        user['hash'] = _hash_password(new_password, salt)
        for key, info in list(data['tokens'].items()):
            if info.get('uid') == uid:
                data['tokens'].pop(key, None)
        _write(data)


def revoke_tokens(uid: str) -> None:
    '''踢下线：作废该用户所有 token，密码不变'''
    with _lock:
        data = _read()
        for key, info in list(data['tokens'].items()):
            if info.get('uid') == uid:
                data['tokens'].pop(key, None)
        _write(data)


def set_password(uid: str, password: str) -> None:
    '''
    管理员帮成员重置密码（朋友忘了密码，不用删号重建丢歌单）。
    改完把这个人的所有 token 作废，强制重新登录。
    '''
    password = (password or '').strip()
    if len(password) < 6:
        raise ValueError('密码至少 6 位')
    with _lock:
        data = _read()
        user = data['users'].get(uid)
        if not user:
            raise ValueError('用户不存在')
        salt = user.get('salt') or secrets.token_hex(16)
        user['salt'] = salt
        user['hash'] = _hash_password(password, salt)
        for key, info in list(data['tokens'].items()):
            if info.get('uid') == uid:
                data['tokens'].pop(key, None)
        _write(data)


def drop_user(uid: str) -> None:
    """删账号时把它的 token 一起清掉；如果删的是 owner，把身份转给最早注册的剩余用户"""
    with _lock:
        data = _read()
        gone = data['users'].pop(uid, None)
        for key, info in list(data['tokens'].items()):
            if info.get('uid') == uid:
                data['tokens'].pop(key, None)

        # 不能出现「有成员但没有管理员」的状态，否则邀请码就没人能改了
        if (gone or {}).get('role') == 'owner' and data['users']:
            rest = sorted(data['users'].items(), key=lambda kv: kv[1].get('created') or 0)
            if rest:
                rest[0][1]['role'] = 'owner'
        _write(data)


def invite_after_owner_gone() -> str:
    """给外部查询当前是否有管理员"""
    return any(u.get('role') == 'owner' for u in _read()['users'].values())
