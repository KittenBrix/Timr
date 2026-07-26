//! Secure storage for the permanent JWT (spec §4: "JWT: OS-native secure
//! storage via a keyring plugin").
//!
//! ## Desktop (macOS / Windows / Linux)
//! We use the `keyring` crate directly (not a Tauri plugin wrapper — none of
//! the community `tauri-plugin-keyring`/`tauri-plugin-keychain` crates were
//! mature/published-stable enough at the time of writing to depend on for a
//! from-scratch project) which talks to:
//!   - macOS: Keychain Services
//!   - Windows: Credential Manager
//!   - Linux: Secret Service (libsecret) / kwallet via secret-service crate
//!
//! This gives us real OS-native secure storage on desktop, matching the spec.
//!
//! ## Mobile (iOS / Android) — KNOWN GAP
//! The `keyring` crate (v4, as of this writing) does not support iOS or
//! Android targets — there is no Keychain/Keystore backend for it, and no
//! actively-maintained Tauri 2.0 plugin for this was found that is
//! stable-published and confirmed working on both mobile OSes. Rather than
//! silently drop token security, on mobile targets we fall back to writing
//! the token into the same app-local JSON config store used for the
//! (non-secret) backend URL, in the app's private data directory. This is
//! **not** OS-keychain-backed: on iOS this is a plist inside the app
//! sandbox; on Android it's a private file inside `/data/data/<pkg>/...`.
//! Both are inaccessible to other apps without a jailbreak/root, so this is
//! not egregiously unsafe, but it is not hardware-backed secure storage and
//! does not survive OS-level "keychain persists across reinstall" semantics.
//! This should be revisited once a mature Tauri 2.0 keychain plugin with
//! confirmed iOS+Android support exists (candidates seen during research:
//! `tauri-plugin-keystore`, `tauri-plugin-keychain` — neither vetted here).
use tauri::AppHandle;

const SERVICE: &str = "com.timr.client";
const ACCOUNT: &str = "jwt";
#[cfg(any(target_os = "ios", target_os = "android"))]
const INSECURE_MOBILE_FILE: &str = "mobile_token.json";

#[cfg(not(any(target_os = "ios", target_os = "android")))]
mod backend {
    use super::*;

    pub fn set_token(_app: &AppHandle, token: &str) -> Result<(), String> {
        let entry = keyring::Entry::new(SERVICE, ACCOUNT).map_err(|e| e.to_string())?;
        entry.set_password(token).map_err(|e| e.to_string())
    }

    pub fn get_token(_app: &AppHandle) -> Result<Option<String>, String> {
        let entry = keyring::Entry::new(SERVICE, ACCOUNT).map_err(|e| e.to_string())?;
        match entry.get_password() {
            Ok(pw) => Ok(Some(pw)),
            Err(keyring::Error::NoEntry) => Ok(None),
            Err(e) => Err(e.to_string()),
        }
    }

    pub fn delete_token(_app: &AppHandle) -> Result<(), String> {
        let entry = keyring::Entry::new(SERVICE, ACCOUNT).map_err(|e| e.to_string())?;
        match entry.delete_credential() {
            Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
            Err(e) => Err(e.to_string()),
        }
    }
}

#[cfg(any(target_os = "ios", target_os = "android"))]
mod backend {
    use super::*;
    use serde::{Deserialize, Serialize};
    use std::fs;
    use tauri::Manager;

    #[derive(Serialize, Deserialize, Default)]
    struct TokenFile {
        token: Option<String>,
    }

    fn file_path(app: &AppHandle) -> Result<std::path::PathBuf, String> {
        let dir = app.path().app_data_dir().map_err(|e| e.to_string())?;
        fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
        Ok(dir.join(INSECURE_MOBILE_FILE))
    }

    pub fn set_token(app: &AppHandle, token: &str) -> Result<(), String> {
        let path = file_path(app)?;
        let data = TokenFile {
            token: Some(token.to_string()),
        };
        fs::write(path, serde_json::to_vec(&data).map_err(|e| e.to_string())?)
            .map_err(|e| e.to_string())
    }

    pub fn get_token(app: &AppHandle) -> Result<Option<String>, String> {
        let path = file_path(app)?;
        if !path.exists() {
            return Ok(None);
        }
        let bytes = fs::read(path).map_err(|e| e.to_string())?;
        let data: TokenFile = serde_json::from_slice(&bytes).unwrap_or_default();
        Ok(data.token)
    }

    pub fn delete_token(app: &AppHandle) -> Result<(), String> {
        let path = file_path(app)?;
        if path.exists() {
            fs::remove_file(path).map_err(|e| e.to_string())?;
        }
        Ok(())
    }
}

#[tauri::command]
pub fn secure_set_token(app: AppHandle, token: String) -> Result<(), String> {
    backend::set_token(&app, &token)
}

#[tauri::command]
pub fn secure_get_token(app: AppHandle) -> Result<Option<String>, String> {
    backend::get_token(&app)
}

#[tauri::command]
pub fn secure_delete_token(app: AppHandle) -> Result<(), String> {
    backend::delete_token(&app)
}
