import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { ConsoleEvent } from "../../api/types";
import { useApp, useEvents } from "../../state/app";
import { VERDICT, fmtTime } from "../ui";
import { DetailPanel } from "./DetailPanel";

const LAYERS = ["REQ", "AGENT", "JIGI", "TOOL", "MANUAL", "SYS"] as const;
const VERDICTS = ["allow", "deny", "ask", "modify"] as const;
const SHOWN = 1500;
const WIDTH_KEY = "tooljigi-playground.console-width";

function savedWidth(): number {
  try {
    const n = Number(localStorage.getItem(WIDTH_KEY));
    return n >= 360 ? n : Math.round(window.innerWidth * 0.45);
  } catch {
    return Math.round(window.innerWidth * 0.45);
  }
}

const LAYER_COLOR: Record<string, string> = {
  REQ: "#e5e7eb",
  AGENT: "var(--color-v-model)",
  JIGI: "#93c5fd",
  TOOL: "#f9fafb",
  MANUAL: "#f9a8d4",
  SYS: "var(--color-v-sys)",
};

export function symbolOf(e: ConsoleEvent): { sym: string; color: string } {
  if (
    e.layer === "JIGI" &&
    (e.kind === "decision" || e.kind === "gate" || e.kind === "approval.answered" || e.kind === "approval.requested")
  ) {
    const v = VERDICT[e.verdict ?? ""];
    if (v) return { sym: v.sym, color: v.color };
  }
  if (e.level === "error") return { sym: "✖", color: "var(--color-v-deny)" };
  switch (e.layer) {
    case "REQ":
      return { sym: e.kind === "request.end" ? "◀" : "▶", color: "#e5e7eb" };
    case "AGENT":
      return { sym: e.kind === "tools.visible" ? "◇" : "◆", color: "var(--color-v-model)" };
    case "JIGI":
      return { sym: "●", color: "#93c5fd" };
    case "TOOL":
      return { sym: e.kind === "scope_blocked" ? "⛔" : "■", color: e.kind === "scope_blocked" ? "var(--color-v-ask)" : "#f9fafb" };
    case "MANUAL":
      return { sym: "▷", color: "#f9a8d4" };
    default:
      return { sym: "·", color: "var(--color-v-sys)" };
  }
}

interface Filters {
  layers: Set<string>;
  verdicts: Set<string>;
  text: string;
  debug: boolean;
}

function matches(e: ConsoleEvent, f: Filters, focus: string | null): boolean {
  if (!f.layers.has(e.layer)) return false;
  if (!f.debug && e.level === "debug") return false;
  if (focus && e.request_id !== focus && e.call_id !== focus && !e.call_id?.startsWith(`${focus}.`)) return false;
  if (f.verdicts.size && !(e.verdict && f.verdicts.has(e.verdict))) return false;
  if (f.text) {
    const t = f.text.toLowerCase();
    const hay =
      `${e.message} ${e.tool ?? ""} ${e.person?.name ?? ""} ${e.person?.id ?? ""} ${e.reason ?? ""} ${e.gate ?? ""}`.toLowerCase();
    if (!hay.includes(t)) return false;
  }
  return true;
}

function plain(e: ConsoleEvent): string {
  return `${fmtTime(e.ts)}  ${symbolOf(e).sym} ${e.layer.padEnd(6)} ${(e.call_id ?? e.request_id ?? "").padEnd(7)} ${e.message}`;
}

export function Console() {
  const { select, selected, focus, setFocus, events: store } = useApp();
  const all = useEvents();
  const [open, setOpen] = useState(true);
  const [width, setWidth] = useState(savedWidth);
  const [paused, setPaused] = useState<ConsoleEvent[] | null>(null);
  const [cleared, setCleared] = useState(0);
  const [filters, setFilters] = useState<Filters>({ layers: new Set(LAYERS), verdicts: new Set(), text: "", debug: false });
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);

  const source = paused ?? all;
  const lines = useMemo(() => {
    const out = source.filter((e) => e.seq > cleared && matches(e, filters, focus));
    return out.slice(-SHOWN);
  }, [source, cleared, filters, focus]);

  useLayoutEffect(() => {
    const el = scroller.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [lines, open, width]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "`" && e.ctrlKey) setOpen((o) => !o);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const toggle = (set: Set<string>, value: string) => {
    const next = new Set(set);
    if (next.has(value)) next.delete(value);
    else next.add(value);
    return next;
  };

  const startDrag = (ev: React.MouseEvent) => {
    ev.preventDefault();
    const startX = ev.clientX;
    const start = width;
    let last = start;
    const move = (m: MouseEvent) => {
      last = Math.min(Math.max(start + (startX - m.clientX), 360), window.innerWidth - 520);
      setWidth(last);
    };
    const up = () => {
      try {
        localStorage.setItem(WIDTH_KEY, String(last));
      } catch {
        // not kept: fine
      }
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };

  const exportLines = () => {
    const blob = new Blob([lines.map((l) => JSON.stringify(l)).join("\n") + "\n"], { type: "application/jsonl" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `console-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.jsonl`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  if (!open)
    return (
      <button
        className="term flex w-8 shrink-0 flex-col items-center gap-2 border-l border-black pt-3 text-[12px] text-term-ink hover:text-white"
        onClick={() => setOpen(true)}
        title="콘솔 펴기 (Ctrl+`)"
      >
        <span>◀</span>
        <span style={{ writingMode: "vertical-rl" }}>콘솔 · {all.length}</span>
      </button>
    );

  return (
    <div className="relative flex shrink-0 flex-col border-l border-black" style={{ width }}>
      <div
        className="absolute inset-y-0 -left-1 z-10 w-2 cursor-col-resize hover:bg-blue-500/40"
        onMouseDown={startDrag}
        title="너비 조절"
      />
      <div className="term flex min-h-0 flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-white/10 px-3 py-1.5 text-[12px]">
          <button className="text-term-ink hover:text-white" onClick={() => setOpen(false)} title="콘솔 접기 (Ctrl+`)">
            ▶ 콘솔
          </button>
          <span className="text-term-dim">|</span>
          {LAYERS.map((l) => (
            <button
              key={l}
              onClick={() => setFilters((f) => ({ ...f, layers: toggle(f.layers, l) }))}
              className={filters.layers.has(l) ? "" : "line-through opacity-40"}
              style={{ color: LAYER_COLOR[l] }}
            >
              {l}
            </button>
          ))}
          <span className="text-term-dim">|</span>
          {VERDICTS.map((v) => (
            <button
              key={v}
              onClick={() => setFilters((f) => ({ ...f, verdicts: toggle(f.verdicts, v) }))}
              className={`rounded px-1 ${filters.verdicts.has(v) ? "bg-white/15" : "opacity-70"}`}
              style={{ color: VERDICT[v].color }}
              title={`${VERDICT[v].ko}만 보기`}
            >
              {VERDICT[v].sym} {VERDICT[v].ko}
            </button>
          ))}
          <input
            className="w-40 rounded border border-white/15 bg-black/40 px-2 py-0.5 text-term-ink outline-none placeholder:text-term-dim"
            placeholder="검색: 사람, 툴, 사유…"
            value={filters.text}
            onChange={(e) => setFilters((f) => ({ ...f, text: e.target.value }))}
          />
          <label className="flex items-center gap-1 text-term-dim">
            <input type="checkbox" checked={filters.debug} onChange={(e) => setFilters((f) => ({ ...f, debug: e.target.checked }))} />
            DEBUG
          </label>
          {focus && (
            <button
              className="rounded bg-blue-500/30 px-1.5 text-blue-200"
              onClick={() => setFocus(null)}
              title="이 흐름만 보는 중 · 클릭해서 해제"
            >
              ⌖ {focus} ✕
            </button>
          )}
          <span className="ml-auto flex gap-3 text-term-dim">
            <button className={paused ? "text-v-ask" : "hover:text-white"} onClick={() => setPaused(paused ? null : store.get())}>
              {paused ? "▶ 재개" : "❚❚ 일시정지"}
            </button>
            <button className="hover:text-white" onClick={() => setCleared(store.lastSeq())}>
              지우기
            </button>
            <button
              className="hover:text-white"
              onClick={() => void navigator.clipboard.writeText(selected ? JSON.stringify(selected, null, 2) : lines.map(plain).join("\n"))}
              title="선택한 줄은 JSON, 아니면 보이는 줄 전체를 텍스트로"
            >
              복사
            </button>
            <button className="hover:text-white" onClick={exportLines}>
              내보내기
            </button>
            <span>{lines.length}줄</span>
          </span>
        </div>
        <div
          ref={scroller}
          className="flex-1 overflow-auto px-1 py-1"
          onScroll={(e) => {
            const el = e.currentTarget;
            stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 30;
          }}
        >
          {lines.length === 0 && (
            <div className="px-2 py-1 text-term-dim">아직 이벤트가 없습니다. 테스트 화면에서 질문하거나 툴을 직접 실행해 보세요.</div>
          )}
          {lines.map((e, i) => (
            <Line key={e.seq} e={e} next={lines[i + 1]} selected={selected?.seq === e.seq} onSelect={() => select(e)} onFocus={setFocus} />
          ))}
        </div>
      </div>
      <DetailPanel />
    </div>
  );
}

function Line({
  e,
  next,
  selected,
  onSelect,
  onFocus,
}: {
  e: ConsoleEvent;
  next?: ConsoleEvent;
  selected: boolean;
  onSelect: () => void;
  onFocus: (id: string) => void;
}) {
  const { sym, color } = symbolOf(e);
  const id = e.call_id ?? e.request_id ?? "";
  const isGate = e.layer === "JIGI" && e.kind === "gate";
  const dim = e.level === "debug";
  if (isGate) {
    const last = !(next && next.layer === "JIGI" && next.kind === "gate" && next.call_id === e.call_id);
    return (
      <div
        onClick={onSelect}
        className={`flex cursor-pointer whitespace-pre rounded-sm px-1 hover:bg-white/5 ${selected ? "bg-term-sel" : ""} ${dim ? "opacity-60" : ""}`}
      >
        <span className="text-term-dim">{fmtTime(e.ts)}</span>
        <span className="text-term-dim">
          {"     "}
          {last ? "└" : "├"}{" "}
        </span>
        <span className="inline-block w-[13ch] text-term-ink">{e.gate}</span>
        <span style={{ color }}>
          {sym} {e.verdict}
        </span>
        {e.reason && (
          <span className="text-term-dim">
            {"   "}({e.reason})
          </span>
        )}
      </div>
    );
  }
  return (
    <div
      onClick={onSelect}
      className={`flex cursor-pointer items-start gap-2 whitespace-pre-wrap rounded-sm px-1 hover:bg-white/5 ${selected ? "bg-term-sel" : ""} ${dim ? "opacity-60" : ""} ${e.level === "error" ? "bg-red-500/10" : ""}`}
    >
      <span className="shrink-0 text-term-dim">{fmtTime(e.ts)}</span>
      <span className="w-3 shrink-0 text-center" style={{ color }}>
        {sym}
      </span>
      <span className="min-w-[6ch] shrink-0 whitespace-nowrap" style={{ color: LAYER_COLOR[e.layer] }}>
        {e.layer}
        {e.layer === "MANUAL" && <span className="opacity-80">({e.person?.name ?? e.person?.id ?? "호출자 없음"})</span>}
      </span>
      <button
        className="w-[7ch] shrink-0 text-left text-term-dim hover:text-blue-300 hover:underline"
        onClick={(ev) => {
          ev.stopPropagation();
          if (id) onFocus(e.call_id ?? e.request_id ?? id);
        }}
        title={id ? "이 흐름만 보기" : undefined}
      >
        {id}
      </button>
      <span className="min-w-0 break-all" style={e.layer === "JIGI" && e.kind === "decision" ? { color } : undefined}>
        {e.message}
        {e.duration_ms !== undefined && e.layer !== "REQ" && (
          <span className="text-term-dim"> · {e.duration_ms < 1 ? e.duration_ms.toFixed(2) : Math.round(e.duration_ms)}ms</span>
        )}
      </span>
    </div>
  );
}
