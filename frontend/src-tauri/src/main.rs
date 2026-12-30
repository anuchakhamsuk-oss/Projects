#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod backend;

use std::{
    thread,
    time::{Duration, Instant},
};
use tauri::{
    webview::{Color, NewWindowResponse},
    Manager, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder,
};

const GIVE_UP_AFTER: Duration = Duration::from_secs(40);
const POLL_EVERY: Duration = Duration::from_millis(700);

fn is_dashboard(url: &Url) -> bool {
    url.scheme() == "http"
        && url.host_str() == Some("127.0.0.1")
        && url.port() == Some(backend::PORT)
}

// Bundled assets are tauri://localhost on Linux/macOS and http://tauri.localhost on Windows.
fn is_splash(url: &Url) -> bool {
    match url.scheme() {
        "tauri" => url.host_str() == Some("localhost"),
        "http" | "https" => url.host_str() == Some("tauri.localhost"),
        _ => false,
    }
}

// A blob URL carries its creator's origin; the dashboard uses these for file exports.
fn is_dashboard_blob(url: &Url) -> bool {
    url.scheme() == "blob" && Url::parse(url.path()).is_ok_and(|inner| is_dashboard(&inner))
}

fn open_externally(url: &Url) {
    if matches!(url.scheme(), "http" | "https" | "mailto" | "tel") {
        if let Err(e) = open::that_detached(url.as_str()) {
            eprintln!("could not open the default browser: {e}");
        }
    }
}

fn allow_navigation(url: &Url) -> bool {
    let allowed = is_dashboard(url) || is_splash(url) || is_dashboard_blob(url);
    if !allowed {
        open_externally(url);
    }
    allowed
}

/// Waits for the backend, then replaces the splash with the dashboard. Runs until it succeeds or
/// the window is closed, so starting the backend late still works without a retry button.
fn connect(window: WebviewWindow) {
    let started = Instant::now();
    let mut start_requested = false;
    let mut help_shown = false;
    loop {
        if backend::is_healthy() {
            let url =
                Url::parse(&format!("http://127.0.0.1:{}/", backend::PORT)).expect("constant URL");
            if let Err(e) = window.navigate(url) {
                eprintln!("could not open the dashboard: {e}");
            }
            return;
        }
        if !start_requested {
            start_requested = true;
            backend::request_start();
        }
        if !help_shown && started.elapsed() >= GIVE_UP_AFTER {
            help_shown = window.eval("document.body.classList.add('help')").is_ok();
        }
        thread::sleep(POLL_EVERY);
        if window
            .app_handle()
            .get_webview_window(window.label())
            .is_none()
        {
            return;
        }
    }
}

fn main() {
    // No Tauri commands and no capabilities exist, so neither the splash nor the dashboard
    // origin can call into Rust.
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .setup(|app| {
            let window =
                WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                    .title("Revenue OS")
                    .inner_size(1440.0, 900.0)
                    .min_inner_size(1100.0, 700.0)
                    .center()
                    .background_color(Color(0x0D, 0x13, 0x16, 0xFF))
                    .on_navigation(allow_navigation)
                    .on_new_window(|url, _features| {
                        open_externally(&url);
                        NewWindowResponse::Deny
                    })
                    .build()?;
            thread::spawn(move || connect(window));
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running Revenue OS");
}

#[cfg(test)]
mod tests {
    use super::*;

    fn url(s: &str) -> Url {
        Url::parse(s).unwrap()
    }

    #[test]
    fn only_the_backend_origin_is_the_dashboard() {
        assert!(is_dashboard(&url("http://127.0.0.1:8765/leads?x=1#y")));
        for other in [
            "http://127.0.0.1:8766/",
            "http://127.0.0.1/",
            "https://127.0.0.1:8765/",
            "http://localhost:8765/",
            "http://127.0.0.1.example.com:8765/",
            "http://127.0.0.1:8765@example.com/",
        ] {
            assert!(!is_dashboard(&url(other)), "{other}");
        }
    }

    #[test]
    fn splash_and_blob_origins() {
        assert!(is_splash(&url("tauri://localhost/index.html")));
        assert!(is_splash(&url("http://tauri.localhost/")));
        assert!(!is_splash(&url("http://tauri.localhost.example.com/")));
        assert!(is_dashboard_blob(&url("blob:http://127.0.0.1:8765/3f0e")));
        assert!(!is_dashboard_blob(&url("blob:https://example.com/3f0e")));
    }
}
