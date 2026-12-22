import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'libs'))
sys.path.insert(0, str(ROOT / 'player'))

import auth
import sessions


class FakeResp:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, payload):
        self.headers = {}
        self.cookies = {}
        self._payload = payload

    def get(self, url, timeout=15):
        return FakeResp(self._payload)


class NeteaseCookieTests(unittest.TestCase):
    def test_netease_account_reads_profile_and_rejects_invalid_cookie(self):
        with mock.patch('auth.requests.Session', return_value=FakeSession({
            'profile': {'nickname': '测试用户', 'userId': 42, 'avatarUrl': 'https://example.invalid/a.jpg'},
        })):
            user = auth.netease_account({'MUSIC_U': 'fake'})
        self.assertEqual(user['nickname'], '测试用户')
        self.assertEqual(user['user_id'], 42)
        with mock.patch('auth.requests.Session', return_value=FakeSession({'profile': None})):
            with self.assertRaises(ValueError):
                auth.netease_account({'MUSIC_U': 'expired'})

    def test_import_only_music_u_validates_then_saves(self):
        with mock.patch('sessions.auth.netease_account', return_value={
                'nickname': '测试用户', 'user_id': 42, 'avatar': ''}) as verify, \
                mock.patch('sessions.save_session') as save:
            result = sessions.import_credential('u1', 'netease', {'MUSIC_U': 'A' * 60})
        verify.assert_called_once_with({'MUSIC_U': 'A' * 60})
        save.assert_called_once_with('u1', 'netease', {'MUSIC_U': 'A' * 60},
                                     {'nickname': '测试用户', 'user_id': 42, 'avatar': ''})
        self.assertEqual(result['state'], 'success')
        self.assertEqual(result['fields'], ['MUSIC_U'])
        self.assertIn('测试用户', result['message'])

    def test_import_accepts_lowercase_key_and_optional_csrf(self):
        with mock.patch('sessions.auth.netease_account', return_value={'nickname': 'N', 'user_id': 1}) as verify, \
                mock.patch('sessions.save_session'):
            sessions.import_credential('u1', 'netease', {'music_u': 'token-value', '__csrf': 'csrf-value'})
        verify.assert_called_once_with({'MUSIC_U': 'token-value', '__csrf': 'csrf-value'})

    def test_import_without_music_u_fails_before_saving(self):
        with mock.patch('sessions.save_session') as save:
            with self.assertRaises(ValueError):
                sessions.import_credential('u1', 'netease', {'__csrf': 'only-csrf'})
        save.assert_not_called()


if __name__ == '__main__':
    unittest.main()
