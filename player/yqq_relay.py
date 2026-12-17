'''
Function:
    Relay y.qq.com's WeChat login redirect to this local player, so the token exchange
    happens on our backend (the token never shows up in the URL the user sees).

    WeChat only redirects to a URL whose domain is registered under QQ Music's appid
    (wx2b878669d2ea531c) -- that is y.qq.com, not localhost. So the QR still has to hand
    the user to y.qq.com/m/login/redirect.html?login_type=2&surl=<this local callback>,
    and this page runs the same handshake y.qq.com runs, then forwards the credential here.

Usage:
    python yqq_relay.py            # serve on 127.0.0.1:8766
    python app.py --port 8765      # the player itself
'''
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import sys
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.normpath(os.path.join(_HERE, '..', 'libs'))):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import requests

PLAYER = 'http://127.0.0.1:8765'
QQ_LOGIN_SERVER = 'https://u.y.qq.com/cgi-bin/musicu.fcg'
QQMUSIC_WX_APPID = 'wx2b878669d2ea531c'

PAGE = '''<!doctype html><meta charset="utf-8"><title>微信登录中转</title>
<body style="font-family:system-ui;background:#0b0b0d;color:#ece2d0;display:grid;place-items:center;height:100vh;margin:0">
<div style="text-align:center;max-width:420px">
  <h1 style="font-size:18px;letter-spacing:.28em">正在完成微信登录</h1>
  <p id="msg" style="color:#a99f8e;font-size:13px;line-height:1.7">正在把微信授权码换成 QQ音乐凭证…</p>
  <a href="http://127.0.0.1:8765/" style="color:#c8a15a;font-size:13px">回到播放器 →</a>
</div>
<script>
const code = new URLSearchParams(location.search).get('code');
const msg = document.getElementById('msg');
async function run() {
  if (!code) { msg.textContent = '回调里没有 code，可能取消了授权。'; return; }
  try {
    const r = await fetch(PLAYER + '/api/wechat/complete', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code })
    });
    const j = await r.json();
    msg.textContent = j.state === 'success' ? '登录成功，凭证已写入本地播放器。' : ('失败：' + (j.message || ''));
    msg.style.color = j.state === 'success' ? '#7fd6b0' : '#b3273a';
  } catch (e) {
    msg.textContent = '无法连上播放器（8765 端口），请确认 python app.py 在运行。';
    msg.style.color = '#b3273a';
  }
}
run();
</script>'''.replace("PLAYER", repr(PLAYER))


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, body: str, status: int = 200):
        data = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        # y.qq.com 会带 ?login_type=2&code=xxx&state=... 跳回来
        self._send(PAGE)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'content-type')
        self.end_headers()


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    print(f'wechat relay -> http://127.0.0.1:{port}/callback  (player at {PLAYER})')
    ThreadingHTTPServer(('127.0.0.1', port), Relay).serve_forever()
