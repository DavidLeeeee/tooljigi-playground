//! The desktop shell: starts the Python server (sidecar), hands the screen its port and token,
//! and owns what only the OS can do: tray icon, global kill-switch shortcut, notifications.
//! No data and no permission logic lives here (AI-Docs/01).

mod sidecar;

use std::path::PathBuf;
use std::sync::Arc;

use serde::Serialize;
use tauri::menu::{Menu, MenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{Emitter, Manager, RunEvent, State};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};

use sidecar::Sidecar;

const KILL_SHORTCUT: (Modifiers, Code) = (Modifiers::CONTROL.union(Modifiers::ALT), Code::KeyK);

#[derive(Serialize)]
struct ServerInfo {
    port: u16,
    token: String,
}

/// The server writes its data under %LOCALAPPDATA%\tooljigi-playground (playground_core.paths).
fn stop_file() -> Option<PathBuf> {
    dirs::data_local_dir().map(|d| d.join("tooljigi-playground").join("policy").join("STOP"))
}

fn write_stop_file() -> Result<(), String> {
    let path = stop_file().ok_or("no local data folder")?;
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    std::fs::write(&path, b"").map_err(|e| e.to_string())
}

#[tauri::command]
async fn server_info(sidecar: State<'_, Arc<Sidecar>>) -> Result<ServerInfo, String> {
    let sidecar = sidecar.inner().clone();
    let port = tauri::async_runtime::spawn_blocking(move || sidecar.wait_ready(std::time::Duration::from_secs(90)))
        .await
        .map_err(|e| e.to_string())??;
    Ok(ServerInfo { port, token: TOKEN.get().cloned().unwrap_or_default() })
}

/// The start token, made once per app run and given to the server on stdin.
static TOKEN: std::sync::OnceLock<String> = std::sync::OnceLock::new();

/// Kill switch without the server: tooljigi's kill_switch gate checks this file on every call.
#[tauri::command]
fn force_stop() -> Result<(), String> {
    write_stop_file()
}

#[tauri::command]
fn sidecar_log(sidecar: State<'_, Arc<Sidecar>>) -> Vec<String> {
    sidecar.log_tail(300)
}

fn show_main(app: &tauri::AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn kill_switch(app: &tauri::AppHandle) {
    let _ = write_stop_file();
    let _ = app.emit("kill-switch-pressed", ());
}

pub fn run() {
    let token = sidecar::new_token();
    let _ = TOKEN.set(token.clone());

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_notification::init())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, shortcut, event| {
                    if event.state() == ShortcutState::Pressed
                        && shortcut.matches(KILL_SHORTCUT.0, KILL_SHORTCUT.1)
                    {
                        kill_switch(app);
                    }
                })
                .build(),
        )
        .invoke_handler(tauri::generate_handler![server_info, force_stop, sidecar_log])
        .setup(move |app| {
            let sidecar = Arc::new(Sidecar::start(app.handle(), &token)?);
            app.manage(sidecar);

            if let Err(err) = app
                .global_shortcut()
                .register(Shortcut::new(Some(KILL_SHORTCUT.0), KILL_SHORTCUT.1))
            {
                eprintln!("kill-switch shortcut not registered: {err}");
            }

            let open = MenuItem::with_id(app, "open", "열기", true, None::<&str>)?;
            let stop = MenuItem::with_id(app, "stop", "■ 비상정지 (Ctrl+Alt+K)", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "종료", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&open, &stop, &quit])?;
            let mut tray = TrayIconBuilder::new()
                .tooltip("tooljigi-playground")
                .menu(&menu)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "open" => show_main(app),
                    "stop" => kill_switch(app),
                    "quit" => app.exit(0),
                    _ => {}
                });
            if let Some(icon) = app.default_window_icon() {
                tray = tray.icon(icon.clone());
            }
            tray.build(app)?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building tooljigi-playground");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(sidecar) = handle.try_state::<Arc<Sidecar>>() {
                sidecar.stop();
            }
        }
    });
}
