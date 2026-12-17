"""收藏（我喜欢的音乐）。

网页端原来存在 localStorage，换设备就没了；原生端更读不到。
改成按用户存在服务端，两端共用一份。

去重键用「歌名::歌手」——链接会过期，但一首歌就是一首歌。
"""
import json
import os
import threading
import time

_LOCK = threading.Lock()
_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.favorites.json')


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


def key_of(track: dict) -> str:
    return f"{track.get('title') or ''}::{track.get('artists') or ''}".lower()


def list_for(uid: str) -> list:
    """按收藏时间倒序（新的在前）"""
    with _LOCK:
        items = (_read()['users'].get(uid) or [])
        return sorted(items, key=lambda x: x.get('_fav_at') or 0, reverse=True)


def add(uid: str, track: dict) -> dict:
    """加收藏；已经存在就只更新歌曲信息，不重复插入"""
    entry = {k: v for k, v in track.items() if not k.startswith('_fav')}
    entry['_fav_at'] = int(time.time())
    k = key_of(entry)
    with _LOCK:
        data = _read()
        bucket = data['users'].setdefault(uid, [])
        for i, old in enumerate(bucket):
            if key_of(old) == k:
                entry['_fav_at'] = old.get('_fav_at') or entry['_fav_at']
                bucket[i] = entry
                break
        else:
            bucket.append(entry)
        _write(data)
    return entry


def remove(uid: str, key: str) -> bool:
    with _LOCK:
        data = _read()
        bucket = data['users'].get(uid) or []
        keep = [x for x in bucket if key_of(x) != key.lower()]
        if len(keep) == len(bucket):
            return False
        data['users'][uid] = keep
        _write(data)
    return True


def has(uid: str, key: str) -> bool:
    return any(key_of(x) == key.lower() for x in list_for(uid))


def clear_all(uid: str) -> None:
    """注销账号时清掉"""
    with _LOCK:
        data = _read()
        data['users'].pop(uid, None)
        _write(data)

def stats() -> dict:
    """给管理概览用：多少人收藏过、一共多少条"""
    with _LOCK:
        data = _read()
    buckets = data['users']
    return {'users': len(buckets), 'total': sum(len(v or []) for v in buckets.values())}
