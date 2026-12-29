// Windows-first development application: local Presets and guarded Take 5 preview.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde_json::{json, Value};
use std::{
    io::{Read, Write},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    sync::{Mutex, Arc, atomic::{AtomicBool, Ordering}},
    time::Duration,
};
use tauri::{path::BaseDirectory, Manager, State};
use wait_timeout::ChildExt;

const MAX_RESPONSE: usize = 8 * 1024 * 1024;

#[derive(Default)]
struct SnapshotGate {
    lock: Mutex<()>,
    midi_busy: Arc<AtomicBool>,
}
struct MidiBusy(Arc<AtomicBool>);
impl Drop for MidiBusy {
    fn drop(&mut self) { self.0.store(false, Ordering::Release); }
}

/// Fixed bundled executable and allowlisted operation; never run a shell or a
/// renderer-provided executable or path. Only small JSON requests via stdin.
fn run_engine(exe: &Path, op: &str, input: Option<Value>, timeout_secs: u64) -> Result<Value, String> {
    if !matches!(op, "snapshot" | "presets_status" | "presets_import" | "presets_query" | "presets_detail" | "presets_edit" | "presets_preview" | "presets_selftest" | "presets_midi_status" | "presets_midi_ports" | "presets_midi_check" | "presets_midi_audition" | "presets_midi_restore" | "presets_midi_selftest") {
        return Err("Unsupported engine operation".into());
    }
    let bytes = input.map(|v| serde_json::to_vec(&v)).transpose().map_err(|e| e.to_string())?;
    if bytes.as_ref().is_some_and(|b| b.len() > 131072) {
        return Err("Request is too large".into());
    }
    let mut command = Command::new(exe);
    command.arg(op).stdin(if bytes.is_some() { Stdio::piped() } else { Stdio::null() })
        .stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    let mut child = command.spawn().map_err(|e| format!("Studio engine could not start: {e}"))?;
    let pipe = child.stdout.take().ok_or("Missing engine stdout")?;
    let reader = std::thread::spawn(move || {
        let mut bytes = Vec::new();
        pipe.take((MAX_RESPONSE + 1) as u64).read_to_end(&mut bytes).map(|_| bytes)
    });
    let writer = if let Some(bytes) = bytes {
        let mut pipe = child.stdin.take().ok_or("Missing engine stdin")?;
        Some(std::thread::spawn(move || pipe.write_all(&bytes)))
    } else {
        None
    };
    match child.wait_timeout(Duration::from_secs(timeout_secs)) {
        Ok(Some(status)) => {
            if let Some(writer) = writer {
                writer.join().map_err(|_| "Engine request writer failed")?
                    .map_err(|e| e.to_string())?;
            }
            let bytes = reader.join().map_err(|_| "Engine reader failed")?.map_err(|e| e.to_string())?;
            if !status.success() {
                return Err(format!("Studio engine failed: {status}"));
            }
            if bytes.len() > MAX_RESPONSE {
                return Err("The engine response is too large. Narrow your search.".into());
            }
            let result: Value = serde_json::from_slice(&bytes).map_err(|e| format!("Invalid engine response: {e}"))?;
            if op == "snapshot" {
                return Ok(result);
            }
            if result["ok"] == true {
                result.get("value").cloned().ok_or("Missing engine result".into())
            } else {
                Err(result["error"].as_str().unwrap_or("V2 library request failed").to_owned())
            }
        }
        _ => {
            let _ = child.kill();
            let _ = child.wait();
            if let Some(writer) = writer {
                let _ = writer.join();
            }
            // Packaged onedir engine has no child processes.
            let _ = reader.join();
            if op.starts_with("presets_midi_") {
                Err("MIDI operation timed out. Check the Take 5 recovery status before retrying. No stored program writes were requested.".into())
            } else {
                Err("Studio engine timed out. No source library changes were made. Try again.".into())
            }
        }
    }
}

fn engine_path(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    app.path().resolve("engine/studio-engine.exe", BaseDirectory::Resource).map_err(|e| e.to_string())
}

#[tauri::command]
async fn fixture_snapshot(app: tauri::AppHandle) -> Result<Value, String> {
    let exe = engine_path(&app)?;
    tauri::async_runtime::spawn_blocking(move || run_engine(&exe, "snapshot", None, 12))
        .await.map_err(|e| e.to_string())?
}

/// Serialize snapshot imports and requests in this application. The UI may
/// discard an obsolete search response; no query can race an import here.
#[tauri::command]
async fn presets_request(app: tauri::AppHandle, operation: String, request: Option<Value>) -> Result<Value, String> {
    let (op, timeout) = match operation.as_str() {
        "status" => ("presets_status", 20),
        "import" => ("presets_import", 180),
        "query" => ("presets_query", 30),
        "detail" => ("presets_detail", 30),
        "edit" => ("presets_edit", 30),
        "preview" => ("presets_preview", 30),
        "midi_status" => ("presets_midi_status", 20),
        "midi_ports" => ("presets_midi_ports", 25),
        "midi_check" => ("presets_midi_check", 35),
        "midi_audition" => ("presets_midi_audition", 50),
        "midi_restore" => ("presets_midi_restore", 35),
        _ => return Err("Unsupported Presets request".into()),
    };
    if matches!(op, "presets_query" | "presets_detail" | "presets_edit" | "presets_preview" | "presets_midi_ports" | "presets_midi_check" | "presets_midi_audition" | "presets_midi_restore") != request.is_some() {
        return Err("Invalid Presets request payload".into());
    }
    let exe = engine_path(&app)?;
    let busy = if op.starts_with("presets_midi_") && op != "presets_midi_status" {
        let flag = app.state::<SnapshotGate>().midi_busy.clone();
        if flag.swap(true, Ordering::AcqRel) { return Err("Another MIDI operation is running.".into()); }
        Some(MidiBusy(flag))
    } else { None };
    tauri::async_runtime::spawn_blocking(move || {
        let _busy = busy;
        let gate: State<SnapshotGate> = app.state();
        let _guard = gate.lock.lock().map_err(|_| "V2 library engine unavailable")?;
        run_engine(&exe, op, request, timeout)
    }).await.map_err(|e| e.to_string())?
}

fn main() {
    if std::env::args().nth(1).as_deref() == Some("--self-test") {
        let ok = std::env::current_exe().ok()
            .and_then(|p| p.parent().map(|dir| dir.join("engine/studio-engine.exe")))
            .is_some_and(|exe| {
                let fixture = run_engine(&exe, "snapshot", None, 12).is_ok_and(|v| v["schemaVersion"] == 1 && v["sections"]["Songs"].is_array());
                let presets = run_engine(&exe, "presets_selftest", None, 30).is_ok_and(|v| v["passed"] == true);
                let midi = run_engine(&exe, "presets_midi_selftest", None, 20).is_ok_and(|v| v["passed"] == true && v["nativeMidiImported"] == true);
                fixture && presets && midi
            });
        std::process::exit(if ok { 0 } else { 1 });
    }
    tauri::Builder::default()
        .manage(SnapshotGate::default())
        .on_window_event(|window,event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                if window.state::<SnapshotGate>().midi_busy.load(Ordering::Acquire) {
                    api.prevent_close();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![fixture_snapshot, presets_request])
        .run(tauri::generate_context!())
        .expect("Studio Manager preview could not start");
}
