"""公共歌单：管理员挑好、分发给所有人的歌单。

场景是这样的——汽水的推荐歌单只有 App 里能看，公开网页拿不到列表。
与其去逆向签名，不如让管理员在官方 App 里把喜欢的歌单导进来，
标成「公共」，其他人打开发现页就能一键取一份副本。

存的是完整曲目（含汽水直链），所以取用的人不用再解析一遍。
"""
import json
import os
import threading
import time

_LOCK = threading.Lock()
_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.shared.json')
MAX_PLAYLISTS = 60
MAX_TRACKS = 500


def _read() -> dict:
    try:
        with open(_FILE, 'r', encoding='utf-8') as fp:
            data = json.load(fp)
        if isinstance(data, dict) and isinstance(data.get('playlists'), list):
            return data
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return {'version': 1, 'playlists': []}


def _write(data: dict) -> None:
    tmp = _FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, _FILE)
    try:
        os.chmod(_FILE, 0o600)
    except OSError:
        pass


def _clean(raw: dict, by: str) -> dict:
    tracks = raw.get('tracks') if isinstance(raw.get('tracks'), list) else []
    return {
        'id': str(raw.get('id') or ''),
        'name': str(raw.get('name') or '歌单')[:80],
        'cover': str(raw.get('cover') or '')[:500],
        'trackCount': len(tracks),
        'tracks': [t for t in tracks if isinstance(t, dict)][:MAX_TRACKS],
        'publishedBy': by,
        'publishedAt': int(time.time()),
    }


def list_all() -> list:
    """按发布时间倒序；列表页只需要元信息时客户端自己裁"""
    with _LOCK:
        items = list(_read()['playlists'])
    items.sort(key=lambda x: x.get('publishedAt') or 0, reverse=True)
    return items


def publish(playlist: dict, by: str) -> dict:
    """发布或覆盖同 id 的歌单"""
    entry = _clean(playlist, by)
    if not entry['id']:
        raise ValueError('missing id')
    with _LOCK:
        data = _read()
        bucket = data['playlists']
        for i, old in enumerate(bucket):
            if old.get('id') == entry['id']:
                bucket[i] = entry
                _write(data)
                return entry
        if len(bucket) >= MAX_PLAYLISTS:
            raise ValueError('公共歌单数量已达上限')
        bucket.insert(0, entry)
        _write(data)
        return entry


def unpublish(pid: str) -> bool:
    with _LOCK:
        data = _read()
        kept = [p for p in data['playlists'] if p.get('id') != pid]
        if len(kept) == len(data['playlists']):
            return False
        data['playlists'] = kept
        _write(data)
        return True


def is_shared(pid: str) -> bool:
    with _LOCK:
        return any(p.get('id') == pid for p in _read()['playlists'])


def stats() -> dict:
    with _LOCK:
        items = _read()['playlists']
    return {'count': len(items), 'tracks': sum(p.get('trackCount') or 0 for p in items)}
