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
    """随机 key 被测试固定为 a*16 时，解开两层 AES-CBC 拿到明文 JSON。"""
    def dec(blob, key):
        raw = Cipher(algorithms.AES(key), modes.CBC(auth._NE_IV)).decryptor()
        padded = raw.update(blob) + raw.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        return unpadder.update(padded) + unpadder.finalize()
    inner = dec(base64.b64decode(params), secret)
    return dec(base64.b64decode(inner), auth._NE_NONCE).decode('utf-8')


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload


class NeteaseSmsLoginTests(unittest.TestCase):
    def test_weapi_envelope_includes_csrf_token(self):
        with mock.patch('auth.random.choice', return_value='a'):
            body = auth.netease_weapi({'phone': '13800000000'}, 'csrf-123')
        self.assertRegex(body['encSecKey'], r'^[0-9a-f]{256}$')
        self.assertEqual(json.loads(decrypt_weapi(body['params'])), {
            'phone': '13800000000', 'csrf_token': 'csrf-123',
        })

    def test_send_sms_uses_modern_weapi_payload_and_csrf_cookie(self):
        client = auth.NeteaseSMSLogin()
        client.session.cookies.set('__csrf', 'csrf-abc', domain='music.163.com', path='/')
        calls = []

        def fake_post(url, data=None, timeout=None):
            calls.append((url, data, timeout))
            return FakeResponse({'code': 200, 'message': 'ok'})

        with mock.patch('auth.random.choice', return_value='a'), \
                mock.patch.object(client.session, 'post', side_effect=fake_post):
            result = client.send('138 0000 0000')
        self.assertEqual(result['state'], 'sent')
        self.assertEqual(len(calls), 1)
        url, data, timeout = calls[0]
        self.assertEqual(url, 'https://music.163.com/weapi/sms/captcha/sent')
        self.assertEqual(timeout, 15)
        self.assertEqual(json.loads(decrypt_weapi(data['params'])), {
            'cellphone': '13800000000', 'ctcode': '86', 'csrf_token': 'csrf-abc',
        })
        self.assertIn('Chrome/126.0.0.0', client.session.headers['User-Agent'])
        self.assertEqual(client.session.headers['Referer'], 'https://music.163.com/')

    def test_login_uses_cellphone_weapi_with_boolean_remember_and_csrf(self):
        client = auth.NeteaseSMSLogin()
        calls = []

        def fake_post(url, data=None, timeout=None):
            calls.append((url, data))
            client.session.cookies.set('MUSIC_U', 'fake-session', domain='music.163.com', path='/')
            return FakeResponse({'code': 200, 'profile': {'nickname': '测试用户', 'userId': 42}})

        with mock.patch('auth.random.choice', return_value='a'), \
                mock.patch.object(client.session, 'post', side_effect=fake_post):
            result = client.login('13800000000', '123456')
        self.assertEqual(result['state'], 'success')
        self.assertEqual(result['cookies'].get('MUSIC_U'), 'fake-session')
        self.assertEqual(result['user']['nickname'], '测试用户')
        self.assertEqual(len(calls), 1)
        url, data = calls[0]
        self.assertEqual(url, 'https://music.163.com/weapi/login/cellphone')
        self.assertEqual(json.loads(decrypt_weapi(data['params'])), {
            'phone': '13800000000', 'countrycode': '86', 'captcha': '123456',
            'rememberLogin': True, 'csrf_token': '',
        })

    def test_upstream_msg_and_risk_errors_are_reported_clearly(self):
        client = auth.NeteaseSMSLogin()
        with mock.patch.object(client.session, 'post',
                               return_value=FakeResponse({'code': 8821, 'msg': '请切换其他登录方式或升级新版本再试'})):
            result = client.send('13800000000')
        self.assertEqual(result['state'], 'failed')
        self.assertIn('请切换其他登录方式或升级新版本再试', result['message'])
        with mock.patch.object(client.session, 'post',
                               return_value=FakeResponse({'code': 10004, 'message': '当前登录存在安全风险，请稍后再试'})):
            result = client.login('13800000000', '123456')
        self.assertEqual(result['state'], 'failed')
        self.assertIn('错误码 10004', result['message'])
        self.assertIn('Cookie 绑定', result['message'])
        with mock.patch.object(client.session, 'post',
                               return_value=FakeResponse({'code': 503, 'msg': '验证码错误'})):
            result = client.login('13800000000', '000000')
        self.assertEqual(result['state'], 'failed')
        self.assertEqual(result['message'], '验证码错误')


if __name__ == '__main__':
    unittest.main()
