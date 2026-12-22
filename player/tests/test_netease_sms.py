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


def decrypt_eapi(params):
    cipher = Cipher(algorithms.AES(auth._NE_EAPI_KEY), modes.ECB()).decryptor()
    raw = cipher.update(bytes.fromhex(params)) + cipher.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    return (unpadder.update(raw) + unpadder.finalize()).decode('utf-8')


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload


class NeteaseEapiTests(unittest.TestCase):
    def test_eapi_params_are_valid_encrypted_envelope(self):
        path = '/api/w/login/cellphone'
        payload = {'phone': '13800000000', 'captcha': '123456', 'countrycode': '86'}
        params = auth.netease_eapi_params(path, payload)
        self.assertEqual(params, params.upper())
        self.assertRegex(params, r'^[0-9A-F]+$')
        text = json.dumps(payload, separators=(',', ':'), ensure_ascii=False)
        import hashlib
        digest = hashlib.md5(f'nobody{path}use{text}md5forencrypt'.encode()).hexdigest()
        self.assertEqual(decrypt_eapi(params), f'{path}-36cd479b6b5-{text}-36cd479b6b5-{digest}')

    def test_send_sms_uses_middle_eapi_endpoint_and_fields(self):
        client = auth.NeteaseSMSLogin()
        calls = []

        def fake_post(url, data=None, headers=None, timeout=None):
            calls.append((url, data, headers, timeout))
            return FakeResponse({'code': 200, 'message': 'ok'})

        with mock.patch.object(client.session, 'post', side_effect=fake_post):
            result = client.send('138 0000 0000')
        self.assertEqual(result['state'], 'sent')
        self.assertEqual(len(calls), 1)
        url, data, headers, timeout = calls[0]
        self.assertEqual(url, 'https://music.163.com/eapi/middle/captcha/sent/v1')
        self.assertEqual(headers['Cookie'], 'os=pc; appver=2.9.7')
        self.assertEqual(timeout, 15)
        envelope = decrypt_eapi(data['params'])
        path = '/api/middle/captcha/sent/v1'
        payload = envelope.split('-36cd479b6b5-')[1]
        self.assertEqual(json.loads(payload), {
            'ctcode': '86', 'secrete': 'music_middleuser_pclogin',
            'cellphone': '13800000000', 'scene': '0',
        })
        self.assertTrue(envelope.startswith(path + '-36cd479b6b5-'))

    def test_login_uses_phone_eapi_endpoint_and_saves_cookies(self):
        client = auth.NeteaseSMSLogin()
        calls = []

        def fake_post(url, data=None, headers=None, timeout=None):
            calls.append((url, data))
            client.session.cookies.set('MUSIC_U', 'fake-session', domain='music.163.com', path='/')
            return FakeResponse({'code': 200, 'profile': {'nickname': '测试用户', 'userId': 42}})

        with mock.patch.object(client.session, 'post', side_effect=fake_post):
            result = client.login('13800000000', '123456')
        self.assertEqual(result['state'], 'success')
        self.assertEqual(result['cookies'].get('MUSIC_U'), 'fake-session')
        self.assertEqual(result['user']['nickname'], '测试用户')
        self.assertEqual(len(calls), 1)
        url, data = calls[0]
        self.assertEqual(url, 'https://music.163.com/eapi/w/login/cellphone')
        envelope = decrypt_eapi(data['params'])
        payload = json.loads(envelope.split('-36cd479b6b5-')[1])
        self.assertEqual(payload, {
            'type': '1', 'https': 'true', 'phone': '13800000000',
            'countrycode': '86', 'captcha': '123456', 'remember': 'true',
            'secureCaptcha': '',
        })

    def test_upstream_msg_field_is_not_dropped(self):
        client = auth.NeteaseSMSLogin()
        with mock.patch.object(client.session, 'post',
                               return_value=FakeResponse({'code': 8821, 'msg': '请切换其他登录方式或升级新版本再试'})):
            result = client.send('13800000000')
        self.assertEqual(result['state'], 'failed')
        self.assertIn('请切换其他登录方式或升级新版本再试', result['message'])
        with mock.patch.object(client.session, 'post',
                               return_value=FakeResponse({'code': 503, 'msg': '验证码错误'})):
            result = client.login('13800000000', '000000')
        self.assertEqual(result['state'], 'failed')
        self.assertEqual(result['message'], '验证码错误')


if __name__ == '__main__':
    unittest.main()
