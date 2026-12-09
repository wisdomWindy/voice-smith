use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use tauri::Manager;

const SETTINGS_FILE: &str = "settings.json";

/// 关闭窗口时应用执行的行为。
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
pub enum CloseBehavior {
    /// 隐藏主窗口到系统托盘，进程与引擎继续运行。
    #[default]
    MinimizeToTray,
    /// 直接退出应用。
    Quit,
}

/// `settings.json` 的磁盘结构。字段可缺失，缺失时按默认值处理。
#[derive(Debug, Default, Deserialize, Serialize)]
struct SettingsFile {
    #[serde(default)]
    close_behavior: Option<CloseBehavior>,
}

/// 关闭行为的唯一权威值，由 `lib.rs` 通过 `manage` 注册到应用。
pub struct CloseBehaviorState(Mutex<CloseBehavior>);

impl Default for CloseBehaviorState {
    fn default() -> Self {
        Self(Mutex::new(CloseBehavior::default()))
    }
}

impl CloseBehaviorState {
    fn current(&self) -> CloseBehavior {
        match self.0.lock() {
            Ok(value) => *value,
            Err(error) => {
                eprintln!("VoiceSmith: 关闭行为状态不可用：{error}");
                CloseBehavior::default()
            }
        }
    }

    fn set(&self, next: CloseBehavior) -> Result<(), String> {
        let mut value = self
            .0
            .lock()
            .map_err(|error| format!("关闭行为状态不可用：{error}"))?;
        *value = next;
        Ok(())
    }
}

fn parse_close_behavior(raw: &str) -> CloseBehavior {
    match serde_json::from_str::<SettingsFile>(raw) {
        Ok(file) => file.close_behavior.unwrap_or_default(),
        Err(error) => {
            eprintln!("VoiceSmith: 解析设置文件失败：{error}");
            CloseBehavior::default()
        }
    }
}

fn load_close_behavior(path: &Path) -> CloseBehavior {
    match fs::read_to_string(path) {
        Ok(raw) => parse_close_behavior(&raw),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => CloseBehavior::default(),
        Err(error) => {
            eprintln!("VoiceSmith: 读取设置文件失败：{error}");
            CloseBehavior::default()
        }
    }
}

fn save_close_behavior(path: &Path, value: CloseBehavior) -> Result<(), String> {
    if let Some(dir) = path.parent() {
        fs::create_dir_all(dir).map_err(|error| format!("创建配置目录失败：{error}"))?;
    }
    let payload = SettingsFile {
        close_behavior: Some(value),
    };
    let text =
        serde_json::to_string_pretty(&payload).map_err(|error| format!("序列化设置失败：{error}"))?;
    fs::write(path, format!("{text}\n")).map_err(|error| format!("写入设置文件失败：{error}"))
}

fn settings_path(app: &tauri::AppHandle) -> Option<PathBuf> {
    app.path()
        .app_config_dir()
        .ok()
        .map(|dir| dir.join(SETTINGS_FILE))
}

/// 启动时把磁盘上的关闭行为载入内存；失败不阻塞启动。
pub fn restore_close_behavior(app: &tauri::AppHandle) {
    let Some(path) = settings_path(app) else {
        eprintln!("VoiceSmith: 无法定位应用配置目录，关闭行为使用默认值");
        return;
    };
    let behavior = load_close_behavior(&path);
    if let Err(error) = app.state::<CloseBehaviorState>().set(behavior) {
        eprintln!("VoiceSmith: {error}");
    }
}

/// 创建常驻托盘图标；双击图标恢复主窗口，右键弹出菜单。创建失败只记录日志。
pub fn create_tray(app: &tauri::AppHandle) {
    let Some(icon) = app.default_window_icon().cloned() else {
        eprintln!("VoiceSmith: 缺少默认窗口图标，托盘未创建");
        return;
    };
    let mut builder = tauri::tray::TrayIconBuilder::with_id("main-tray")
        .icon(icon)
        .tooltip("VoiceSmith")
        // Keep single left click inert: only the double click restores the window.
        .show_menu_on_left_click(false)
        .on_tray_icon_event(|tray, event| {
            if matches!(event, tauri::tray::TrayIconEvent::DoubleClick { .. }) {
                show_main_window(tray.app_handle());
            }
        })
        .on_menu_event(|app, event| match event.id().as_ref() {
            "tray-show" => show_main_window(app),
            "tray-quit" => app.exit(0),
            _ => {}
        });
    match tray_menu(app) {
        Ok(menu) => builder = builder.menu(&menu),
        Err(error) => eprintln!("VoiceSmith: 创建托盘菜单失败：{error}"),
    }
    if let Err(error) = builder.build(app) {
        eprintln!("VoiceSmith: 创建托盘图标失败：{error}");
    }
}

fn tray_menu(app: &tauri::AppHandle) -> tauri::Result<tauri::menu::Menu<tauri::Wry>> {
    let show = tauri::menu::MenuItemBuilder::with_id("tray-show", "显示主窗口").build(app)?;
    let quit = tauri::menu::MenuItemBuilder::with_id("tray-quit", "退出").build(app)?;
    tauri::menu::MenuBuilder::new(app)
        .items(&[&show, &quit])
        .build()
}

fn show_main_window(app: &tauri::AppHandle) {
    let Some(window) = app.get_webview_window("main") else {
        eprintln!("VoiceSmith: 未找到主窗口");
        return;
    };
    if let Err(error) = window.show() {
        eprintln!("VoiceSmith: 显示主窗口失败：{error}");
        return;
    }
    if let Err(error) = window.unminimize() {
        eprintln!("VoiceSmith: 还原主窗口失败：{error}");
    }
    if let Err(error) = window.set_focus() {
        eprintln!("VoiceSmith: 聚焦主窗口失败：{error}");
    }
}

/// 拦截窗口关闭：按当前关闭行为隐藏到托盘或退出应用。
pub fn handle_window_event(window: &tauri::Window, event: &tauri::WindowEvent) {
    let tauri::WindowEvent::CloseRequested { api, .. } = event else {
        return;
    };
    api.prevent_close();
    let behavior = window.app_handle().state::<CloseBehaviorState>().current();
    match behavior {
        CloseBehavior::MinimizeToTray => {
            if let Err(error) = window.hide() {
                eprintln!("VoiceSmith: 隐藏主窗口失败：{error}");
            }
        }
        CloseBehavior::Quit => window.app_handle().exit(0),
    }
}

#[tauri::command]
pub fn get_close_behavior(state: tauri::State<'_, CloseBehaviorState>) -> CloseBehavior {
    state.current()
}

#[tauri::command]
pub fn set_close_behavior(
    app: tauri::AppHandle,
    state: tauri::State<'_, CloseBehaviorState>,
    behavior: CloseBehavior,
) -> Result<(), String> {
    let Some(path) = settings_path(&app) else {
        return Err("无法定位应用配置目录".into());
    };
    save_close_behavior(&path, behavior)?;
    state.set(behavior)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    fn temp_settings_path(label: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|elapsed| elapsed.as_nanos())
            .unwrap_or(0);
        std::env::temp_dir()
            .join(format!("voicesmith-window-{label}-{nanos}"))
            .join(SETTINGS_FILE)
    }

    fn cleanup(path: &Path) {
        if let Some(dir) = path.parent() {
            let _ = fs::remove_dir_all(dir);
        }
    }

    #[test]
    fn parse_reads_known_values() {
        assert_eq!(
            parse_close_behavior(r#"{"close_behavior":"minimizeToTray"}"#),
            CloseBehavior::MinimizeToTray
        );
        assert_eq!(
            parse_close_behavior(r#"{"close_behavior":"quit"}"#),
            CloseBehavior::Quit
        );
    }

    #[test]
    fn parse_falls_back_on_corrupt_or_unknown() {
        assert_eq!(
            parse_close_behavior("not json"),
            CloseBehavior::MinimizeToTray
        );
        assert_eq!(parse_close_behavior("{}"), CloseBehavior::MinimizeToTray);
        assert_eq!(
            parse_close_behavior(r#"{"close_behavior":"ask"}"#),
            CloseBehavior::MinimizeToTray
        );
    }

    #[test]
    fn load_defaults_when_file_missing() {
        let path = temp_settings_path("missing");
        assert_eq!(load_close_behavior(&path), CloseBehavior::MinimizeToTray);
    }

    #[test]
    fn save_then_load_roundtrip() {
        let path = temp_settings_path("roundtrip");
        save_close_behavior(&path, CloseBehavior::Quit).expect("save quit");
        assert_eq!(load_close_behavior(&path), CloseBehavior::Quit);
        save_close_behavior(&path, CloseBehavior::MinimizeToTray).expect("save minimize");
        assert_eq!(
            load_close_behavior(&path),
            CloseBehavior::MinimizeToTray
        );
        cleanup(&path);
    }

    #[test]
    fn save_creates_missing_parent_directory() {
        let path = temp_settings_path("nested");
        assert!(!path.exists());
        save_close_behavior(&path, CloseBehavior::Quit).expect("save into missing dir");
        assert!(path.exists());
        cleanup(&path);
    }

    #[test]
    fn state_tracks_written_value() {
        let state = CloseBehaviorState::default();
        assert_eq!(state.current(), CloseBehavior::MinimizeToTray);
        state.set(CloseBehavior::Quit).expect("set quit");
        assert_eq!(state.current(), CloseBehavior::Quit);
    }
}
