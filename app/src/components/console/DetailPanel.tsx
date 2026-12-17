import { useMemo } from "react";
import { useApp, useEvents } from "../../state/app";
import { Json, VERDICT, fmtTime } from "../ui";

// Click a console line: the raw event, plus the Decision and CallContext a developer's own
// code would receive for that call.
export function DetailPanel() {
  const { selected, select, setFocus } = useApp();
  const all = useEvents();
  const callEvents = useMemo(
    () => (selected?.call_id ? all.filter((e) => e.call_id === selected.call_id) : []),
    [all, selected],
  );
  if (!selected) return null;
  const decision = [...callEvents].reverse().find((e) => e.layer === "JIGI" && e.kind === "decision");
  const proposed = callEvents.find((e) => e.kind === "tool.proposed" || e.layer === "MANUAL");
  const data = (decision?.data ?? {}) as { args?: unknown; trail?: { gate: string; verdict: string; reason: string }[]; session?: string; phase?: string; modified?: boolean };

  return (
    <aside className="flex h-[45%] min-h-[220px] shrink-0 flex-col border-t-2 border-black bg-white">
      <div className="flex items-center justify-between border-b border-line px-3 py-2">
        <div className="text-sm font-semibold">
          상세 <span className="ml-1 text-sub">#{selected.seq} · {selected.layer} {selected.kind}</span>
        </div>
        <button className="text-sub hover:text-ink" onClick={() => select(null)} aria-label="닫기">✕</button>
      </div>
      <div className="flex-1 space-y-4 overflow-auto p-3 text-sm">
        <div className="text-sub">{fmtTime(selected.ts)} · {selected.message}</div>
        {selected.call_id && (
          <button className="btn" onClick={() => setFocus(selected.call_id!)}>⌖ 이 호출({selected.call_id})만 콘솔에 보기</button>
        )}
        {decision && (
          <div>
            <div className="mb-1 font-semibold">Decision</div>
            <div className="card divide-y divide-line">
              <Row k="verdict" v={<span style={{ color: VERDICT[decision.verdict ?? ""]?.color }}>{VERDICT[decision.verdict ?? ""]?.sym} {decision.verdict}</span>} />
              <Row k="reason" v={decision.reason ?? ""} />
              <Row k="gate" v={decision.gate ?? "—"} />
              <Row k="args" v={data.modified ? "변경됨 (modify)" : "그대로"} />
              <div className="px-2.5 py-1.5">
                <div className="mb-1 text-sub">trail</div>
                {(data.trail ?? []).map((t, i) => (
                  <div key={i} className="code flex gap-2">
                    <span className="w-24">{t.gate}</span>
                    <span style={{ color: VERDICT[t.verdict]?.color }}>{VERDICT[t.verdict]?.sym ?? "·"} {t.verdict}</span>
                    <span className="truncate text-sub" title={t.reason}>{t.reason}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
        {decision && (
          <div>
            <div className="mb-1 font-semibold">CallContext</div>
            <Json
              value={{
                tool: decision.tool,
                args: data.args ?? (proposed?.data as { args?: unknown } | undefined)?.args,
                principal: decision.person ? { id: decision.person.id, roles: decision.person.roles } : null,
                phase: data.phase ?? "call",
                session: data.session,
              }}
            />
          </div>
        )}
        <div>
          <div className="mb-1 font-semibold">원본 이벤트</div>
          <Json value={selected} dark />
        </div>
      </div>
    </aside>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex gap-2 px-2.5 py-1.5">
      <span className="w-16 shrink-0 text-sub">{k}</span>
      <span className="min-w-0 break-all">{v}</span>
    </div>
  );
}
