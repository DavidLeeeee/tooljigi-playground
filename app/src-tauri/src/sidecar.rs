//! The Python server as a child process.
//!
//! 1. A random token goes in on stdin (never on the command line: other processes can read that).
//! 2. The server answers `READY port=<n>` on stdout and listens on 127.0.0.1 only.
//! 3. When this app quits, stdin closes and the server stops by itself; we also kill it.

use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{Condvar, Mutex};
use std::time::Duration;

use rand::RngCore;
use tauri::{AppHandle, Manager};

const KEEP_LINES: usize = 2000;

pub fn new_token() -> String {
    let mut bytes = [0u8; 32];
    rand::rng().fill_bytes(&mut bytes);
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

#[derive(Default)]
struct Shared {
    port: Option<u16>,
    exited: Option<String>,
    log: VecDeque<String>,
}

pub struct Sidecar {
    child: Mutex<Option<Child>>,
    stdin: Mutex<Option<ChildStdin>>,
    shared: std::sync::Arc<(Mutex<Shared>, Condvar)>,
}

fn push(shared: &(Mutex<Shared>, Condvar), line: String) {
    let mut s = shared.0.lock().unwrap();
    if s.log.len() >= KEEP_LINES {
        s.log.pop_front();
    }
    if s.port.is_none() {
        if let Some(rest) = line.strip_prefix("READY port=") {
            if let Ok(port) = rest.trim().parse() {
                s.port = Some(port);
                shared.1.notify_all();
            }
        }
    }
    s.log.push_back(line);
}

/// Which server to start:
/// - TOOLJIGI_PLAYGROUND_SERVER (a command line, e.g. `uv run --project ../server playground-server`), or
/// - in a debug build, `uv run` on the server folder of this repository, or
/// - the bundled PyInstaller build in resources/server/.
fn command(app: &AppHandle) -> Result<Command, String> {
    if let Ok(line) = std::env::var("TOOLJIGI_PLAYGROUND_SERVER") {
        let mut parts = line.split_whitespace();
        let program = parts.next().ok_or("TOOLJIGI_PLAYGROUND_SERVER is empty")?;
        let mut cmd = Command::new(program);
        cmd.args(parts);
        return Ok(cmd);
    }
    if cfg!(debug_assertions) {
        let server = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join("..").join("server");
        let mut cmd = Command::new("uv");
        cmd.arg("run").arg("--project").arg(server).arg("playground-server");
        return Ok(cmd);
    }
    let dir = app.path().resource_dir().map_err(|e| e.to_string())?.join("server");
    let exe = dir.join(if cfg!(windows) { "playground-server.exe" } else { "playground-server" });
    if !exe.exists() {
        return Err(format!("server not found: {}", exe.display()));
    }
    let mut cmd = Command::new(exe);
    cmd.current_dir(dir);
    Ok(cmd)
}

impl Sidecar {
    pub fn start(app: &AppHandle, token: &str) -> Result<Self, Box<dyn std::error::Error>> {
        let mut cmd = command(app)?;
        cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        cmd.env("PYTHONUNBUFFERED", "1").env("PYTHONIOENCODING", "utf-8");
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        let shared = std::sync::Arc::new((Mutex::new(Shared::default()), Condvar::new()));
        let mut child = match cmd.spawn() {
            Ok(child) => child,
            Err(err) => {
                let message = format!("서버를 실행하지 못했습니다: {err}");
                shared.0.lock().unwrap().exited = Some(message.clone());
                push(&shared, message);
                return Ok(Self { child: Mutex::new(None), stdin: Mutex::new(None), shared });
            }
        };
        let mut stdin = child.stdin.take().ok_or("no stdin")?;
        stdin.write_all(format!("{token}\n").as_bytes())?;
        stdin.flush()?;

        for (stream, prefix) in [
            (child.stdout.take().map(|s| Box::new(s) as Box<dyn std::io::Read + Send>), ""),
            (child.stderr.take().map(|s| Box::new(s) as Box<dyn std::io::Read + Send>), "[stderr] "),
        ] {
            if let Some(stream) = stream {
                let shared = shared.clone();
                std::thread::spawn(move || {
                    for line in BufReader::new(stream).lines().map_while(Result::ok) {
                        push(&shared, format!("{prefix}{line}"));
                    }
                    if prefix.is_empty() {
                        let mut s = shared.0.lock().unwrap();
                        if s.exited.is_none() {
                            s.exited = Some("서버가 종료되었습니다".into());
                        }
                        shared.1.notify_all();
                    }
                });
            }
        }
        Ok(Self { child: Mutex::new(Some(child)), stdin: Mutex::new(Some(stdin)), shared })
    }

    pub fn wait_ready(&self, timeout: Duration) -> Result<u16, String> {
        let (lock, ready) = &*self.shared;
        let guard = lock.lock().unwrap();
        let (guard, _) = ready
            .wait_timeout_while(guard, timeout, |s| s.port.is_none() && s.exited.is_none())
            .unwrap();
        if let Some(port) = guard.port {
            return Ok(port);
        }
        let tail: Vec<String> = guard.log.iter().rev().take(15).rev().cloned().collect();
        Err(format!(
            "{}\n{}",
            guard.exited.clone().unwrap_or_else(|| "서버가 제시간에 준비되지 않았습니다".into()),
            tail.join("\n")
        ))
    }

    pub fn log_tail(&self, n: usize) -> Vec<String> {
        let s = self.shared.0.lock().unwrap();
        s.log.iter().rev().take(n).rev().cloned().collect()
    }

    pub fn stop(&self) {
        self.stdin.lock().unwrap().take(); // closing stdin asks the server to stop
        if let Some(mut child) = self.child.lock().unwrap().take() {
            for _ in 0..20 {
                if let Ok(Some(_)) = child.try_wait() {
                    return;
                }
                std::thread::sleep(Duration::from_millis(100));
            }
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}
