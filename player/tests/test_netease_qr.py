import base64
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'libs'))
sys.path.insert(0, str(ROOT / 'player'))

import auth
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def decrypt_weapi(params, secret=b'a' * 16):
    def dec(blob, key):
        raw = Cipher(algorithms.AES(key), modes.CBC(auth._NE_IV)).decryptor()
        padded = raw.update(blob) + raw.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        return unpadder.update(padded) + unpadder.finalize()
    inner = dec(base64.b64decode(params), secret)
    return json.loads(dec(base64.b64decode(inner), auth._NE_NONCE).decode('utf-8'))


class FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class NeteaseQrTests(unittest.TestCase):
    def test_qr_uses_new_scanlogin_url_and_chain_id(self):
        with mock.patch('auth.random.choice', return_value='a'):
            client = auth.NeteaseQRLogin()
        calls = []

        def fake_post(url, data=None, headers=None, timeout=None):
            calls.append((url, data, headers))
            return FakeResp({'code': 200, 'unikey': 'key-123'})

        with mock.patch('auth.random.choice', return_value='a'), \
                mock.patch.object(client.session, 'post', side_effect=fake_post):
            result = client.qr()
        self.assertEqual(result['state'], 'waiting')
        self.assertIn('https://music.163.com/st/platform/scanlogin?codekey=key-123&chainId=', result['qr'])
        self.assertIn('hdw_device=web&hdw_appid=web&hitExp=1', result['qr'])
        self.assertIn('NeteaseMusicDesktop/2.3.17.1034', client.session.headers['User-Agent'])
        url, data, headers = calls[0]
        self.assertEqual(url, 'https://music.163.com/weapi/login/qrcode/unikey?csrf_token=')
        self.assertEqual(decrypt_weapi(data['params']), {
            'type': 1, 'noCheckToken': True, 'csrf_token': '',
        })

    def test_poll_sends_chain_header_and_no_check_token(self):
        client = auth.NeteaseQRLogin()
        client.key = 'key-123'
        client.chain_id = 'v1_unknown-123456_web_login_1'
        calls = []

        def fake_post(url, data=None, headers=None, timeout=None):
            calls.append((url, data, headers))
            return FakeResp({'code': 801, 'message': '等待扫码'})

        with mock.patch('auth.random.choice', return_value='a'), \
                mock.patch.object(client.session, 'post', side_effect=fake_post):
            result = client.poll()
        self.assertEqual(result['state'], 'waiting')
        self.assertEqual(result['code'], 801)
        url, data, headers = calls[0]
        self.assertEqual(url, 'https://music.163.com/weapi/login/qrcode/client/login?csrf_token=')
        self.assertEqual(headers['X-Login-Chain-Id'], 'v1_unknown-123456_web_login_1')
        self.assertEqual(headers['X-Loginmethod'], 'QrCode')
        self.assertEqual(decrypt_weapi(data['params']), {
            'key': 'key-123', 'type': 1, 'noCheckToken': True,
            'chainId': 'v1_unknown-123456_web_login_1', 'csrf_token': '',
        })

    def test_poll_success_keeps_login_cookies(self):
        client = auth.NeteaseQRLogin()
        client.key = 'key-123'
        client.chain_id = 'v1_unknown-123456_web_login_1'

        def fake_post(url, data=None, headers=None, timeout=None):
            client.session.cookies.set('MUSIC_U', 'fake-music-u', domain='music.163.com', path='/')
            return FakeResp({'code': 803, 'nickname': '测试用户'})

        with mock.patch('auth.random.choice', return_value='a'), \
                mock.patch.object(client.session, 'post', side_effect=fake_post), \
                mock.patch.object(client, '_profile', return_value={'nickname': '测试用户', 'user_id': 42}):
            result = client.poll()
        self.assertEqual(result['state'], 'success')
        self.assertEqual(result['cookies'].get('MUSIC_U'), 'fake-music-u')
        self.assertEqual(result['user']['nickname'], '测试用户')

    def test_render_qr_svg_has_white_background(self):
        data = auth.render_qr('https://music.163.com/test')
        self.assertTrue(data.startswith('data:image/svg+xml;base64,'))
        svg = base64.b64decode(data.split(',', 1)[1])
        self.assertIn(b'fill="#ffffff"', svg)


if __name__ == '__main__':
    unittest.main()
