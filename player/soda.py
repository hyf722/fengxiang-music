'''
Function:
    汽水音乐（抖音音乐版）分享链接解析

    背景：汽水的 luna 接口需要字节系设备签名（X-Helios / X-Medusa），匿名调用只会返回空 body，
    所以没有公开的搜索接口。但**分享页是公开 SSR 的**：
        https://music.douyin.com/qishui/share/track?track_id=xxx
        https://music.douyin.com/qishui/share/album?album_id=xxx
        https://music.douyin.com/qishui/share/playlist?playlist_id=xxx
    页面里嵌了 `_ROUTER_DATA`，带曲名、歌手、专辑、封面、时长，以及可直接播放的音频直链。

    所以这里只做「分享链接 → 曲目清单（带直链）」，不做搜索。
'''
import re
import json
from urllib.parse import urljoin, urlparse

import requests

SODA_UA_M = ('Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 '
             '(KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1')
SODA_REFERER = 'https://music.douyin.com/'
# 音频 CDN 会校验来源，播放时必须带上
SODA_PLAY_HEADERS = {'User-Agent': SODA_UA_M, 'Referer': SODA_REFERER}

_ROUTER_RE = re.compile(r'_ROUTER_DATA\s*=\s*({.*?});', re.S)
_SHORT_HOSTS = ('qishui.douyin.com',)
_SHARE_HOSTS = ('music.douyin.com',)
_ALLOWED_HOSTS = _SHORT_HOSTS + _SHARE_HOSTS


class SodaError(RuntimeError):
    pass


def _get(url: str, timeout: int = 25) -> requests.Response:
    current = url
    for _ in range(6):
        host = (urlparse(current).hostname or '').lower()
        if host not in _ALLOWED_HOSTS:
            raise SodaError('只支持汽水分享链接')
        resp = requests.get(
            current,
            headers={'User-Agent': SODA_UA_M, 'Accept': 'text/html,*/*'},
            timeout=timeout,
            allow_redirects=False,
        )
        if resp.is_redirect and resp.headers.get('location'):
            nxt = resp.headers.get('location') or ''
            resp.close()
            current = urljoin(current, nxt)
            continue
        resp.raise_for_status()
        return resp
    raise SodaError('汽水链接跳转次数过多')


def _router_data(html: str) -> dict:
    hit = _ROUTER_RE.search(html)
    if not hit:
        raise SodaError('分享页里没有找到数据（链接可能已失效）')
    try:
        return json.loads(hit.group(1))
    except Exception:
        # 汽水偶尔会塞 NaN / 单引号，用宽松解析兜底
        try:
            import json_repair
            return json_repair.loads(hit.group(1))
        except Exception as err:
            raise SodaError(f'分享页数据解析失败：{err}')


def parse_share_url(url: str) -> tuple:
    '''认链接 → (kind, id)，kind ∈ track / album / playlist'''
    url = (url or '').strip()
    if not url:
        raise SodaError('链接为空')
    # 短链要跟一次跳转才知道是什么
    host = (urlparse(url).hostname or '').lower()
    if any(host == h or host.endswith('.' + h) for h in _SHORT_HOSTS):
        resp = _get(url)
        url = resp.url
        host = (urlparse(url).hostname or '').lower()

    for kind, key in (('track', 'track_id'), ('album', 'album_id'), ('playlist', 'playlist_id')):
        m = re.search(rf'{key}=([0-9]+)', url)
        if m:
            return kind, m.group(1)
        # 也支持 /song/<id> 这种路径写法
        if kind == 'track' and (m := re.search(r'/(?:song|track)/([0-9]+)', url)):
            return 'track', m.group(1)

    raise SodaError('不认识这个汽水链接（支持单曲 / 专辑 / 歌单分享链接）')


def _cover_url(album: dict) -> str:
    '''汽水的封面是 base + uri + 模板参数拼出来的'''
    if not isinstance(album, dict):
        return ''
    cover = album.get('url_cover') or {}
    urls = cover.get('urls') or []
    uri = cover.get('uri') or ''
    if not urls or not uri:
        return ''
    prefix = str(cover.get('template_prefix') or '')
    suffix = f'~{prefix}_500x500.jpg' if prefix else ''
    return f'{urls[0]}{uri}{suffix}'


def _track_from_node(node: dict) -> dict:
    '''把 share 页里的 track 节点转成统一结构（不含音频地址）'''
    node = node or {}
    artists = node.get('artists') or node.get('singer') or []
    names = [a.get('name') for a in artists if isinstance(a, dict) and a.get('name')]
    album = node.get('album') or {}
    duration_ms = node.get('duration') or 0
    try:
        duration = int(float(duration_ms) / 1000)
    except Exception:
        duration = 0
    return {
        'id': str(node.get('id') or ''),
        'name': (node.get('name') or node.get('title') or '').strip(),
        'artists': ' / '.join(names),
        'album': album.get('name') if isinstance(album, dict) else '',
        'cover': _cover_url(album),
        'duration': duration,
    }


def track_detail(track_id: str) -> dict:
    '''单曲详情：带可播放直链'''
    resp = _get(f'https://music.douyin.com/qishui/share/track?track_id={track_id}')
    data = _router_data(resp.text)
    page = ((data.get('loaderData') or {}).get('track_page')) or {}
    audio = page.get('audioWithLyricsOption') or {}
    track = _track_from_node(page.get('trackInfo') or {})

    # trackInfo 有时为 null，用 audio 里的字段补
    if not track.get('name'):
        track['name'] = (audio.get('trackName') or '').strip()
    if not track.get('artists'):
        track['artists'] = (audio.get('artistName') or '').strip()
    if not track.get('duration'):
        try:
            track['duration'] = int(float(audio.get('duration') or 0))
        except Exception:
            track['duration'] = 0
    if not track.get('cover'):
        cover = str(audio.get('coverURL') or '')
        # 汽水的封面串后面会跟一团多余字符，只取到图片扩展名
        hit = re.match(r'(https?://[^\s]+?\.(?:jpg|jpeg|png|webp))', cover)
        track['cover'] = hit.group(1) if hit else cover[:300]
    if not track.get('id'):
        track['id'] = str(track_id)

    url = (audio.get('url') or '').strip()
    # previewEnd 等于全曲时长时给的是完整版；明显短于时长才是试听片段
    try:
        start = float(audio.get('previewStart') or 0)
        end = float(audio.get('previewEnd') or 0)
        total = float(audio.get('duration') or 0)
        is_preview = bool(end) and bool(total) and (end - start) < (total - 1)
    except Exception:
        is_preview = False

    track.update({
        'url': url,
        'ext': 'm4a',
        'headers': dict(SODA_PLAY_HEADERS),
        'lossless': False,          # 分享页给的是 AAC/mp4，不是无损
        'encrypted': bool(audio.get('encrypt')),
        'playable': bool(url) and not audio.get('encrypt'),
        'has_copyright': bool(audio.get('hasCopyright')),
        'preview': is_preview,
        'lyric': _parse_lyric(audio),
    })
    return track


def _parse_lyric(audio: dict) -> list:
    '''汽水的歌词是逐字的（sentences[].words[]），拼成 LRC 行'''
    ly = audio.get('lyrics') or {}
    sentences = ly.get('sentences') or audio.get('songMakerTeamSentences') or []
    out = []
    for sentence in sentences:
        if not isinstance(sentence, dict):
            continue
        start = int(sentence.get('startMs') or 0)
        text = ''.join(w.get('text', '') for w in (sentence.get('words') or []) if isinstance(w, dict))
        if not text.strip():
            continue
        out.append({'time': start / 1000.0, 'text': text})
    return out


def album_detail(album_id: str) -> dict:
    resp = _get(f'https://music.douyin.com/qishui/share/album?album_id={album_id}')
    data = _router_data(resp.text)
    page = ((data.get('loaderData') or {}).get('album_page')) or {}
    info = page.get('albumInfo') or {}
    tracks = [_track_from_node(t) for t in (page.get('trackList') or []) if isinstance(t, dict)]
    return {'kind': 'album', 'id': str(album_id),
            'name': info.get('name') or '汽水专辑',
            'cover': _cover_url(info if isinstance(info, dict) else {}) or (tracks[0]['cover'] if tracks else ''),
            'tracks': [t for t in tracks if t.get('id')]}


def playlist_detail(playlist_id: str) -> dict:
    resp = _get(f'https://music.douyin.com/qishui/share/playlist?playlist_id={playlist_id}')
    data = _router_data(resp.text)
    loader = data.get('loaderData') or {}
    page = loader.get('playlist_page') or loader.get('playlistPage') or {}
    info = page.get('playlistInfo') or page.get('playlist') or {}
    # 歌单页把曲目放在 medias 里，每项是 {id, type, entity:{track:{...}}}
    raw = page.get('medias') or page.get('trackList') or page.get('mediaResources') or []
    tracks = []
    for node in raw:
        if not isinstance(node, dict):
            continue
        entity = node.get('entity') or {}
        inner = (entity.get('track_wrapper') or {}).get('track') or entity.get('track') or entity
        if not isinstance(inner, dict):
            continue
        # 列表页已经标了「只有试听」的就先记下来
        preview = inner.get('preview') or {}
        item = _track_from_node(inner)
        item['preview_only'] = bool(preview.get('duration'))
        tracks.append(item)
    kept = [t for t in tracks if t.get('id')]
    # 链接失效 / 歌单私有 / 页面结构变了，都会解析出 0 首。
    # 以前直接返回空列表，前端显示「导入成功 0 首」，看不出是失败了。
    if not kept:
        raise SodaError('这个汽水歌单解析出 0 首：链接可能失效，或歌单是私有的')
    return {'kind': 'playlist', 'id': str(playlist_id),
            'name': info.get('title') or info.get('name') or '汽水歌单',
            'cover': _cover_url(info) or (kept[0]['cover'] if kept else ''),
            'tracks': kept}


def collect(url: str, workers: int = 12, limit: int = 200) -> dict:
    '''分享链接 → {kind, id, name, cover, tracks:[带直链的曲目]}

    专辑/歌单的列表页不含音频地址，要逐首回单曲页取，所以用线程池并发抓。
    '''
    from concurrent.futures import ThreadPoolExecutor

    kind, sid = parse_share_url(url)
    if kind == 'track':
        one = track_detail(sid)
        if not one.get('name') or not one.get('url'):
            raise SodaError('这个汽水链接解析不到可播放的曲目（可能已下架或版权受限）')
        return {'kind': 'track', 'id': sid, 'name': one.get('name') or '汽水单曲',
                'cover': one.get('cover') or '', 'tracks': [one]}

    meta = album_detail(sid) if kind == 'album' else playlist_detail(sid)
    tracks = meta['tracks'][:limit]
    if not tracks:
        raise SodaError('这个汽水链接里没有解析到曲目（可能已下架或链接失效）')

    def fetch(t: dict) -> dict:
        try:
            detail = track_detail(t['id'])
        except Exception:
            detail = dict(t, url='', playable=False, ext='m4a', headers=dict(SODA_PLAY_HEADERS),
                          lossless=False, lyric=[])
        # 列表页的元数据更可靠，合并时以列表页为准
        merged = {**detail, **{k: v for k, v in t.items() if v}}
        merged.setdefault('headers', dict(SODA_PLAY_HEADERS))
        # 列表页标了「只有试听」的，即使拿到地址也标明是片段
        if t.get('preview_only'):
            merged['preview'] = True
        return merged

    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(tracks)))) as pool:
        detailed = list(pool.map(fetch, tracks))

    if not any(t.get('url') for t in detailed):
        raise SodaError('解析到了曲目，但没有一首能拿到播放地址（可能都需要会员）')

    return {'kind': kind, 'id': sid, 'name': meta.get('name') or '汽水歌单',
            'cover': meta.get('cover') or '', 'tracks': detailed}

# ------------------------------------------------------------------ 发现页
# 汽水的推荐走 beta-luna.douyin.com 的 luna 接口，**不需要 X-Helios/X-Medusa**：
#   POST /luna/discover             → blocks[0].inner_block 是推荐卡片（radio）
#   POST /luna/feed/radio/tracks    → 某个 radio 的曲目
# 用的 UA 是安卓客户端的 Luna/19.1.0，和网页那套分享页解析互不影响。

_LUNA_HOST = 'https://beta-luna.douyin.com'
_LUNA_HEADERS = {
    'User-Agent': 'Luna/19.1.0 Android',
    'Content-Type': 'application/json; charset=utf-8',
}


def _luna_post(path: str, payload: dict, timeout: int = 25) -> dict:
    import json
    resp = requests.post(_LUNA_HOST + path, headers=_LUNA_HEADERS,
                         data=json.dumps(payload), timeout=timeout)
    resp.raise_for_status()
    return resp.json() or {}


def _cover_of(style: dict) -> str:
    """
    汽水的图床（douyinpic）必须带模板后缀，否则直接 400：
        https://p3-luna.douyinpic.com/img/<uri>~<template_prefix>-image.jpeg
    urls 是前缀数组（p3/p6 两个可用域名），uri 是路径。
    """
    for item in (style.get('cover_url_list') or []):
        urls = item.get('urls') or []
        uri = item.get('uri') or ''
        tpl = item.get('template_prefix') or ''
        if not (urls and uri):
            continue
        base = urls[0] + uri
        return f'{base}~{tpl}-image.jpeg' if tpl else base
    return ''


def _card_from_node(node: dict) -> dict | None:
    """把一个 inner_block 节点转成推荐卡片"""
    if not isinstance(node, dict):
        return None
    res = (node.get('resources') or [{}])[0]
    if not isinstance(res, dict):
        res = {}
    style = res.get('style') or {}
    rid = res.get('resource_id') or node.get('inner_block_id') or ''
    if not rid:
        return None
    return {
        'id': str(rid),
        'title': style.get('title') or node.get('title') or '未命名',
        'desc': style.get('desc') or '',
        'cover': _cover_of(style),
        'type': res.get('type') or 'radio',
        'provider': 'soda',
    }


def _cards_from_nodes(nodes) -> list:
    return [c for c in (_card_from_node(n) for n in (nodes or [])) if c]


def discover_view() -> list:
    """发现页首屏（blocks 里的推荐卡片）"""
    data = _luna_post('/luna/discover', {})
    nodes = []
    for block in (data.get('blocks') or []):
        nodes.extend(block.get('inner_block') or [])
    return _cards_from_nodes(nodes)


def discover_mix(sub_channel_id: int = -2) -> dict:
    """『看点别的』信息流。

    官方 App 的 DiscoverMix 用 exposure_radio_list 避免重复；这里先不传，
    先把每条子流的底池拿回来，交给上层去重和轮换。
    """
    payload = {
        'block_type': 'discover_playlist_mix',
        'sub_channel_id': int(sub_channel_id),
        'exposure_radio_list': [],
    }
    data = _luna_post('/luna/discover/mix', payload)
    return {
        'cards': _cards_from_nodes(data.get('inner_block') or []),
        'has_more': bool(data.get('has_more')),
    }


def discover() -> list:
    """推荐卡片（radio 形态）。

    之前只取 /luna/discover 的首屏，12 张卡片能连续挂很久不变。
    现在把首屏和两条 mix 子流（-1 / -2）串行拉回来，去重后一次能拿到
    20~24 张，上层再按批轮换，『换一批』才有内容可换。

    注意：不能并行发这三个请求，上游会把并发请求合并成同一个结果，
    串行才能拿到不同的池子。
    """
    results = []
    try:
        results.append(discover_view())
    except Exception:
        results.append([])
    for sub_channel_id in (-1, -2):
        try:
            results.append(discover_mix(sub_channel_id)['cards'])
        except Exception:
            results.append([])

    cards, seen = [], set()
    for items in results:
        for card in items:
            # 只保留 radio：app 的点开接口（radio_tracks）只认 radio
            if card.get('type') != 'radio':
                continue
            cid = str(card.get('id') or '')
            if not cid or cid in seen:
                continue
            seen.add(cid)
            cards.append(card)
    return cards


def _luna_track(node: dict) -> dict:
    """把 luna 的 track 节点转成我们内部的 Track 结构（没有直链，标记为待匹配）"""
    album = node.get('album') or {}
    artists = ' / '.join(a.get('name') or '' for a in (node.get('artists') or [])) or '未知歌手'
    duration = int(node.get('duration') or 0) // 1000
    return {
        'id': 'soda_' + str(node.get('id') or ''),
        'title': node.get('name') or '未知歌曲',
        'artists': artists,
        'album': album.get('name') or '',
        'source': 'soda',
        'source_label': '汽水',
        'ext': '',
        'lossless': False,
        'duration': duration,
        'cover': _cover_of({'cover_url_list': [album.get('url_cover') or {}]}),
        'url': None,
        # 汽水这些接口只给元数据，播放交给多源匹配
        'unresolved': True,
        'origin_title': node.get('name') or '',
        'origin_artists': artists,
    }


def radio_tracks(radio_id: str, count: int = 30) -> dict:
    """取某个 radio 的曲目；has_more 交给前端决定要不要继续拉"""
    data = _luna_post('/luna/feed/radio/tracks', {'radio_id': str(radio_id), 'count': count})
    out = []
    for item in (data.get('items') or []):
        entity = item.get('entity') or {}
        wrapper = entity.get('track_wrapper') or {}
        track = wrapper.get('track')
        if isinstance(track, dict):
            out.append(_luna_track(track))
    return {'tracks': out, 'has_more': bool(data.get('has_more'))}
