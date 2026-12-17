"""跨端歌单。

网页端原来把「我的歌单」存在浏览器 localStorage，换成手机 APP 就看不见了；
原生端更读不到。这里改成按用户存在服务端，两端共用一份。

策略很简单，不做冲突合并：
  - 整个歌单当作一个整体，客户端改动就整份 PUT 上来（last-write-wins）
  - 首次同步时如果服务端为空、本地有数据，就用 bulk 推上来做迁移
  - 删除是硬删除；不做墓碑，删除后另一台设备下次同步会跟着消失

去重不用管：歌单内部曲目由客户端去重，服务端原样保存。
"""
import json
import os
import threading
import time

_LOCK = threading.Lock()
_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.playlists.json')
MAX_PLAYLISTS = 200
MAX_TRACKS = 2000


def _read() -> dict:
    try:
        with open(_FILE, 'r', encoding='utf-8') as fp:
            data = json.load(fp)
        if isinstance(data, dict) and isinstance(data.get('users'), dict):
            return data
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return {'version': 1, 'users': {}}


def _write(data: dict) -> None:
    tmp = _FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, _FILE)
    try:
        os.chmod(_FILE, 0o600)
    except OSError:
        pass


def _clean(raw: dict) -> dict:
    """只保留认识的字段，防止客户端塞进任意结构"""
    tracks = raw.get('tracks')
    if not isinstance(tracks, list):
        tracks = []
    return {
        'id': str(raw.get('id') or ''),
        'name': str(raw.get('name') or '歌单')[:80],
        'createdAt': int(raw.get('createdAt') or time.time() * 1000),
        'updatedAt': int(time.time() * 1000),
        'tracks': [t for t in tracks if isinstance(t, dict)][:MAX_TRACKS],
    }


def list_for(uid: str) -> list:
    """按创建时间倒序（新的在前）"""
    with _LOCK:
        items = list(_read()['users'].get(uid) or [])
    items.sort(key=lambda x: x.get('createdAt') or 0, reverse=True)
    return items


def upsert(uid: str, playlist: dict) -> dict:
    """整份覆盖某个歌单；不存在就插入"""
    entry = _clean(playlist)
    pid = entry['id']
    if not pid:
        raise ValueError('missing id')
    with _LOCK:
        data = _read()
        bucket = data['users'].setdefault(uid, [])
        for i, old in enumerate(bucket):
            if old.get('id') == pid:
                # 保留原来的创建时间，避免每次保存都把它顶到最前
                entry['createdAt'] = old.get('createdAt') or entry['createdAt']
                bucket[i] = entry
                _write(data)
                return entry
        if len(bucket) >= MAX_PLAYLISTS:
            raise ValueError('歌单数量已达上限')
        bucket.insert(0, entry)
        _write(data)
        return entry


def remove(uid: str, pid: str) -> bool:
    with _LOCK:
        data = _read()
        bucket = data['users'].get(uid) or []
        kept = [p for p in bucket if p.get('id') != pid]
        if len(kept) == len(bucket):
            return False
        data['users'][uid] = kept
        _write(data)
        return True


def replace_all(uid: str, items: list) -> list:
    """整包替换：首次从浏览器迁移到服务端时用"""
    clean = [_clean(p) for p in items if isinstance(p, dict) and p.get('id')][:MAX_PLAYLISTS]
    with _LOCK:
        data = _read()
        data['users'][uid] = clean
        _write(data)
    return clean


def clear_all(uid: str) -> None:
    """注销账号时清空"""
    with _LOCK:
        data = _read()
        if uid in data['users']:
            data['users'].pop(uid, None)
            _write(data)

def stats() -> dict:
    """给管理概览用：多少人有歌单、一共多少个"""
    with _LOCK:
        data = _read()
    buckets = data['users']
    return {'users': len(buckets), 'total': sum(len(v or []) for v in buckets.values())}
