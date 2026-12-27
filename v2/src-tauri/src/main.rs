// Windows-only development application; no hardware access.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde_json::Value;
use std::{
    io::Read,
    path::Path,
    process::{Command, Stdio},
    time::Duration,
};
use tauri::{path::BaseDirectory, Manager};
use wait_timeout::ChildExt;

/// Run an allowlisted, fixed resource executable with a bounded deadline.
/// This is a fixture-only IPC spike, not the eventual long-lived studio engine.
fn run_snapshot(exe: &Path) -> Result<Value, String> {
    let mut command = Command::new(exe);
    command
        .arg("snapshot")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000); // CREATE_NO_WINDOW
    }
    let mut child = command.spawn().map_err(|e| format!("Fixture engine startup failed: {e}"))?;
    // Drain stdout concurrently so a small OS pipe buffer cannot stall the child.
    let pipe = child.stdout.take().ok_or("Missing fixture stdout")?;
    let reader = std::thread::spawn(move || {
        let mut bytes = Vec::new();
        pipe.take(128 * 1024 + 1).read_to_end(&mut bytes).map(|_| bytes)
    });
    let result = child.wait_timeout(Duration::from_secs(12));
    match result {
        Ok(Some(status)) => {
            let bytes = reader.join().map_err(|_| "Fixture reader failed")?
                .map_err(|e| e.to_string())?;
            if !status.success() {
                return Err(format!("Fixture engine failed: {status}"));
            }
            if bytes.len() > 128 * 1024 {
                return Err("Fixture response is too large".into());
            }
            serde_json::from_slice(&bytes).map_err(|e| format!("Invalid fixture response: {e}"))
        }
        _ => {
            let _ = child.kill();
            let _ = child.wait();
            // The onedir fixture has no child processes; killing it closes its stdout.
            let _ = reader.join();
            Err("Fixture engine deadline expired".into())
        }
    }
}

#[tauri::command]
async fn fixture_snapshot(app: tauri::AppHandle) -> Result<Value, String> {
    let exe = app.path().resolve("engine/studio-engine.exe", BaseDirectory::Resource)
        .map_err(|e| e.to_string())?;
    tauri::async_runtime::spawn_blocking(move || run_snapshot(&exe))
        .await.map_err(|e| e.to_string())?
}

fn main() {
    // Separate CLI check for an installed development build (no GUI, data or MIDI).
    if std::env::args().nth(1).as_deref() == Some("--self-test") {
        let ok = std::env::current_exe().ok()
            .and_then(|p| p.parent().map(|dir| dir.join("engine/studio-engine.exe")))
            .and_then(|p| run_snapshot(&p).ok())
            .is_some_and(|v| v["schemaVersion"] == 1 && v["sections"]["Songs"].is_array());
        std::process::exit(if ok { 0 } else { 1 });
    }
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![fixture_snapshot])
        .run(tauri::generate_context!())
        .expect("Studio Manager preview could not start");
}
