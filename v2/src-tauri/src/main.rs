// Windows-first development application: local Presets and guarded Take 5 preview.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde_json::{json, Value};
use std::{
    io::{BufRead, BufReader, Read, Write},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    sync::{Mutex, Arc, atomic::{AtomicBool, Ordering}},
    time::Duration,
};
use tauri::{path::BaseDirectory, Emitter, Manager, State};
use wait_timeout::ChildExt;

const MAX_RESPONSE: usize = 8 * 1024 * 1024;

#[derive(Default)]
struct SnapshotGate {
    lock: Mutex<()>,
    midi_busy: Arc<AtomicBool>,
    updating: Arc<AtomicBool>,
    update_checking: Arc<AtomicBool>,
}
struct MidiBusy(Arc<AtomicBool>);
struct Updating(Arc<AtomicBool>);
impl Drop for Updating { fn drop(&mut self) { self.0.store(false, Ordering::Release); } }
impl Drop for MidiBusy {
    fn drop(&mut self) { self.0.store(false, Ordering::Release); }
}

/// Fixed bundled executable and allowlisted operation; never run a shell or a
/// renderer-provided executable or path. Only small JSON requests via stdin.
fn run_engine(exe: &Path, op: &str, input: Option<Value>, timeout_secs: u64, progress: Option<tauri::AppHandle>) -> Result<Value, String> {
    if !matches!(op, "update_check" | "update_stage" | "snapshot" | "presets_status" | "presets_import" | "presets_query" | "presets_banks" | "presets_detail" | "presets_edit" | "presets_preview" | "presets_selftest" | "presets_midi_status" | "presets_midi_ports" | "presets_midi_check" | "presets_midi_audition" | "presets_midi_slot_audition" | "presets_midi_restore" | "presets_midi_selftest" | "presets_midi_catalog" | "presets_midi_backup_detail" | "presets_midi_capture" | "presets_midi_backup_sync" | "presets_midi_backup_folder" | "presets_midi_slot_restore_status" | "presets_midi_slot_restore_preview" | "presets_midi_slot_arrange_preview" | "presets_midi_slot_recovery_preview" | "presets_midi_slot_restore_apply") {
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
        if let Some(app) = progress {
            // Capture sends bounded JSON progress lines before the one final result.
            // The child is fixed and trusted; no renderer-provided command/path.
            let mut reader = BufReader::new(pipe.take((MAX_RESPONSE + 1) as u64));
            let mut line = Vec::new();
            let mut total = 0usize;
            loop {
                line.clear();
                let count = reader.read_until(b'\n', &mut line)?;
                if count == 0 { break; }
                total += count;
                if total > MAX_RESPONSE { return Err(std::io::Error::other("Capture response too large")); }
                if let Ok(value) = serde_json::from_slice::<Value>(&line) {
                    if let Some(payload) = value.get("progress") {
                        let _ = app.emit("take5-read-progress", payload);
                        continue;
                    }
                }
                bytes.extend_from_slice(&line);
            }
            Ok(bytes)
        } else {
            pipe.take((MAX_RESPONSE + 1) as u64).read_to_end(&mut bytes).map(|_| bytes)
        }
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
            if op.starts_with("update_") {
                Err("Update verification or download timed out. Nothing was installed. Try again.".into())
            } else if op == "presets_midi_capture" {
                Err("Take 5 preset read timed out. No stored-program writes were sent. Check the backup list before retrying.".into())
            } else if op == "presets_midi_backup_sync" {
                Err("Drive-folder copy timed out. Local ZIPs are safe. Retry Sync local backups.".into())
            } else if op == "presets_midi_slot_restore_apply" {
                Err("Stored-preset restore timed out. Some destinations may have changed. Check recovery before performing any further writes.".into())
            } else if op.starts_with("presets_midi_") {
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
    tauri::async_runtime::spawn_blocking(move || {
        let gate: State<SnapshotGate> = app.state();
        let _guard = gate.lock.lock().map_err(|_| "V2 engine unavailable")?;
        if gate.updating.load(Ordering::Acquire) { return Err("Studio Manager is updating.".into()); }
        run_engine(&exe, "snapshot", None, 12, None)
    })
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
        "banks" => ("presets_banks", 60),
        "detail" => ("presets_detail", 30),
        "edit" => ("presets_edit", 30),
        "preview" => ("presets_preview", 30),
        "midi_status" => ("presets_midi_status", 20),
        "midi_ports" => ("presets_midi_ports", 25),
        "midi_check" => ("presets_midi_check", 35),
        "midi_slot_audition" => ("presets_midi_slot_audition", 50),
        "midi_slot_arrange_preview" => ("presets_midi_slot_arrange_preview", 180),
        "midi_audition" => ("presets_midi_audition", 50),
        "midi_restore" => ("presets_midi_restore", 35),
        "midi_catalog" => ("presets_midi_catalog", 30),
        "midi_backup_detail" => ("presets_midi_backup_detail", 30),
        "midi_backup_sync" => ("presets_midi_backup_sync", 180),
        "midi_slot_restore_status" => ("presets_midi_slot_restore_status", 20),
        "midi_slot_restore_preview" => ("presets_midi_slot_restore_preview", 180),
        "midi_slot_recovery_preview" => ("presets_midi_slot_recovery_preview", 180),
        "midi_slot_restore_apply" => ("presets_midi_slot_restore_apply", 300),
        "midi_capture" => ("presets_midi_capture", 900),
        _ => return Err("Unsupported Presets request".into()),
    };
    if matches!(op, "presets_query" | "presets_banks" | "presets_detail" | "presets_edit" | "presets_preview" | "presets_midi_ports" | "presets_midi_check" | "presets_midi_audition" | "presets_midi_slot_audition" | "presets_midi_restore" | "presets_midi_backup_detail" | "presets_midi_capture" | "presets_midi_slot_restore_preview" | "presets_midi_slot_arrange_preview" | "presets_midi_slot_recovery_preview" | "presets_midi_slot_restore_apply") != request.is_some() {
        return Err("Invalid Presets request payload".into());
    }
    if app.state::<SnapshotGate>().updating.load(Ordering::Acquire) {
        return Err("Studio Manager is preparing an update.".into());
    }
    let exe = engine_path(&app)?;
    let busy = if op.starts_with("presets_midi_") && !matches!(op, "presets_midi_status" | "presets_midi_catalog" | "presets_midi_backup_detail" | "presets_midi_slot_restore_status") {
        let flag = app.state::<SnapshotGate>().midi_busy.clone();
        if flag.swap(true, Ordering::AcqRel) { return Err("Another MIDI operation is running.".into()); }
        Some(MidiBusy(flag))
    } else { None };
    tauri::async_runtime::spawn_blocking(move || {
        let _busy = busy;
        let gate: State<SnapshotGate> = app.state();
        let _guard = gate.lock.lock().map_err(|_| "V2 library engine unavailable")?;
        if gate.updating.load(Ordering::Acquire) { return Err("Studio Manager is preparing an update.".into()); }
        run_engine(&exe, op, request, timeout, if matches!(op, "presets_midi_capture" | "presets_midi_slot_restore_preview" | "presets_midi_slot_arrange_preview" | "presets_midi_slot_recovery_preview" | "presets_midi_slot_restore_apply") { Some(app.clone()) } else { None })
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
fn open_take5_backup_folder(app: tauri::AppHandle) -> Result<(), String> {
    let folder = app.path().app_local_data_dir().map_err(|e| e.to_string())?
        .join("midi").join("backups").join("take5");
    if !folder.is_dir() { return Err("No Take 5 backups have been saved yet.".into()); }
    #[cfg(windows)]
    {
        Command::new("explorer.exe").arg(&folder).spawn().map_err(|e| e.to_string())?;
        Ok(())
    }
    #[cfg(not(windows))]
    { Err("Opening the backup folder is supported on Windows.".into()) }
}

/// Open only the destination resolved by the bundled engine, not a renderer path.
#[tauri::command]
async fn open_take5_drive_folder(app: tauri::AppHandle) -> Result<(), String> {
    let exe = engine_path(&app)?;
    tauri::async_runtime::spawn_blocking(move || {
        let gate: State<SnapshotGate> = app.state();
        let _guard = gate.lock.lock().map_err(|_| "V2 library engine unavailable")?;
        if gate.updating.load(Ordering::Acquire) { return Err("Studio Manager is preparing an update.".into()); }
        let result = run_engine(&exe, "presets_midi_backup_folder", None, 30, None)?;
        let folder = PathBuf::from(result["path"].as_str().ok_or("Missing Drive folder")?);
        if !folder.is_absolute() || !folder.ends_with(Path::new("Take 5").join("Backups").join("Studio Manager V2")) || !folder.is_dir() {
            return Err("Studio Drive backup folder is unavailable.".into());
        }
        #[cfg(windows)]
        {
            Command::new("explorer.exe").arg(&folder).spawn().map_err(|e| e.to_string())?;
            Ok(())
        }
        #[cfg(not(windows))]
        { Err("Opening the Drive folder is supported on Windows.".into()) }
    }).await.map_err(|e| e.to_string())?
}


// Native-only update bridge. The renderer may request a version, never a file,
// destination, URL, executable or launch flags.
#[tauri::command]
async fn update_check(app: tauri::AppHandle) -> Result<Value, String> {
    let exe = engine_path(&app)?;
    let checking_flag = app.state::<SnapshotGate>().update_checking.clone();
    if checking_flag.swap(true, Ordering::AcqRel) { return Err("An update check is already running.".into()); }
    let checking = Updating(checking_flag);
    tauri::async_runtime::spawn_blocking(move || {
        let _checking = checking;
        let gate: State<SnapshotGate> = app.state();
        if gate.updating.load(Ordering::Acquire) { return Err("An update is being prepared.".into()); }
        // Read-only network check doesn't block normal library/MIDI requests.
        run_engine(&exe, "update_check", Some(json!({"current":env!("CARGO_PKG_VERSION")})), 90, None)
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
async fn update_install(app: tauri::AppHandle, version: String) -> Result<Value, String> {
    #[cfg(not(windows))]
    { let _ = (app,version); Err("Updates are only supported for the installed Windows app.".into()) }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        let exe = engine_path(&app)?;
        let flag = app.state::<SnapshotGate>().updating.clone();
        if flag.swap(true,Ordering::AcqRel) { return Err("An update is already being prepared.".into()); }
        let updating = Updating(flag);
        tauri::async_runtime::spawn_blocking(move || {
            let gate: State<SnapshotGate> = app.state();
            let _guard = gate.lock.try_lock().map_err(|_| "Finish the active studio operation before updating.")?;
            if gate.midi_busy.load(Ordering::Acquire) || gate.update_checking.load(Ordering::Acquire) {
                return Err("Finish the active MIDI operation or update check before updating.".into());
            }
            let res = run_engine(&exe, "update_stage", Some(json!({"current":env!("CARGO_PKG_VERSION"),"target":version})), 240, None)?;
            let root = app.path().app_local_data_dir().map_err(|e| e.to_string())?.join("updates");
            let stage = PathBuf::from(res["stage"].as_str().ok_or("Missing update stage")?);
            let worker = PathBuf::from(res["worker"].as_str().ok_or("Missing update worker")?);
            if stage.parent() != Some(root.as_path()) || !stage.file_name().and_then(|n|n.to_str()).is_some_and(|n|n.starts_with("update-"))
                || worker != stage.join("worker").join("studio-engine.exe") || !worker.is_file() {
                return Err("Invalid update staging location.".into());
            }
            let old = std::env::current_exe().map_err(|e| e.to_string())?;
            let mut child = Command::new(&worker).arg("--update-worker")
                .arg(std::process::id().to_string()).arg(env!("CARGO_PKG_VERSION")).arg(&version).arg(&old)
                .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
                .creation_flags(0x08000000).spawn().map_err(|e| format!("Unable to start update helper: {e}"))?;
            let deadline = std::time::Instant::now() + Duration::from_secs(20);
            while !stage.join("ready").is_file() {
                if child.try_wait().map_err(|e| e.to_string())?.is_some() || std::time::Instant::now() >= deadline {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err("Update helper did not become ready. Studio Manager was not closed.".into());
                }
                std::thread::sleep(Duration::from_millis(100));
            }
            // Keep update flag set until process exits; all other requests reject.
            std::mem::forget(updating);
            app.exit(0);
            Ok(json!({"starting":true}))
        }).await.map_err(|e| e.to_string())?
    }
}

// Single desktop instance, and no new starts while the signed updater is
// replacing installed files. The worker holds the second mutex until completion.
#[cfg(windows)]
struct InstanceGuard(isize);
#[cfg(windows)]
impl Drop for InstanceGuard {
    fn drop(&mut self) { unsafe { CloseHandle(self.0); } }
}
#[cfg(windows)]
#[link(name="kernel32")]
extern "system" {
    fn CreateMutexW(attributes: *const std::ffi::c_void, owner: i32, name: *const u16) -> isize;
    fn OpenMutexW(access: u32, inherit: i32, name: *const u16) -> isize;
    fn GetLastError() -> u32;
    fn CloseHandle(handle: isize) -> i32;
}
#[cfg(windows)]
fn desktop_instance() -> Option<InstanceGuard> {
    let update: Vec<u16> = "Local\\StudioManagerV2PreviewUpdate".encode_utf16().chain(Some(0)).collect();
    let app: Vec<u16> = "Local\\StudioManagerV2PreviewDesktop".encode_utf16().chain(Some(0)).collect();
    unsafe {
        let active = OpenMutexW(0x00100000, 0, update.as_ptr());
        if active != 0 { CloseHandle(active); return None; }
        let handle = CreateMutexW(std::ptr::null(),0,app.as_ptr());
        if handle == 0 { return None; }
        if GetLastError() == 183 { CloseHandle(handle); return None; }
        Some(InstanceGuard(handle))
    }
}

fn main() {
    if std::env::args().nth(1).as_deref() == Some("--self-test") {
        let ok = std::env::current_exe().ok()
            .and_then(|p| p.parent().map(|dir| dir.join("engine/studio-engine.exe")))
            .is_some_and(|exe| {
                let fixture = run_engine(&exe, "snapshot", None, 12, None).is_ok_and(|v| v["schemaVersion"] == 1 && v["sections"]["Songs"].is_array());
                let presets = run_engine(&exe, "presets_selftest", None, 30, None).is_ok_and(|v| v["passed"] == true);
                let midi = run_engine(&exe, "presets_midi_selftest", None, 30, None).is_ok_and(|v| v["passed"] == true && v["nativeMidiImported"] == true && v["backupVerified"] == true && v["driveCopyVerified"] == true && v["slotRestoreVerified"] == true);
                fixture && presets && midi
            });
        std::process::exit(if ok { 0 } else { 1 });
    }
    #[cfg(windows)]
    let Some(_instance) = desktop_instance() else { return; };
    tauri::Builder::default()
        .manage(SnapshotGate::default())
        .on_window_event(|window,event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                if window.state::<SnapshotGate>().midi_busy.load(Ordering::Acquire) || window.state::<SnapshotGate>().updating.load(Ordering::Acquire) {
                    api.prevent_close();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![fixture_snapshot, presets_request, open_take5_backup_folder, open_take5_drive_folder, update_check, update_install])
        .run(tauri::generate_context!())
        .expect("Studio Manager preview could not start");
}
