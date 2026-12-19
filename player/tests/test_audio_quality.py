import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import audio_quality as aq


def make_flac_header(rate=44100, bits=16, channels=2, total=0, md5=b'', sample=b''):
    packed = ((rate & 0xFFFFF) << 44) | (((channels - 1) & 7) << 41) | \
             (((bits - 1) & 31) << 36) | (total & ((1 << 36) - 1))
    md5 = (md5 + b'\x00' * 16)[:16]
    streaminfo = b'\x00' * 10 + packed.to_bytes(8, 'big') + md5
    return b'fLaC' + b'\x80\x00\x00\x22' + streaminfo + sample


def make_wav_header(rate=44100, bits=16, channels=2, fmt=1):
    byte_rate = rate * channels * (bits // 8)
    fmt_chunk = b'fmt ' + (16).to_bytes(4, 'little') + (
        fmt.to_bytes(2, 'little') + channels.to_bytes(2, 'little') +
        rate.to_bytes(4, 'little') + byte_rate.to_bytes(4, 'little') +
        (channels * (bits // 8)).to_bytes(2, 'little') + bits.to_bytes(2, 'little')
    )
    data = b'data' + (4).to_bytes(4, 'little') + b'\x00' * 4
    return b'RIFF' + (36 + len(fmt_chunk) + len(data)).to_bytes(4, 'little') + b'WAVE' + fmt_chunk + data


class FlacParserTests(unittest.TestCase):
    def test_cd_lossless_rank(self):
        r = aq.analyze_audio_header(make_flac_header(44100, 16, 2, 441000, b'\x01' * 16))
        self.assertEqual(r['format'], 'FLAC')
        self.assertTrue(r['lossless_verified'])
        self.assertEqual(r['sample_rate'], 44100)
        self.assertEqual(r['bit_depth'], 16)
        self.assertEqual(r['channels'], 2)
        self.assertEqual(r['duration_ms'], 10000)
        self.assertTrue(r['md5_present'])
        self.assertFalse(r['hi_res'])
        self.assertEqual(r['quality_rank'], 2)

    def test_hi_res_24_96(self):
        r = aq.analyze_audio_header(make_flac_header(96000, 24, 2))
        self.assertTrue(r['hi_res'])
        self.assertEqual(r['quality_rank'], 3)
        self.assertEqual(r['sample_rate'], 96000)
        self.assertEqual(r['bit_depth'], 24)

    def test_hi_res_24_44(self):
        r = aq.analyze_audio_header(make_flac_header(44100, 24))
        self.assertTrue(r['hi_res'])
        self.assertEqual(r['quality_rank'], 3)

    def test_truncated_or_invalid_flac_is_not_verified(self):
        self.assertFalse(aq.analyze_audio_header(b'fLaC\x80\x00\x00\x22' + b'\x00' * 4)['verified'])
        bad = make_flac_header(rate=0)
        self.assertFalse(aq.analyze_audio_header(bad)['verified'])


class WavAndMp3Tests(unittest.TestCase):
    def test_pcm_wav_cd_and_hi_res(self):
        cd = aq.analyze_audio_header(make_wav_header(44100, 16, 2))
        self.assertEqual(cd['format'], 'WAV')
        self.assertEqual(cd['codec'], 'PCM')
        self.assertTrue(cd['lossless_verified'])
        self.assertEqual(cd['quality_rank'], 2)
        hi = aq.analyze_audio_header(make_wav_header(96000, 24, 2))
        self.assertTrue(hi['hi_res'])
        self.assertEqual(hi['quality_rank'], 3)

    def test_float_wav_counts_as_lossless_but_adpcm_does_not(self):
        self.assertTrue(aq.analyze_audio_header(make_wav_header(fmt=3))['lossless_verified'])
        adpcm = aq.analyze_audio_header(make_wav_header(fmt=2))
        self.assertTrue(adpcm['verified'])
        self.assertFalse(adpcm['lossless'])

    def test_id3_mp3_is_recognized_as_lossy(self):
        r = aq.analyze_audio_header(b'ID3\x04\x00\x00\x00\x00\x00\x00' + b'\x00' * 32)
        self.assertEqual(r['format'], 'MP3')
        self.assertTrue(r['verified'])
        self.assertFalse(r['lossless'])
        self.assertEqual(r['quality_rank'], 0)

    def test_mp3_frame_header_reports_rate_and_bitrate(self):
        # MPEG1 Layer III, 128kbps, 44.1kHz, stereo (FF FB 90 00)
        r = aq.analyze_audio_header(b'\xff\xfb\x90\x00' + b'\x00' * 30)
        self.assertEqual(r['format'], 'MP3')
        self.assertEqual(r['sample_rate'], 44100)
        self.assertEqual(r['bitrate_kbps'], 128)
        self.assertEqual(r['channels'], 2)


class TrackQualityTests(unittest.TestCase):
    def test_fake_lossless_is_demoted(self):
        track = {'ext': 'flac', 'lossless': True, 'url': 'http://x/audio'}
        aq.apply_track_probe(track, {'ok': True, **aq.analyze_audio_header(b'ID3\x04\x00\x00\x00\x00\x00\x00')})
        self.assertFalse(track['lossless'])
        self.assertFalse(track['lossless_verified'])
        self.assertEqual(track['real_format'], 'MP3')
        self.assertEqual(track['quality_rank'], 0)

    def test_verified_flac_fields_and_label(self):
        track = {'ext': 'flac', 'lossless': True}
        probe = {'ok': True, **aq.analyze_audio_header(make_flac_header(96000, 24, 2))}
        aq.apply_track_probe(track, probe)
        self.assertTrue(track['lossless_verified'])
        self.assertTrue(track['hi_res'])
        self.assertEqual(track['quality_rank'], 3)
        self.assertEqual(track['quality_label'], 'Hi-Res 24bit/96kHz')

    def test_network_failure_keeps_claim_unverified(self):
        track = {'ext': 'flac', 'lossless': True}
        aq.apply_track_probe(track, {'ok': False})
        self.assertTrue(track['lossless'])
        self.assertNotIn('lossless_verified', track)
        self.assertEqual(track['quality_rank'], 1)
        self.assertEqual(track['quality_label'], '无损（未校验）')

    def test_strict_modes_filter(self):
        cd = {'lossless': True, 'lossless_verified': True, 'hi_res': False}
        hi = {'lossless': True, 'lossless_verified': True, 'hi_res': True}
        fake = {'lossless': False, 'lossless_verified': False}
        for mode in ('smart', 'high'):
            self.assertTrue(aq.quality_accepts(fake, mode))
        self.assertTrue(aq.quality_accepts(cd, 'lossless'))
        self.assertTrue(aq.quality_accepts(hi, 'lossless'))
        self.assertFalse(aq.quality_accepts(fake, 'lossless'))
        self.assertFalse(aq.quality_accepts(cd, 'hires'))
        self.assertTrue(aq.quality_accepts(hi, 'hires'))
        self.assertIn('Hi-Res', aq.quality_error('hires'))

    def test_unknown_mode_falls_back_to_smart(self):
        self.assertEqual(aq.normalize_quality('typo'), 'smart')
        self.assertEqual(aq.normalize_quality('HIRES'), 'hires')
        self.assertEqual(aq.normalize_quality(None), 'smart')


if __name__ == '__main__':
    unittest.main()
