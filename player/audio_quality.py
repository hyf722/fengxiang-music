"""音频头解析与音质分层。

只读取文件开头就能确认的事实，不靠扩展名或标题里的「无损/Hi-Res」营销词：
- FLAC：解析 STREAMINFO，拿到真实采样率、位深、声道数、总样本数；
- WAV：解析 fmt chunk，确认 PCM/IEEE float 及规格；
- MP3：识别 MPEG 帧头（或 ID3 容器），用于识别「扩展名是 flac、实际是 mp3」的假无损。

其它容器（ALAC/APE/WV/DSD 等）这里不作真无损认证，避免误标。
"""
from __future__ import annotations

import struct


LOSSLESS_EXTS = {'flac', 'wav', 'alac', 'ape', 'wv', 'tta', 'dsf', 'dff'}
QUALITY_MODES = ('smart', 'high', 'lossless', 'hires')
QUALITY_LABELS = {
    'smart': '智能',
    'high': '音质优先',
    'lossless': '仅无损',
    'hires': '仅 Hi-Res',
}


def normalize_quality(value) -> str:
    text = str(value or '').strip().lower()
    return text if text in QUALITY_MODES else 'smart'


def _empty_result() -> dict:
    return {
        'format': 'UNKNOWN', 'codec': '', 'verified': False, 'lossless': False,
        'lossless_verified': False, 'hi_res': False, 'quality_rank': 0,
        'sample_rate': 0, 'bit_depth': 0, 'channels': 0, 'bitrate_kbps': 0,
        'total_samples': 0, 'duration_ms': 0, 'md5_present': False,
    }


def _with_rank(result: dict) -> dict:
    verified_lossless = bool(result.get('verified') and result.get('lossless'))
    result['lossless_verified'] = verified_lossless
    result['hi_res'] = bool(verified_lossless and (
        int(result.get('bit_depth') or 0) > 16 or
        int(result.get('sample_rate') or 0) > 44100
    ))
    result['quality_rank'] = 3 if result['hi_res'] else (2 if verified_lossless else 0)
    return result


def parse_flac_streaminfo(head: bytes) -> dict | None:
    """解析 fLaC 元数据块里的 STREAMINFO（规范要求它是第一个块）。"""
    if len(head) < 42 or head[:4] != b'fLaC':
        return None
    pos = 4
    while pos + 4 <= len(head):
        header = head[pos]
        is_last = bool(header & 0x80)
        block_type = header & 0x7F
        size = int.from_bytes(head[pos + 1:pos + 4], 'big')
        data_start = pos + 4
        if block_type == 0:
            if size < 34 or data_start + 34 > len(head):
                return None
            block = head[data_start:data_start + 34]
            packed = int.from_bytes(block[10:18], 'big')
            sample_rate = (packed >> 44) & 0xFFFFF
            channels = ((packed >> 41) & 0x7) + 1
            bit_depth = ((packed >> 36) & 0x1F) + 1
            total_samples = packed & ((1 << 36) - 1)
            if not (1 <= sample_rate <= 1_500_000 and 4 <= bit_depth <= 32 and 1 <= channels <= 8):
                return None
            return {
                'sample_rate': sample_rate, 'bit_depth': bit_depth, 'channels': channels,
                'total_samples': total_samples,
                'duration_ms': int(total_samples * 1000 / sample_rate) if total_samples else 0,
                'md5_present': any(block[18:34]),
            }
        if is_last or size <= 0:
            break
        pos = data_start + size
    return None


def _parse_wav(head: bytes) -> dict | None:
    if len(head) < 44 or head[:4] != b'RIFF' or head[8:12] != b'WAVE':
        return None
    pos = 12
    while pos + 8 <= len(head):
        chunk_id = head[pos:pos + 4]
        chunk_size = struct.unpack_from('<I', head, pos + 4)[0]
        data_start = pos + 8
        if chunk_id == b'fmt ':
            if chunk_size < 16 or data_start + 16 > len(head):
                return None
            audio_format, channels, rate, byte_rate, block_align, bits = struct.unpack_from(
                '<HHIIHH', head, data_start)
            if audio_format == 0xFFFE and chunk_size >= 40 and data_start + 26 <= len(head):
                audio_format = struct.unpack_from('<H', head, data_start + 24)[0]
            codec = 'PCM' if audio_format == 1 else ('IEEE_FLOAT' if audio_format == 3 else '')
            if not codec:
                # 能识别为 WAV，但压缩的 WAV 不自动当作真无损。
                result = _empty_result()
                result.update(format='WAV', codec='WAV', verified=True)
                return _with_rank(result)
            if not (1 <= channels <= 32 and 8000 <= rate <= 768000 and 8 <= bits <= 64):
                return None
            result = _empty_result()
            result.update(format='WAV', codec=codec, verified=True, lossless=True,
                          sample_rate=rate, bit_depth=bits, channels=channels,
                          bitrate_kbps=round(byte_rate * 8 / 1000) if byte_rate else 0)
            return _with_rank(result)
        if chunk_size == 0xFFFFFFFF:
            break
        pos = data_start + chunk_size + (chunk_size & 1)
    return None


_MP3_BITRATES_V1_L3 = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
_MP3_BITRATES_V2_L3 = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0]
_MP3_BITRATES_V1_L2 = [0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 0]


def _parse_mp3(head: bytes) -> dict | None:
    if len(head) < 4:
        return None
    start = 0
    has_id3 = head[:3] == b'ID3' and len(head) >= 10
    if has_id3:
        tag_size = ((head[6] & 0x7F) << 21) | ((head[7] & 0x7F) << 14) | \
                   ((head[8] & 0x7F) << 7) | (head[9] & 0x7F)
        start = 10 + tag_size
    # 搜索 MPEG 帧同步字（0xFFE0...）。只读头部已经拿到的字节，不会为了校验多下载。
    for i in range(start, min(len(head) - 3, start + 4096)):
        b0, b1, b2, b3 = head[i:i + 4]
        if b0 != 0xFF or (b1 & 0xE0) != 0xE0:
            continue
        version_bits = (b1 >> 3) & 0x03      # 3=MPEG1, 2=MPEG2, 0=MPEG2.5
        layer_bits = (b1 >> 1) & 0x03        # 1=Layer III, 2=Layer II, 3=Layer I
        bitrate_idx = (b2 >> 4) & 0x0F
        sr_idx = (b2 >> 2) & 0x03
        if version_bits == 1 or layer_bits == 0 or bitrate_idx in (0, 15) or sr_idx == 3:
            continue
        if layer_bits == 1:                  # Layer III
            kbps = (_MP3_BITRATES_V1_L3 if version_bits == 3 else _MP3_BITRATES_V2_L3)[bitrate_idx]
        elif layer_bits == 2:                # Layer II
            kbps = _MP3_BITRATES_V1_L2[bitrate_idx] if version_bits == 3 else _MP3_BITRATES_V2_L3[bitrate_idx]
        else:                                # Layer I
            kbps = [0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448, 0][bitrate_idx]
        rate = [44100, 48000, 32000][sr_idx]
        if version_bits == 2:
            rate //= 2
        elif version_bits == 0:
            rate //= 4
        result = _empty_result()
        result.update(format='MP3', codec='MP3', verified=True, bitrate_kbps=kbps,
                      sample_rate=rate, channels=1 if ((b3 >> 6) & 0x03) == 3 else 2)
        return _with_rank(result)
    if has_id3:
        # 有合法 ID3 头但封面很大时帧头可能不在前 4KB，至少可以确认这是 MP3，不当作无损。
        result = _empty_result()
        result.update(format='MP3', codec='MP3', verified=True)
        return _with_rank(result)
    return None


def analyze_audio_header(head: bytes) -> dict:
    """输入文件头字节，返回真实格式与技术规格（不抛异常）。"""
    try:
        if head[:4] == b'fLaC':
            info = parse_flac_streaminfo(head)
            if info is None:
                return _empty_result()
            result = _empty_result()
            result.update(format='FLAC', codec='FLAC', verified=True, lossless=True, **info)
            return _with_rank(result)
        wav = _parse_wav(head)
        if wav is not None:
            return wav
        mp3 = _parse_mp3(head)
        if mp3 is not None:
            return mp3
    except (ValueError, IndexError, struct.error):
        pass
    return _empty_result()


def quality_rank(track: dict) -> int:
    """0=有损/未知，1=自称无损但未校验，2=已校验 CD 无损，3=已校验 Hi-Res。"""
    if track.get('hi_res') and track.get('lossless_verified', track.get('verified')):
        return 3
    if track.get('lossless_verified', track.get('verified')) and track.get('lossless'):
        return 2
    if track.get('lossless'):
        return 1
    return 0


def _fmt_rate(rate: int) -> str:
    if not rate:
        return ''
    return f'{rate // 1000}kHz' if rate % 1000 == 0 else f'{rate / 1000:.1f}kHz'


def quality_label(track: dict) -> str:
    rank = quality_rank(track)
    bits = int(track.get('bit_depth') or 0)
    rate = int(track.get('sample_rate') or 0)
    spec = f'{bits}bit/{_fmt_rate(rate)}' if bits and rate else ''
    if rank == 3:
        return f'Hi-Res {spec}'.strip()
    if rank == 2:
        return f'无损 {spec}'.strip()
    if rank == 1:
        return '无损（未校验）'
    ext = str(track.get('ext') or '').lower().lstrip('.')
    return ext.upper() if ext else ''


def refresh_quality_fields(track: dict) -> dict:
    """统一写入前端用的质量字段，旧缓存中没有这些字段也能得到合理值。"""
    rank = quality_rank(track)
    track['quality_rank'] = rank
    if rank != 3:
        track['hi_res'] = False
    track['quality_label'] = quality_label(track)
    return track


def apply_track_probe(track: dict, probe: dict) -> dict:
    """把 sniff/probe 的结果写回 track。网络失败时保留原判断但不算已校验。"""
    if not probe or not probe.get('ok'):
        refresh_quality_fields(track)
        return track
    track['real_format'] = probe.get('format') or 'UNKNOWN'
    track['audio_checked'] = True
    if not probe.get('verified'):
        track.update(lossless=False, lossless_verified=False, verified=False, hi_res=False)
        refresh_quality_fields(track)
        return track
    track['audio_verified'] = True
    track['real_codec'] = probe.get('codec') or ''
    for field in ('sample_rate', 'bit_depth', 'channels', 'bitrate_kbps', 'total_samples',
                  'duration_ms', 'md5_present', 'format', 'codec', 'verified', 'hi_res'):
        if field in probe:
            track[field] = probe[field]
    verified_lossless = bool(probe.get('lossless_verified'))
    track['lossless'] = verified_lossless
    track['lossless_verified'] = verified_lossless
    track['verified'] = verified_lossless
    refresh_quality_fields(track)
    return track


def quality_accepts(track: dict, quality: str, final: bool = True) -> bool:
    """final=False 时用于搜索进行中的预览，不对尚未校验的候选做硬过滤。"""
    mode = normalize_quality(quality)
    if mode in ('smart', 'high'):
        return True
    if not final:
        return bool(track.get('lossless')) and bool(track.get('url'))
    rank = quality_rank(track)
    if mode == 'lossless':
        return rank >= 2
    return rank >= 3


def quality_error(quality: str) -> str:
    mode = normalize_quality(quality)
    if mode == 'hires':
        return '仅 Hi-Res 模式下未找到通过校验的 Hi-Res 音源'
    if mode == 'lossless':
        return '仅无损模式下未找到通过校验的无损音源'
    return '没有找到可播放的音源'
