use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;

use serde::Serialize;
use tauri::{Manager, RunEvent};

pub const BACKEND_PORT: u16 = 18600;

struct Backend(Mutex<Option<Child>>);

#[derive(Serialize)]
struct BackendConfig {
  url: String,
}

/// Dev: run the Python backend from source with `uv` (env = local, reads backend/.env).
/// Release: run the bundled `xenmeta-backend` sidecar next to the app binary (env = production).
fn spawn_backend(app: &tauri::AppHandle) -> std::io::Result<Child> {
  let mut cmd = if cfg!(debug_assertions) {
    let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../backend");
    let mut c = Command::new("uv");
    c.args(["run", "python", "-m", "app.main"]).current_dir(dir);
    c
  } else {
    let exe = std::env::current_exe()?;
    let name = if cfg!(windows) {
      "xenmeta-backend.exe"
    } else {
      "xenmeta-backend"
    };
    let mut c = Command::new(exe.with_file_name(name));
    // user data (DB, local secret key) lives in the OS app-data dir, never next to the binary
    if let Ok(dir) = app.path().app_data_dir() {
      c.env("XENMETA_DATA_DIR", dir);
    }
    c.env("XENMETA_ENV", "production");
    // desktop: key file in app-data, created on first launch (owner-only permissions)
    c.env("XENMETA_SECRET_KEY_AUTOGEN", "true");
    // single-user install: the first account created becomes admin; no SMTP on a desktop
    c.env("XENMETA_FIRST_USER_ADMIN", "true");
    c.env("XENMETA_MAIL_BACKEND", "disabled");
    c
  };
  cmd
    .env("XENMETA_HOST", "127.0.0.1")
    .env("XENMETA_PORT", BACKEND_PORT.to_string())
    .env(
      "XENMETA_CORS_ORIGINS",
      "http://localhost:5173,tauri://localhost,http://tauri.localhost",
    );

  #[cfg(windows)]
  {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    cmd.creation_flags(CREATE_NO_WINDOW);
  }

  cmd.spawn()
}

/// Users sign in with their own account (sessions issued by the backend), so the shell hands out
/// only the address — never a credential.
#[tauri::command]
fn backend_config() -> BackendConfig {
  BackendConfig {
    url: format!("http://127.0.0.1:{BACKEND_PORT}"),
  }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
  let app = tauri::Builder::default()
    .plugin(tauri_plugin_opener::init())
    .plugin(tauri_plugin_clipboard_manager::init())
    .manage(Backend(Mutex::new(None)))
    .invoke_handler(tauri::generate_handler![backend_config])
    .setup(|app| {
      if cfg!(debug_assertions) {
        app.handle().plugin(
          tauri_plugin_log::Builder::default()
            .level(log::LevelFilter::Info)
            .build(),
        )?;
      }
      match spawn_backend(app.handle()) {
        Ok(child) => *app.state::<Backend>().0.lock().unwrap() = Some(child),
        Err(e) => log::error!("failed to start backend: {e}"),
      }
      Ok(())
    })
    .build(tauri::generate_context!())
    .expect("error while building tauri application");

  app.run(|handle, event| {
    if let RunEvent::Exit = event
      && let Some(mut child) = handle.state::<Backend>().0.lock().unwrap().take()
    {
      let _ = child.kill();
    }
  });
}
