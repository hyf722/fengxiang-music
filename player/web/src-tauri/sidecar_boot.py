"""
桌面客户端的后端入口（被 Tauri 打包为 sidecar 资源）。
职责：把「占位符 app.py」变成真正可运行的 Flask 服务 —— 由启动时从安装目
录读取 _backend_real.py（构建期打进资源），并用同一份 Python 环境启动。

之所以不直接用 app.py：app.py 依赖同目录的 auth.py / sessions.py 与 musicdl，
桌面版把这些一起打进 resources/backend/，这里只负责把 sys.path 与 cwd 指过去。
"""
import os
import sys
from pathlib import Path


def main() -> None:
    exe_dir = Path(sys.argv[0]).resolve().parent
    backend = exe_dir / 'backend'
    if not backend.is_dir():
        backend = Path(__file__).resolve().parent / 'backend'

    if not (backend / 'app.py').exists():
        print('[nightdeck] backend/app.py 不存在，无法启动', file=sys.stderr)
        sys.exit(1)

    os.chdir(backend)
    sys.path.insert(0, str(backend))
    sys.path.insert(0, str(backend / 'libs'))

    # 复用 player/app.py 的 Flask app
    import app as backend_app  # noqa: E402

    backend_app.app.run(host='127.0.0.1', port=8765, threaded=True, debug=False)


if __name__ == '__main__':
    main()
