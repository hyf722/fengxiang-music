// Prevents an additional console window on Windows in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::Write;
use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::Manager;
use tauri::WebviewUrl;
use tauri::WebviewWindowBuilder;

struct Backend(Mutex<Option<Child>>);
const PORT: u16 = 8765;

/// 最简单的日志：每条都 flush，路径写到 exe 同目录；失败再退 LOCALAPPDATA。
/// 用绝对路径直接 open，避免任何目录创建带来的权限问题。
fn log(msg: &str) {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            candidates.push(dir.join("nightdeck.log"));
        }
    }
    if let Ok(base) = std::env::var("LOCALAPPDATA") {
        candidates.push(PathBuf::from(base).join("Nightdeck").join("nightdeck.log"));
    }
    candidates.push(PathBuf::from("nightdeck.log"));

    for path in candidates {
        if let Some(parent) = path.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(&path) {
            let _ = writeln!(f, "{msg}");
            let _ = f.flush();
            return;
        }
    }
}

fn port_open() -> bool {
    TcpStream::connect_timeout(
        &format!("127.0.0.1:{PORT}").parse().unwrap(),
        Duration::from_millis(300),
    )
    .is_ok()
}

fn wait_for_backend(deadline: Duration) -> bool {
    let start = Instant::now();
    while start.elapsed() < deadline {
        if port_open() {
            return true;
        }
        std::thread::sleep(Duration::from_millis(250));
    }
    false
}

fn backend_command() -> Option<(String, String, PathBuf)> {
    let exe_dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    let portable = exe_dir.join("runtime").join("python.exe");
    let app_py = exe_dir.join("app.py");

    if portable.exists() && app_py.exists() {
        return Some((portable.to_string_lossy().to_string(), app_py.to_string_lossy().to_string(), exe_dir));
    }
    let backend_dir = exe_dir.join("backend");
    let backend_app = backend_dir.join("app.py");
    if backend_app.exists() {
        for name in ["python", "python3"] {
            if Command::new(name).arg("--version").output().is_ok() {
                return Some((name.to_string(), backend_app.to_string_lossy().to_string(), backend_dir));
            }
        }
    }
    if app_py.exists() {
        for name in ["python", "python3"] {
            if Command::new(name).arg("--version").output().is_ok() {
                return Some((name.to_string(), app_py.to_string_lossy().to_string(), exe_dir));
            }
        }
    }
    None
}

fn spawn_backend() -> Option<Child> {
    if port_open() {
        log("backend already running, reuse");
        return None;
    }
    let Some((exe, app, cwd)) = backend_command() else {
        log("backend not found");
        return None;
    };
    log(&format!("spawning: {exe} {app}"));
    let mut cmd = Command::new(&exe);
    cmd.arg(&app).arg("--port").arg(PORT.to_string()).current_dir(&cwd);
    cmd.env("PYTHONIOENCODING", "utf-8");
    cmd.stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    match cmd.spawn() {
        Ok(child) => {
            log(&format!("spawned pid={}", child.id()));
            Some(child)
        }
        Err(err) => {
            log(&format!("spawn failed: {err}"));
            None
        }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    log("start");

    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .setup(|app| {
            log("setup begin");

            let child = spawn_backend();
            app.manage(Backend(Mutex::new(child)));
            let ready = wait_for_backend(Duration::from_secs(25));
            log(&format!("backend ready={ready}"));

            // 关键：先建一个可见的原生窗口作为兜底，确保用户不会看到"闪退"；
            // WebView 初始化失败时这个窗口仍然在，并显示错误提示。
            match WebviewWindowBuilder::new(
                app,
                "main",
                WebviewUrl::External(format!("http://127.0.0.1:{PORT}/").parse().unwrap()),
            )
            .title("夜航 · 无损音乐")
            .inner_size(1280.0, 800.0)
            .min_inner_size(960.0, 600.0)
            .center()
            .visible(true)
            .build()
            {
                Ok(_) => log("webview window created"),
                Err(err) => log(&format!("webview window failed: {err}")),
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                if let Some(state) = window.app_handle().try_state::<Backend>() {
                    if let Some(mut child) = state.0.lock().unwrap().take() {
                        let _ = child.kill();
                        log("backend killed");
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
