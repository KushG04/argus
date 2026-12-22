use std::ffi::{c_char, CStr};

extern "C" {
    fn argus_login_status() -> i32;
    fn argus_login_configure(enable: i32, message: *mut c_char, size: usize) -> i32;
    fn argus_open_login_items();
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Login {
    #[default]
    Off,
    Enabled,
    Approval,
    Missing,
    Unsupported,
}

impl Login {
    pub fn read() -> Self {
        // Read-only ServiceManagement check. Never register during startup.
        match unsafe { argus_login_status() } {
            0 => Self::Off,
            1 => Self::Enabled,
            2 => Self::Approval,
            3 => Self::Missing,
            _ => Self::Unsupported,
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            Self::Off => "off",
            Self::Enabled => "enabled",
            Self::Approval => "approval",
            Self::Missing => "missing",
            Self::Unsupported => "unsupported",
        }
    }

    pub fn registered(self) -> bool {
        matches!(self, Self::Enabled | Self::Approval)
    }

    pub fn configure(enable: bool) -> Result<Self, String> {
        let current = Self::read();
        if current == Self::Unsupported {
            return Err("Launch at login requires macOS 13 or later.".into());
        }
        if current.registered() == enable {
            return Ok(current);
        }
        let mut message = [0 as c_char; 512];
        // The bridge writes at most message.len() bytes including a trailing NUL.
        let ok =
            unsafe { argus_login_configure(enable.into(), message.as_mut_ptr(), message.len()) };
        let updated = Self::read();
        if updated.registered() == enable {
            return Ok(updated);
        }
        let detail = unsafe { CStr::from_ptr(message.as_ptr()) }.to_string_lossy();
        if ok == 0 && !detail.is_empty() {
            return Err(format!("Could not change Launch at login. {detail}"));
        }
        Err("Check Argus in System Settings → General → Login Items & Extensions.".into())
    }
}

#[tauri::command]
pub fn open_login_items() {
    unsafe { argus_open_login_items() }
}
