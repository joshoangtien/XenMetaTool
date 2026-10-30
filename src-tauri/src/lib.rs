use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;

use tauri::{Manager, RunEvent};

pub const BACKEND_PORT: u16 = 18600;

struct Backend(Mutex<Option<Child>>);

/// Dev: run the Python backend from source with `uv`.
/// Release: run the bundled `xenmeta-backend` executable next to the app binary.
fn spawn_backend() -> std::io::Result<Child> {
  let mut cmd = if cfg!(debug_assertions) {
    let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../backend");
    let mut c = Command::new("uv");
    c.args(["run", "python", "-m", "app.main"]).current_dir(dir);
    c
  } else {
    let exe = std::env::current_exe()?;
    let name = if cfg!(windows) { "xenmeta-backend.exe" } else { "xenmeta-backend" };
    Command::new(exe.with_file_name(name))
  };
  cmd.env("XENMETA_PORT", BACKEND_PORT.to_string());

  #[cfg(windows)]
  {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    cmd.creation_flags(CREATE_NO_WINDOW);
  }

  cmd.spawn()
}

#[tauri::command]
fn backend_url() -> String {
  format!("http://127.0.0.1:{BACKEND_PORT}")
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
  let app = tauri::Builder::default()
    .plugin(tauri_plugin_opener::init())
    .plugin(tauri_plugin_clipboard_manager::init())
    .manage(Backend(Mutex::new(None)))
    .invoke_handler(tauri::generate_handler![backend_url])
    .setup(|app| {
      if cfg!(debug_assertions) {
        app.handle().plugin(
          tauri_plugin_log::Builder::default()
            .level(log::LevelFilter::Info)
            .build(),
        )?;
      }
      match spawn_backend() {
        Ok(child) => *app.state::<Backend>().0.lock().unwrap() = Some(child),
        Err(e) => log::error!("failed to start backend: {e}"),
      }
      Ok(())
    })
    .build(tauri::generate_context!())
    .expect("error while building tauri application");

  app.run(|handle, event| {
    if let RunEvent::Exit = event {
      if let Some(mut child) = handle.state::<Backend>().0.lock().unwrap().take() {
        let _ = child.kill();
      }
    }
  });
}
