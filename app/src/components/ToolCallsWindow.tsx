import { useMemo, useState } from "react";
import type { ConsoleEvent } from "../api/types";
import { useEvents } from "../state/app";
import { Json, Modal, VERDICT, Verdict, fmtTime } from "./ui";

export interface CallSummary {
  call_id: string | null;
  tool: string;
  verdict: string;
  reason: string;
  gate: string | null;
  ran?: string;
}

interface CallDetail {
  proposed?: ConsoleEvent;
  decision?: ConsoleEvent;
  result?: ConsoleEvent;
  failed?: ConsoleEvent;
}

function detailOf(events: ConsoleEvent[], callId: string | null): CallDetail {
  const out: CallDetail = {};
  if (!callId) return out;
  for (const e of events) {
    if (e.call_id !== callId) continue;
    if (e.kind === "tool.proposed" || (e.layer === "MANUAL" && e.kind === "run")) out.proposed = e;
    else if (e.layer === "JIGI" && e.kind === "decision") out.decision = e;
    else if (e.layer === "TOOL" && e.kind === "run.end") out.result = e;
    else if (e.layer === "TOOL" && (e.kind === "scope_blocked" || e.kind === "error")) out.failed = e;
  }
  return out;
}

function status(call: CallSummary, d: CallDetail): { text: string; tone: string } {
  if (d.result) return { text: `실행됨 · ${Math.round(d.result.duration_ms ?? 0)}ms`, tone: "text-green-700" };
  if (d.failed?.kind === "scope_blocked") return { text: "정책은 허용, 툴이 거절", tone: "text-amber-700" };
  if (d.failed) return { text: "실행 중 오류", tone: "text-red-700" };
  if (call.verdict === "deny") return { text: `거부 · ${call.gate ?? ""}`, tone: "text-red-700" };
  if (call.verdict === "ask") return { text: "승인 대기", tone: "text-amber-700" };
  return { text: "결과 없음", tone: "text-sub" };
}

/** One window per AI request: every tool call on the left, its arguments, decision and result on the right. */
export function ToolCallsWindow({ title, calls, initial, onClose }: { title: string; calls: CallSummary[]; initial?: string | null; onClose: () => void }) {
  const events = useEvents();
  const [selected, setSelected] = useState<string | null>(initial ?? calls[0]?.call_id ?? null);
  const details = useMemo(() => new Map(calls.map((c) => [c.call_id, detailOf(events, c.call_id)])), [events, calls]);
  const call = calls.find((c) => c.call_id === selected) ?? calls[0];
  const d = call ? (details.get(call.call_id) ?? {}) : {};
  const asked = (d.proposed?.data?.args ?? null) as Record<string, unknown> | null;
  const final = ((d.decision?.data as { args?: Record<string, unknown> } | undefined)?.args ?? null) as Record<string, unknown> | null;
  const modified = !!(d.decision?.data as { modified?: boolean } | undefined)?.modified;
  const trail = ((d.decision?.data as { trail?: { gate: string; verdict: string; reason: string }[] } | undefined)?.trail ?? []);

  return (
    <Modal title={<span>툴별 결과 <span className="ml-1 text-sm font-normal text-sub">{title}</span></span>} onClose={onClose} wide>
      <div className="flex h-[62vh] gap-3 text-sm">
        <ul className="w-56 shrink-0 space-y-1 overflow-auto">
          {calls.map((c, i) => {
            const s = status(c, details.get(c.call_id) ?? {});
            return (
              <li key={`${c.call_id}-${i}`}>
                <button
                  onClick={() => setSelected(c.call_id)}
                  className={`w-full rounded-md border px-2.5 py-1.5 text-left ${c.call_id === call?.call_id ? "border-brand bg-blue-50" : "border-line hover:bg-bg2"}`}
                >
                  <div className="flex items-center gap-1.5">
                    <Verdict v={c.verdict} light />
                    <span className="code truncate">{c.tool}</span>
                    <span className="ml-auto text-[11px] text-sub">{c.call_id}</span>
                  </div>
                  <div className={`mt-0.5 text-[11px] ${s.tone}`}>{s.text}</div>
                </button>
              </li>
            );
          })}
        </ul>
        {call ? (
          <div className="min-w-0 flex-1 space-y-4 overflow-auto pr-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="code text-base font-semibold">{call.tool}</span>
              <Verdict v={call.verdict} light label />
              <span className="text-sub">{call.gate ? `${call.gate}: ` : ""}{call.reason}</span>
              {d.proposed && <span className="ml-auto text-xs text-sub">{fmtTime(d.proposed.ts)}</span>}
            </div>

            <Block title={modified ? "인자 (tooljigi가 바꿈: 모델이 보낸 값 → 실제로 쓰인 값)" : "인자"}>
              {modified && asked ? (
                <div className="grid grid-cols-2 gap-2">
                  <Json value={asked} />
                  <Json value={final} />
                </div>
              ) : (
                <Json value={final ?? asked ?? {}} />
              )}
            </Block>

            <Block title="결과">
              {d.result ? (
                <Json value={(d.result.data as { result?: unknown } | undefined)?.result ?? null} />
              ) : d.failed ? (
                <div className={`rounded-md border p-2.5 ${d.failed.kind === "scope_blocked" ? "border-amber-200 bg-amber-50" : "border-red-200 bg-red-50"}`}>
                  {d.failed.message}
                  {(d.failed.data as { error?: string } | undefined)?.error && <div className="code mt-1 text-xs">{String((d.failed.data as { error?: string }).error)}</div>}
                </div>
              ) : call.verdict === "deny" ? (
                <div className="rounded-md border border-red-200 bg-red-50 p-2.5">실행되지 않았습니다. tooljigi가 실행 전에 막았습니다.</div>
              ) : (
                <div className="text-sub">아직 결과가 없습니다.</div>
              )}
            </Block>

            <Block title="게이트별 판정 (trail)">
              {trail.length === 0 ? (
                <div className="text-sub">기록 없음</div>
              ) : (
                <table className="tbl">
                  <tbody>
                    {trail.map((t, i) => (
                      <tr key={i}>
                        <td className="code w-28">{t.gate}</td>
                        <td className="w-28" style={{ color: VERDICT[t.verdict]?.color }}>{VERDICT[t.verdict]?.sym ?? "·"} {t.verdict}</td>
                        <td className="text-sub">{t.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Block>
            <p className="text-xs text-sub">콘솔에 남은 사본이라 민감값은 가려지고 긴 내용은 잘려 있을 수 있습니다.</p>
          </div>
        ) : (
          <div className="text-sub">툴 호출이 없습니다.</div>
        )}
      </div>
    </Modal>
  );
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-1 font-semibold">{title}</div>
      {children}
    </div>
  );
}
