import { useEffect, useState } from "react";
import { useLoad } from "./ui";
import { useApp } from "../state/app";

/** Which folder the file tools reach, chosen right where the AI is asked (AI-Docs/09, 2026-12-17). */
export function WorkspaceBar() {
  const { client, toast } = useApp();
  const health = useLoad(() => client.health(), []);
  const settings = useLoad(() => client.settings(), []);
  const [mode, setMode] = useState<"demo" | "mine">("demo");
  const [folder, setFolder] = useState("");
  const [readOnly, setReadOnly] = useState(true);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!settings.data) return;
    setMode(settings.data.workspace_folder ? "mine" : "demo");
    setFolder(settings.data.workspace_folder);
    setReadOnly(settings.data.workspace_read_only);
  }, [settings.data]);

  const apply = async (patch: { workspace_folder?: string; workspace_read_only?: boolean }) => {
    setBusy(true);
    try {
      const next = await client.saveSettings(patch);
      toast(next.workspace_folder ? `작업 폴더: ${next.workspace_folder}` : "데모 작업 폴더로 바꿨습니다");
      settings.reload();
      health.reload();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  const h = health.data;
  const saved = settings.data?.workspace_folder ?? "";
  const dirty = mode === "mine" && folder.trim() !== saved;

  return (
    <div className="card px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-semibold">📁 작업 폴더</span>
        <div className="flex overflow-hidden rounded-md border border-line">
          <button
            className={`px-3 py-1 ${mode === "demo" ? "bg-brand text-white" : "bg-white hover:bg-bg2"}`}
            disabled={busy}
            onClick={() => {
              setMode("demo");
              if (saved) void apply({ workspace_folder: "" });
            }}
          >
            데모 (연습용 파일)
          </button>
          <button
            className={`border-l border-line px-3 py-1 ${mode === "mine" ? "bg-brand text-white" : "bg-white hover:bg-bg2"}`}
            disabled={busy}
            onClick={() => setMode("mine")}
          >
            내 폴더
          </button>
        </div>
        {mode === "mine" && (
          <>
            <input
              className="input code min-w-64 flex-1"
              placeholder={"폴더 경로 붙여넣기 (예: C:\\Users\\me\\project)"}
              value={folder}
              onChange={(e) => setFolder(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && folder.trim() && void apply({ workspace_folder: folder, workspace_read_only: readOnly })}
            />
            <button className="btn btn-primary" disabled={busy || !folder.trim() || !dirty} onClick={() => void apply({ workspace_folder: folder, workspace_read_only: readOnly })}>
              적용
            </button>
            <label className="flex items-center gap-1" title="쓰기·삭제는 툴이 거절합니다. 꺼도 삭제는 휴지통으로만 갑니다.">
              <input
                type="checkbox"
                checked={readOnly}
                disabled={busy}
                onChange={(e) => {
                  setReadOnly(e.target.checked);
                  if (saved) void apply({ workspace_read_only: e.target.checked });
                }}
              />
              읽기 전용
            </label>
          </>
        )}
      </div>
      <p className="mt-1.5 text-xs text-sub">
        {h?.workspace_demo === false ? (
          <>
            지금 AI는 <span className="code text-ink">{h.workspace}</span>만 볼 수 있습니다 ({h.workspace_read_only ? "읽기 전용" : "쓰기 가능"}). 그 밖의 폴더와
            .env·키 파일·.git 같은 비밀 파일은 읽지 못합니다.
          </>
        ) : (
          <>
            지금 AI는 데모 폴더 <span className="code">{h?.workspace ?? "…"}</span>의 연습용 파일(회의록.txt, 고객명단.csv 등)만 볼 수 있습니다. 실제 폴더로 해 보려면
            "내 폴더"를 고르세요.
          </>
        )}
      </p>
    </div>
  );
}
