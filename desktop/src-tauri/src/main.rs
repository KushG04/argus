mod login;
use login::Login;
mod permissions;
mod profiles;
use serde_json::{json, Value};
use std::{
    io::{BufRead, BufReader, Write},
    process::{Child, Command, Stdio},
    sync::Mutex,
    thread,
    time::Duration,
};
use tauri::{
    ipc::Channel,
    menu::{Menu, MenuItem},
    tray::TrayIconBuilder,
    AppHandle, Manager,
};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, ShortcutState};

#[derive(Default)]
struct Engine {
    frames: Option<Channel<()>>,
    notified: bool,
    background: bool,
    child: Option<Child>,
    latest: Value,
    serial: u64,
    settings: Value,
    login: Login,
    keys: Vec<String>,
    permissions: permissions::Permissions,
}
impl Engine {
    fn menu_bar_only(&self) -> bool {
        self.settings["menuBarOnly"] == true || self.login.registered()
    }

    fn hidden_in_menu_bar(&self) -> bool {
        self.background && self.menu_bar_only()
    }

    // Limit the number of outstanding frame notifications to one. The next
    // snapshot reads the newest frame regardless of how long rendering took.
    fn replace_frame(&mut self, frame: Value) -> Option<Channel<()>> {
        self.latest = frame;
        if self.notified || self.background {
            return None;
        }
        let channel = self.frames.clone()?;
        self.notified = true;
        Some(channel)
    }

    fn set_background(&mut self, background: bool) {
        if self.background == background {
            return;
        }
        self.background = background;
        self.notified = false;
        if let Some(input) = self.child.as_mut().and_then(|p| p.stdin.as_mut()) {
            let command = if background {
                "background"
            } else {
                "foreground"
            };
            let _ = writeln!(input, "1 {command}");
        }
    }
}

type Shared = Mutex<Engine>;
fn state(app: &AppHandle) -> &Shared {
    app.state::<Shared>().inner()
}
fn stop(e: &mut Engine) {
    e.permissions.clear_notice();
    e.serial += 1;
    e.latest = json!({"state":"off"});
    if let Some(mut child) = e.child.take() {
        if let Some(mut input) = child.stdin.take() {
            let _ = writeln!(input, "1 stop");
        }
        for _ in 0..40 {
            if let Ok(Some(_)) = child.try_wait() {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}
fn settings(value: &Value) -> Result<(u64, u64, &str), String> {
    if value.get("menuBarOnly").is_some_and(|v| !v.is_boolean()) {
        return Err("Invalid menu bar setting".into());
    }
    if !matches!(value["shortcuts"].as_str(), Some("standard" | "alternate")) {
        return Err("Invalid shortcuts".into());
    }
    match (
        value["camera"].as_u64(),
        value["fps"].as_u64(),
        value["mode"].as_str(),
    ) {
        (Some(c @ 0..=9), Some(f @ (15 | 30 | 60)), Some(m @ ("absolute" | "relative"))) => {
            Ok((c, f, m))
        }
        _ => Err("Invalid tracking settings".into()),
    }
}
#[tauri::command]
fn control(app: AppHandle, action: String) -> Result<(), String> {
    dispatch(app, action, None)
}

fn dispatch(app: AppHandle, action: String, session: Option<u64>) -> Result<(), String> {
    let mut e = state(&app).lock().unwrap();
    if session.is_some_and(|id| id != e.serial) {
        return Ok(());
    }
    match action.as_str() {
        "stop" => stop(&mut e),
        "start" | "start_control" | "calibrate" if e.child.is_none() => {
            let mut enable = action == "start_control";
            if enable && e.keys.len() != 2 {
                return Err("Emergency shortcut unavailable".into());
            }
            let (camera, fps, mode) = settings(&e.settings)?;
            let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../engine");
            if !root.join("hand.task").exists() {
                return Err("Missing engine/hand.task".into());
            }
            let mut child = Command::new(root.join(".venv/bin/python"))
                .current_dir(root)
                .args([
                    "-u",
                    "-m",
                    "argus_engine.desktop",
                    &camera.to_string(),
                    &fps.to_string(),
                    mode,
                    &profiles::validate(&e.settings)?.to_string(),
                    if enable { "start" } else { &action },
                    if e.background { "2" } else { "30" },
                ])
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .spawn()
                .map_err(|err| format!("Python engine unavailable: {err}"))?;
            let output = child.stdout.take().unwrap();
            e.child = Some(child);
            e.latest = json!({"state":"starting"});
            e.serial += 1;
            let id = e.serial;
            let handle = app.clone();
            thread::spawn(move || {
                for line in BufReader::new(output).lines().map_while(Result::ok) {
                    let Ok(msg) = serde_json::from_str::<Value>(&line) else {
                        continue;
                    };
                    if msg["version"] != 1
                        || !matches!(
                            msg["state"].as_str(),
                            Some("calibrating" | "preview" | "active" | "arming" | "error")
                        )
                    {
                        continue;
                    }
                    let mut s = state(&handle).lock().unwrap();
                    if s.serial != id {
                        return;
                    }
                    // Consume the shortcut request on the first frame only.
                    // Never carry it across a stop, error or camera restart.
                    let activate = std::mem::take(&mut enable) && msg["state"] == "preview";
                    let channel = s.replace_frame(msg);
                    drop(s);
                    if let Some(channel) = channel {
                        let _ = channel.send(());
                    }
                    if activate {
                        let app = handle.clone();
                        let _ = handle.run_on_main_thread(move || {
                            if dispatch(app.clone(), "activate".into(), Some(id)).is_err() {
                                show(&app);
                            }
                        });
                    }
                }
                let mut s = state(&handle).lock().unwrap();
                if s.serial == id {
                    let error = s.latest["error"].clone();
                    let success = s
                        .child
                        .as_mut()
                        .and_then(|c| c.wait().ok())
                        .is_some_and(|r| r.success());
                    s.child = None;
                    s.latest = if error.is_string() {
                        json!({"state":"error","error":error})
                    } else if success {
                        json!({"state":"off"})
                    } else {
                        json!({"state":"error","error":"Engine exited. Check camera permissions and engine installation."})
                    };
                }
            });
        }
        "pause" | "activate" => {
            if action == "activate" && (e.latest["state"] != "preview" || e.keys.len() != 2) {
                return Err("Preview and emergency shortcut must be available".into());
            }
            if action == "activate" {
                let session = e.serial;
                drop(e);
                let mut checked = permissions::Permissions::default();
                let allowed = checked.activate();
                e = state(&app).lock().unwrap();
                if e.serial != session || e.latest["state"] != "preview" {
                    return Err("Preview changed. Enable control again.".into());
                }
                e.permissions = checked;
                if !allowed {
                    drop(e);
                    show(&app);
                    return Ok(());
                }
            }
            let input = e
                .child
                .as_mut()
                .and_then(|p| p.stdin.as_mut())
                .ok_or("Camera is off")?;
            writeln!(input, "1 {action}").map_err(|err| err.to_string())?;
        }
        _ => return Err("Command unavailable".into()),
    }
    Ok(())
}
#[tauri::command]
fn watch_frames(app: AppHandle, frames: Channel<()>) {
    let mut e = state(&app).lock().unwrap();
    e.frames = Some(frames);
    e.notified = false;
}

#[tauri::command]
fn status(app: AppHandle) -> Value {
    let mut e = state(&app).lock().unwrap();
    e.notified = false;
    let access = e.permissions.status();
    json!({"login":e.login.label(),"permissions":access,"frame":e.latest,"settings":e.settings,"keys":e.keys})
}
#[tauri::command]
fn configure(app: AppHandle, value: Value) -> Result<(), String> {
    settings(&value)?;
    profiles::validate(&value)?;
    let mut e = state(&app).lock().unwrap();
    if e.child.is_some() {
        // Menu bar behavior is independent of the running camera and profile.
        let mut allowed = e.settings.clone();
        allowed["menuBarOnly"] = value["menuBarOnly"].clone();
        if value != allowed {
            return Err("Stop camera before editing".into());
        }
    }
    let dir = app.path().app_config_dir().map_err(|e| e.to_string())?;
    std::fs::create_dir_all(&dir)
        .and_then(|_| std::fs::write(dir.join("tracking.json"), value.to_string()))
        .map_err(|e| e.to_string())?;
    e.settings = value;
    Ok(())
}
#[tauri::command]
fn set_login(app: AppHandle, enable: bool) -> Result<(), String> {
    let updated = Login::configure(enable)?;
    state(&app).lock().unwrap().login = updated;
    Ok(())
}

const TRAY_ID: &str = "argus";

#[tauri::command]
fn restore_menu_icon(app: AppHandle) -> Result<(), String> {
    let tray = app
        .tray_by_id(TRAY_ID)
        .ok_or("Menu bar item unavailable. Reopen Argus.")?;
    // Recreate the native item only on request. The Tauri handle retains the
    // menu, template image and callbacks. Respect macOS visibility controls.
    tray.set_visible(false).map_err(|e| e.to_string())?;
    tray.set_visible(true).map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
fn reveal_app() -> Result<(), String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let bundle = exe
        .ancestors()
        .find(|p| p.extension().is_some_and(|s| s == "app"))
        .ok_or("Run the built Argus.app to reveal its location.")?;
    let status = Command::new("/usr/bin/open")
        .arg("-R")
        .arg(bundle)
        .status()
        .map_err(|e| e.to_string())?;
    if status.success() {
        Ok(())
    } else {
        Err("Could not reveal Argus.app in Finder.".into())
    }
}

#[tauri::command]
fn permission(kind: String) -> Result<(), String> {
    if !matches!(kind.as_str(), "Camera" | "Accessibility" | "ListenEvent") {
        return Err("Unknown permission".into());
    }
    Command::new("/usr/bin/open")
        .arg(format!(
            "x-apple.systempreferences:com.apple.preference.security?Privacy_{kind}"
        ))
        .status()
        .map_err(|e| e.to_string())?;
    Ok(())
}
fn show(app: &AppHandle) {
    let restore_dock = {
        let mut e = state(app).lock().unwrap();
        let restore = e.hidden_in_menu_bar();
        e.set_background(false);
        restore
    };
    if restore_dock {
        let _ = app.set_activation_policy(tauri::ActivationPolicy::Regular);
    }
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}
fn toggle_action(current: &str, shortcut: bool, hidden: bool) -> Option<&'static str> {
    match current {
        "active" | "arming" if shortcut && hidden => Some("stop"),
        "active" | "arming" => Some("pause"),
        "preview" => Some("activate"),
        "off" | "error" => Some(if shortcut { "start_control" } else { "start" }),
        "starting" if shortcut => Some("stop"),
        _ => None,
    }
}

fn toggle(app: &AppHandle, shortcut: bool) {
    let (action, session) = {
        let e = state(app).lock().unwrap();
        (
            toggle_action(
                e.latest["state"].as_str().unwrap_or(""),
                shortcut,
                e.hidden_in_menu_bar(),
            ),
            e.serial,
        )
    };
    if let Some(action) = action {
        if dispatch(app.clone(), action.into(), Some(session)).is_err() {
            show(app);
        }
    } else {
        show(app);
    }
}
fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .manage(Shared::default())
        .invoke_handler(tauri::generate_handler![
            watch_frames,
            control,
            status,
            configure,
            set_login,
            login::open_login_items,
            reveal_app,
            restore_menu_icon,
            permission,
        ])
        .setup(|app| {
            let config = std::fs::read(app.path().app_config_dir()?.join("tracking.json"))
                .ok()
                .and_then(|b| serde_json::from_slice(&b).ok())
                .map(profiles::migrate)
                .filter(|v| settings(v).is_ok() && profiles::validate(v).is_ok())
                .unwrap_or_else(|| {
                    profiles::migrate(
                        json!({"camera":0,"fps":30,"mode":"absolute","shortcuts":"standard"}),
                    )
                });
            let alternate = config["shortcuts"] == "alternate";
            {
                let mut s = state(app.handle()).lock().unwrap();
                s.settings = config;
                s.login = Login::read();
                s.latest = json!({"state":"off"});
            }
            for key in if alternate {
                ["Command+Option+K", "Command+Option+G"]
            } else {
                ["Command+Shift+Escape", "Command+Shift+G"]
            } {
                if app
                    .global_shortcut()
                    .on_shortcut(key, move |a, _, event| {
                        if event.state() == ShortcutState::Pressed {
                            if !key.ends_with("G") {
                                let _ = control(a.clone(), "stop".into());
                            } else {
                                toggle(a, true)
                            }
                        }
                    })
                    .is_ok()
                {
                    state(app.handle()).lock().unwrap().keys.push(key.into());
                }
            }
            let item =
                |id: &str, label: &str| MenuItem::with_id(app, id, label, true, None::<&str>);
            let open = item("open", "Open Argus")?;
            let tracking = item("toggle", "Start camera")?;
            let end = item("stop", "Stop camera")?;
            let quit = item("quit", "Quit Argus")?;
            let menu = Menu::with_items(app, &[&open, &tracking, &end, &quit])?;
            let tray = TrayIconBuilder::with_id(TRAY_ID)
                .autosave_name("ArgusMenuBar")
                .tooltip("Argus")
                .icon_templated(tauri::include_image!("icons/menu.png"))
                .menu(&menu)
                .on_menu_event(|a, event| match event.id.as_ref() {
                    "open" => show(a),
                    "toggle" => toggle(a, false),
                    "stop" => {
                        let _ = control(a.clone(), "stop".into());
                    }
                    "quit" => a.exit(0),
                    _ => (),
                })
                .build(app)?;
            // Register the tray before hiding the dashboard so there is always
            // a route back to Settings, even if shortcut registration failed.
            let hidden = {
                let mut e = state(app.handle()).lock().unwrap();
                let hidden = e.menu_bar_only() && e.keys.len() == 2;
                e.set_background(hidden);
                hidden
            };
            if hidden {
                app.handle()
                    .set_activation_policy(tauri::ActivationPolicy::Accessory)?;
            } else {
                app.get_webview_window("main").unwrap().show()?;
            }
            let handle = app.handle().clone();
            thread::spawn(move || {
                if std::env::var_os("ARGUS_TRAY_DIAGNOSTICS").is_some() {
                    thread::sleep(Duration::from_secs(1));
                    let visible = tray.with_inner_tray_icon(|icon| {
                        icon.ns_status_item().map(|item| item.isVisible())
                    });
                    eprintln!(
                        "Argus menu bar: visible={visible:?} bounds={:?}",
                        tray.rect()
                    );
                }
                let mut previous = Value::Null;
                loop {
                    let current = state(&handle).lock().unwrap().latest["state"].clone();
                    if current != previous {
                        let _ = tracking.set_text(match current.as_str() {
                            Some("preview") => "Enable mouse control",
                            Some("active" | "arming") => "Pause mouse control",
                            Some("starting") => "Starting camera…",
                            Some("calibrating") => "Show calibration",
                            _ => "Start camera",
                        });
                        let _ = end.set_enabled(matches!(
                            current.as_str(),
                            Some("calibrating" | "preview" | "active" | "arming" | "starting")
                        ));
                        previous = current;
                    }
                    thread::sleep(Duration::from_millis(250));
                }
            });
            Ok(())
        })
        .on_window_event(|w, event| {
            if let tauri::WindowEvent::Focused(true) = event {
                // A user may have changed Login Items while Argus was inactive.
                let login = Login::read();
                state(w.app_handle()).lock().unwrap().login = login;
            }
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                if w.hide().is_err() {
                    return;
                }
                let hidden = {
                    let mut e = state(w.app_handle()).lock().unwrap();
                    e.set_background(true);
                    e.hidden_in_menu_bar()
                };
                if hidden {
                    let _ = w
                        .app_handle()
                        .set_activation_policy(tauri::ActivationPolicy::Accessory);
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("Argus startup failed")
        .run(|app, event| match event {
            tauri::RunEvent::ExitRequested { .. } => stop(&mut state(app).lock().unwrap()),
            tauri::RunEvent::Reopen { .. } => show(app),
            _ => (),
        });
}
#[test]
fn validate_config() {
    assert!(
        settings(&json!({"camera":1,"fps":60,"mode":"relative","shortcuts":"alternate"})).is_ok()
    );
    assert!(
        settings(&json!({"camera":-1,"fps":60,"mode":"relative","shortcuts":"alternate"})).is_err()
    );
    assert!(settings(&json!({"camera":0,"fps":0,"mode":"invalid"})).is_err());
}

#[test]
fn slow_dashboard_only_wakes_once_and_reads_newest_frame() {
    let mut s = Engine::default();
    s.frames = Some(Channel::new(|_| Ok(())));
    assert!(s.replace_frame(json!({"stamp":1})).is_some());
    for i in 2..100 {
        assert!(s.replace_frame(json!({"stamp":i})).is_none());
    }
    assert_eq!(s.latest["stamp"], 99);
    s.set_background(true);
    assert!(s.replace_frame(json!({"stamp":100})).is_none());
    s.set_background(false);
    assert!(s.replace_frame(json!({"stamp":101})).is_some());
}

#[test]
fn shortcut_enables_control_but_camera_menu_starts_preview_only() {
    assert_eq!(toggle_action("off", true, false), Some("start_control"));
    assert_eq!(toggle_action("off", false, false), Some("start"));
    assert_eq!(toggle_action("starting", true, false), Some("stop"));
    assert_eq!(toggle_action("preview", true, false), Some("activate"));
    assert_eq!(toggle_action("arming", true, false), Some("pause"));
    assert_eq!(toggle_action("active", true, false), Some("pause"));
    assert_eq!(toggle_action("calibrating", true, false), None);
}

#[test]
fn menu_bar_shortcut_only_stops_camera_when_hidden_and_enabled() {
    let mut e = Engine::default();
    e.settings = profiles::migrate(json!({}));
    e.set_background(true);
    assert!(!e.hidden_in_menu_bar());
    e.settings["menuBarOnly"] = json!(true);
    assert!(e.hidden_in_menu_bar());
    assert_eq!(toggle_action("off", true, true), Some("start_control"));
    assert_eq!(toggle_action("active", true, true), Some("stop"));
    assert_eq!(toggle_action("arming", true, true), Some("stop"));
    assert_eq!(toggle_action("preview", true, true), Some("activate"));
    assert_eq!(toggle_action("active", false, true), Some("pause"));
    e.set_background(false);
    assert!(!e.hidden_in_menu_bar());
}

#[test]
fn login_items_keep_argus_in_the_menu_bar_without_overwriting_preferences() {
    let mut e = Engine::default();
    e.settings = profiles::migrate(json!({}));
    e.set_background(true);
    for status in [
        Login::Off,
        Login::Missing,
        Login::Unsupported,
        Login::Enabled,
        Login::Approval,
    ] {
        e.login = status;
        assert_eq!(
            e.hidden_in_menu_bar(),
            matches!(status, Login::Enabled | Login::Approval)
        );
        assert_eq!(e.settings["menuBarOnly"], false);
    }
    e.login = Login::Off;
    assert!(!e.hidden_in_menu_bar());
    e.settings["menuBarOnly"] = json!(true);
    assert!(e.hidden_in_menu_bar());
}
