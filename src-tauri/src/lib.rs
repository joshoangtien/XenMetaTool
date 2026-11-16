use std::path::PathBuf;
use std::process::Command;

use serde::{Deserialize, Serialize};
use tauri::ipc::CapabilityBuilder;
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

/// Server XenMetaTool mặc định (NUC qua Cloudflare Tunnel).
pub const DEFAULT_SERVER: &str = "https://shop.xenmeta.com";

#[derive(Serialize)]
struct BackendConfig {
  url: String,
}

#[derive(Deserialize)]
struct ServerFile {
  url: String,
}

/// Chỉ nhận https (hoặc http tới máy cục bộ khi phát triển), bỏ dấu `/` cuối.
fn normalize_server(raw: &str) -> Option<String> {
  let url = raw.trim().trim_end_matches('/');
  let local = url.starts_with("http://localhost") || url.starts_with("http://127.0.0.1");
  let ok = (url.starts_with("https://") || local)
    && url.len() > "https://".len()
    && !url.contains(char::is_whitespace)
    && !url[8..].contains(['/', '?', '#']);
  ok.then(|| url.to_string())
}

/// Server desktop kết nối tới: biến môi trường XENMETA_SERVER_URL → file `server.json`
/// trong thư mục cấu hình của app ({"url": "https://…"}) → mặc định.
fn server_url(app: &tauri::AppHandle) -> String {
  if let Some(url) = std::env::var("XENMETA_SERVER_URL")
    .ok()
    .as_deref()
    .and_then(normalize_server)
  {
    return url;
  }
  if let Ok(dir) = app.path().app_config_dir()
    && let Ok(text) = std::fs::read_to_string(dir.join("server.json"))
    && let Ok(file) = serde_json::from_str::<ServerFile>(&text)
    && let Some(url) = normalize_server(&file.url)
  {
    return url;
  }
  DEFAULT_SERVER.to_string()
}

/// Desktop là cửa sổ đăng nhập vào server XenMetaTool (giống hệt bản web: cùng giao diện, tài khoản,
/// phân quyền). Shell chỉ trả về địa chỉ server — không bao giờ trao credential.
#[tauri::command]
fn backend_config(app: tauri::AppHandle) -> BackendConfig {
  BackendConfig {
    url: server_url(&app),
  }
}

/// Account ids come from the backend as hex; anything else must not reach a path.
fn is_profile_id(id: &str) -> bool {
  !id.is_empty() && id.len() <= 64 && id.chars().all(|c| c.is_ascii_alphanumeric())
}

fn profile_dir(app: &tauri::AppHandle, id: &str) -> Result<PathBuf, String> {
  if !is_profile_id(id) {
    return Err("invalid account id".into());
  }
  let root = app.path().app_data_dir().map_err(|e| e.to_string())?;
  Ok(root.join("profiles").join(id))
}

fn chrome_path() -> Option<PathBuf> {
  let mut candidates: Vec<PathBuf> = Vec::new();
  if cfg!(windows) {
    for var in ["ProgramFiles", "ProgramFiles(x86)", "LocalAppData"] {
      if let Ok(base) = std::env::var(var) {
        candidates.push(PathBuf::from(base).join(r"Google\Chrome\Application\chrome.exe"));
      }
    }
  } else if cfg!(target_os = "macos") {
    candidates.push("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome".into());
  } else {
    for name in ["google-chrome", "google-chrome-stable", "chromium"] {
      candidates.push(PathBuf::from("/usr/bin").join(name));
    }
  }
  candidates.into_iter().find(|p| p.exists())
}

/// Opens Chrome with a folder of its own for this account, so its sign-in stays between visits and stays apart from
/// other accounts. It is an ordinary Chrome: same machine, same network, nothing disguised.
#[tauri::command]
fn open_account_profile(
  app: tauri::AppHandle,
  account_id: String,
  url: String,
) -> Result<(), String> {
  if !(url.starts_with("https://") || url.starts_with("http://")) {
    return Err("invalid url".into());
  }
  let dir = profile_dir(&app, &account_id)?;
  std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
  let chrome = chrome_path().ok_or("chrome_not_found")?;
  Command::new(chrome)
    .arg(format!("--user-data-dir={}", dir.display()))
    .args(["--no-first-run", "--no-default-browser-check"])
    .arg(url)
    .spawn()
    .map(drop)
    .map_err(|e| e.to_string())
}

/// A deleted account shouldn't leave its cookies on disk. A folder Chrome still has open is left for now.
#[tauri::command]
fn delete_account_profiles(app: tauri::AppHandle, account_ids: Vec<String>) {
  for id in account_ids {
    if let Ok(dir) = profile_dir(&app, &id) {
      let _ = std::fs::remove_dir_all(dir);
    }
  }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
  tauri::Builder::default()
    .plugin(tauri_plugin_opener::init())
    .plugin(tauri_plugin_clipboard_manager::init())
    .invoke_handler(tauri::generate_handler![
      backend_config,
      open_account_profile,
      delete_account_profiles
    ])
    .setup(|app| {
      if cfg!(debug_assertions) {
        app.handle().plugin(
          tauri_plugin_log::Builder::default()
            .level(log::LevelFilter::Info)
            .build(),
        )?;
      }
      let server = server_url(app.handle());
      // Mặc định (cả `pnpm dev`): mở thẳng server. Phát triển giao diện với backend trên máy:
      // đặt XENMETA_DEV_LOCAL=1 (trang từ Vite, /api proxy tới `pnpm backend` ở cổng 18600).
      let use_local =
        cfg!(debug_assertions) && std::env::var("XENMETA_DEV_LOCAL").is_ok_and(|v| v == "1");
      let url = if use_local {
        log::info!("XenMetaTool desktop → Vite cục bộ (XENMETA_DEV_LOCAL=1)");
        WebviewUrl::App("index.html".into())
      } else {
        // chỉ đúng domain server được gọi lệnh desktop (mở Chrome theo tài khoản, copy)
        app.add_capability(
          CapabilityBuilder::new("server")
            .remote(format!("{server}/*"))
            .window("main")
            .permission("core:default")
            .permission("opener:default")
            .permission("clipboard-manager:allow-write-text"),
        )?;
        log::info!("XenMetaTool desktop → {server}");
        WebviewUrl::External(server.parse()?)
      };
      WebviewWindowBuilder::new(app, "main", url)
        .title("XenMetaTool")
        .inner_size(1280.0, 800.0)
        .min_inner_size(900.0, 600.0)
        .resizable(true)
        .build()?;
      Ok(())
    })
    .run(tauri::generate_context!())
    .expect("error while running tauri application");
}

#[cfg(test)]
mod tests {
  use super::{is_profile_id, normalize_server};

  #[test]
  fn server_url_must_be_https_origin() {
    assert_eq!(
      normalize_server(" https://shop.xenmeta.com/ ").as_deref(),
      Some("https://shop.xenmeta.com")
    );
    assert_eq!(
      normalize_server("http://localhost:3401").as_deref(),
      Some("http://localhost:3401")
    );
    for bad in [
      "",
      "http://shop.xenmeta.com",
      "javascript:alert(1)",
      "file:///etc",
      "https://a.com/path",
      "https://a.com?x",
      "https://",
      "https://a b.com",
    ] {
      assert!(normalize_server(bad).is_none(), "{bad}");
    }
  }

  #[test]
  fn profile_ids_cannot_leave_the_profiles_folder() {
    assert!(is_profile_id("90f390a2795c"));
    for bad in [
      "",
      "..",
      "../x",
      r"..\x",
      "a/b",
      "a b",
      "a.b",
      &"a".repeat(65),
    ] {
      assert!(!is_profile_id(bad), "{bad}");
    }
  }
}
