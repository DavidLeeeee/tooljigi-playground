import { useEffect, useMemo, useState } from "react";
import type { RunResult, ToolInfo } from "../api/types";
import { useApp } from "../state/app";
import { Json, Verdict } from "./ui";

// Run one tool without the AI: the same jigi.execute path, shown as MANUAL on the console.
export function ManualRun({ tools, initial }: { tools: ToolInfo[]; initial?: string }) {
  const { client, personId, noCaller, toast } = useApp();
  const [tool, setTool] = useState(initial ?? tools[0]?.name ?? "");
  const info = useMemo(() => tools.find((t) => t.name === tool), [tools, tool]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [result, setResult] = useState<RunResult | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (initial) setTool(initial);
  }, [initial]);
  useEffect(() => {
    const next: Record<string, string> = {};
    for (const [k, p] of Object.entries(info?.schema ?? {})) next[k] = p.default === null || p.default === undefined ? "" : typeof p.default === "string" ? p.default : JSON.stringify(p.default);
    setValues(next);
    setResult(null);
  }, [info]);

  const run = async () => {
    if (!info) return;
    const args: Record<string, unknown> = {};
    for (const [k, p] of Object.entries(info.schema)) {
      const raw = values[k] ?? "";
      if (raw === "" && !p.required) continue;
      if (/^(int|float)\b/.test(p.type)) args[k] = Number(raw);
      else if (/^(dict|list)\b/.test(p.type)) {
        try {
          args[k] = raw === "" ? null : JSON.parse(raw);
        } catch {
          toast(`${k}: JSON 형식이 아닙니다`, "error");
          return;
        }
      } else args[k] = raw;
    }
    setBusy(true);
    try {
      setResult(await client.manualRun(noCaller ? null : personId, info.name, args, noCaller));
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <select className="input" value={tool} onChange={(e) => setTool(e.target.value)}>
          {tools.map((t) => (
            <option key={t.name} value={t.name}>
              {t.label_ko} ({t.name})
            </option>
          ))}
        </select>
        <button className="btn btn-primary" disabled={busy || !info} onClick={() => void run()}>
          {busy ? "실행 중…" : "▷ 직접 실행"}
        </button>
        <span className="text-xs text-sub">AI 없이 jigi.execute로 실행 · 승인 필요한 툴은 승인 창이 뜹니다</span>
      </div>
      {info && Object.keys(info.schema).length > 0 && (
        <div className="grid grid-cols-[140px_1fr] items-center gap-2">
          {Object.entries(info.schema).map(([k, p]) => (
            <div key={k} className="contents">
              <label className="code text-sub">
                {k}
                {p.required && <span className="text-red-600">*</span>}
                <div className="text-[11px]">{p.type}</div>
              </label>
              {k === "content" || k === "body" || k === "text" ? (
                <textarea className="input code h-20" value={values[k] ?? ""} onChange={(e) => setValues((v) => ({ ...v, [k]: e.target.value }))} />
              ) : (
                <input className="input code" value={values[k] ?? ""} onChange={(e) => setValues((v) => ({ ...v, [k]: e.target.value }))} />
              )}
            </div>
          ))}
        </div>
      )}
      {result && (
        <div className="card p-3 text-sm">
          {result.ran ? (
            result.refused_by_tool ? (
              <div><span className="font-semibold text-amber-700">⛔ 정책은 허용, 툴이 거절</span> — {result.refused_by_tool}</div>
            ) : (
              <div className="space-y-2">
                <div><Verdict v="allow" light label /> 실행됨 <span className="text-sub">· {result.request_id}</span></div>
                <Json value={result.result} />
              </div>
            )
          ) : (
            <div>
              <Verdict v={result.verdict} light label /> <b>{result.gate}</b>: {result.reason} <span className="text-sub">· {result.request_id}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
