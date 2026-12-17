// Everything that only exists in the desktop shell (Tauri) lives here: the sidecar connection,
// Windows notifications, the global kill-switch shortcut. In a plain browser (development)
// the app connects to `playground-server --dev`.

export interface Connection {
  base: string;
  token: string;
}

export const isTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
export const KILL_SHORTCUT = "Ctrl+Alt+K";

export async function connect(): Promise<Connection> {
  if (isTauri) {
    const { invoke } = await import("@tauri-apps/api/core");
    const info = await invoke<{ port: number; token: string }>("server_info");
    return { base: `http://127.0.0.1:${info.port}`, token: info.token };
  }
  const port = import.meta.env.VITE_SERVER_PORT ?? "8765";
  const token = import.meta.env.VITE_SERVER_TOKEN ?? "dev-token";
  return { base: `http://127.0.0.1:${port}`, token };
}

export async function notify(title: string, body: string): Promise<void> {
  if (isTauri) {
    const n = await import("@tauri-apps/plugin-notification");
    let granted = await n.isPermissionGranted();
    if (!granted) granted = (await n.requestPermission()) === "granted";
    if (granted) n.sendNotification({ title, body });
    return;
  }
  if ("Notification" in window && Notification.permission === "granted") new Notification(title, { body });
}

/** The shell writes the STOP file itself when the shortcut is pressed (works even if the server hangs)
 * and tells the screen, which then calls the API so the console shows it. */
export async function onKillShortcut(handler: () => void): Promise<() => void> {
  if (!isTauri) return () => {};
  const { listen } = await import("@tauri-apps/api/event");
  return await listen("kill-switch-pressed", () => handler());
}

export async function forceStop(): Promise<void> {
  if (!isTauri) return;
  const { invoke } = await import("@tauri-apps/api/core");
  await invoke("force_stop");
}

export async function serverLog(): Promise<string[]> {
  if (!isTauri) return [];
  const { invoke } = await import("@tauri-apps/api/core");
  return await invoke<string[]>("sidecar_log");
}
