mod secure_store;

#[cfg(desktop)]
mod tray {
    use tauri::{
        image::Image,
        menu::{Menu, MenuItem},
        tray::TrayIconBuilder,
        AppHandle, Manager,
    };

    /// Raw bytes for the three tray states (spec §4 "Icon / tray states").
    /// Embedded at compile time so the app doesn't depend on locating the
    /// assets on disk at runtime.
    const RED: &[u8] = include_bytes!("../icons/tray/tray-alert-red.png");
    const GRAY: &[u8] = include_bytes!("../icons/tray/tray-idle-grayscale.png");
    const GREEN: &[u8] = include_bytes!("../icons/tray/tray-active-green.png");

    /// Tray icons are provided as full-resolution (1024x1024) art; shrink to
    /// a sane tray-bitmap size at startup so menu bars/task trays get a
    /// crisp, correctly-sized bitmap (macOS menu bar ~22x22@2x -> 44x44,
    /// which also looks fine on Windows/Linux trays).
    fn load_tray_image(bytes: &[u8]) -> Image<'static> {
        let decoded = image::load_from_memory(bytes).expect("bundled tray icon must decode");
        let resized = decoded.resize_exact(44, 44, image::imageops::FilterType::Lanczos3);
        let rgba = resized.to_rgba8();
        let (width, height) = rgba.dimensions();
        Image::new_owned(rgba.into_raw(), width, height)
    }

    pub fn image_for(state: &str) -> Image<'static> {
        match state {
            "green" => load_tray_image(GREEN),
            "gray" | "grayscale" => load_tray_image(GRAY),
            _ => load_tray_image(RED),
        }
    }

    pub fn setup(app: &AppHandle) -> tauri::Result<()> {
        let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
        let menu = Menu::with_items(app, &[&quit])?;

        let tray = TrayIconBuilder::with_id("main")
            .icon(image_for("red"))
            .menu(&menu)
            .show_menu_on_left_click(false)
            .on_menu_event(|app, event| {
                if event.id().as_ref() == "quit" {
                    app.exit(0);
                }
            })
            .on_tray_icon_event(|tray, event| {
                if let tauri::tray::TrayIconEvent::Click {
                    button: tauri::tray::MouseButton::Left,
                    button_state: tauri::tray::MouseButtonState::Up,
                    ..
                } = event
                {
                    let app = tray.app_handle();
                    toggle_popup(app);
                }
            })
            .build(app)?;

        app.manage(tray);
        Ok(())
    }

    pub fn toggle_popup(app: &AppHandle) {
        if let Some(window) = app.get_webview_window("main") {
            let visible = window.is_visible().unwrap_or(false);
            if visible {
                let _ = window.hide();
            } else {
                let _ = window.show();
                let _ = window.set_focus();
            }
        }
    }

    #[tauri::command]
    pub fn set_tray_icon_state(app: AppHandle, state: String) -> Result<(), String> {
        if let Some(tray) = app.try_state::<tauri::tray::TrayIcon>() {
            tray.set_icon(Some(image_for(&state))).map_err(|e| e.to_string())?;
        }
        Ok(())
    }
}

#[cfg(not(desktop))]
mod tray {
    // No system tray on mobile — the frontend still calls
    // `set_tray_icon_state` (it's part of the shared state machine flow),
    // it's just a no-op here.
    #[tauri::command]
    pub fn set_tray_icon_state(_state: String) -> Result<(), String> {
        Ok(())
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    #[cfg(desktop)]
    use tauri::Manager;

    let builder = tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_store::Builder::default().build())
        .plugin(tauri_plugin_http::init())
        .plugin(tauri_plugin_os::init())
        .invoke_handler(tauri::generate_handler![
            tray::set_tray_icon_state,
            secure_store::secure_set_token,
            secure_store::secure_get_token,
            secure_store::secure_delete_token,
        ]);

    #[cfg(desktop)]
    let builder = builder.setup(|app| {
        tray::setup(app.handle())?;

        // Menubar-utility feel on macOS: no Dock icon, since the app only
        // ever presents itself via the tray.
        #[cfg(target_os = "macos")]
        app.set_activation_policy(tauri::ActivationPolicy::Accessory);

        // No regular window is shown by default on desktop (spec §4): the
        // app lives in the tray, and the popup window is toggled by the
        // tray icon click handler. Closing the popup (the red traffic-light
        // / X button) hides it instead of destroying/quitting; only the
        // tray's "Quit" menu item exits the process.
        if let Some(window) = app.get_webview_window("main") {
            window.hide()?;
            let window_clone = window.clone();
            window.on_window_event(move |event| {
                if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    let _ = window_clone.hide();
                }
            });
        }
        Ok(())
    });

    #[cfg(not(desktop))]
    let builder = builder.setup(|_app| Ok(()));

    builder
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
