import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";

// Verdicts always show a symbol as well as a color (AI-Docs/06: never color alone).
export const VERDICT: Record<string, { sym: string; color: string; ko: string }> = {
  allow: { sym: "✔", color: "var(--color-v-allow)", ko: "허용" },
  deny: { sym: "✖", color: "var(--color-v-deny)", ko: "거부" },
  ask: { sym: "?", color: "var(--color-v-ask)", ko: "승인 필요" },
  modify: { sym: "✎", color: "var(--color-v-modify)", ko: "인자 변경" },
  abstain: { sym: "·", color: "var(--color-term-dim)", ko: "의견 없음" },
  hidden: { sym: "⊘", color: "#9ca3af", ko: "목록에서 숨김" },
};

export function Verdict({ v, label = false, light = false }: { v?: string | null; label?: boolean; light?: boolean }) {
  const info = VERDICT[v ?? ""] ?? { sym: "•", color: "#9ca3af", ko: v ?? "" };
  const color = light && v === "ask" ? "#a16207" : light && v === "allow" ? "#15803d" : info.color;
  return (
    <span style={{ color }} className="font-semibold whitespace-nowrap" title={info.ko}>
      {info.sym}
      {label && <span className="ml-1 font-normal">{info.ko}</span>}
    </span>
  );
}

const GRADE: Record<string, string> = {
  read: "bg-emerald-50 text-emerald-700 border-emerald-200",
  write: "bg-blue-50 text-blue-700 border-blue-200",
  danger: "bg-red-50 text-red-700 border-red-200",
  fake: "bg-amber-50 text-amber-700 border-amber-200",
};

export function Grade({ grade }: { grade: string }) {
  return <span className={`badge ${GRADE[grade] ?? ""}`}>{grade}</span>;
}

export function Modal({ title, onClose, children, wide }: { title: ReactNode; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/30" onMouseDown={onClose}>
      <div className={`card shadow-xl max-h-[85vh] overflow-auto ${wide ? "w-[860px]" : "w-[520px]"}`} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
          <div className="font-semibold">{title}</div>
          <button className="text-sub hover:text-ink" onClick={onClose} aria-label="닫기">✕</button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </div>
  );
}

export function Json({ value, dark }: { value: unknown; dark?: boolean }) {
  return (
    <pre className={`code whitespace-pre-wrap break-all rounded-md p-2.5 ${dark ? "term" : "bg-bg2 border border-line"}`}>
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function Section({ title, right, children }: { title: ReactNode; right?: ReactNode; children: ReactNode }) {
  return (
    <section className="card">
      <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
        <h2 className="font-semibold">{title}</h2>
        <div className="flex gap-2">{right}</div>
      </div>
      <div className="p-4">{children}</div>
    </section>
  );
}

/** Load data and reload it on demand. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[] = []): { data: T | null; error: string | null; reload: () => void; loading: boolean } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(load, deps);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    run()
      .then((d) => alive && (setData(d), setError(null)))
      .catch((e: Error) => alive && setError(e.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [run, tick]);
  return { data, error, reload: () => setTick((t) => t + 1), loading };
}

export function ErrorLine({ error }: { error: string | null }) {
  return error ? <div className="text-sm text-red-600">{error}</div> : null;
}

export function Copy({ text, label = "복사" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      className="btn"
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setDone(true);
          setTimeout(() => setDone(false), 1500);
        });
      }}
    >
      {done ? "복사됨" : label}
    </button>
  );
}

export function fmtTime(ts: string | number): string {
  const d = typeof ts === "number" ? new Date(ts * 1000) : new Date(ts);
  const p = (n: number, w = 2) => String(n).padStart(w, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}.${p(d.getMilliseconds(), 3)}`;
}

export function short(value: unknown, n = 60): string {
  const s = typeof value === "string" ? value : JSON.stringify(value);
  return s && s.length > n ? `${s.slice(0, n)}…` : (s ?? "");
}
