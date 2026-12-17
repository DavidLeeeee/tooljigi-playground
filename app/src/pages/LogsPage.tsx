import { useState } from "react";
import type { VerifyResult } from "../api/types";
import { ErrorLine, Json, Modal, Section, VERDICT, useLoad } from "../components/ui";
import { useApp } from "../state/app";

type Tab = "audit" | "diag";

export function LogsPage() {
  const [tab, setTab] = useState<Tab>("audit");
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex gap-1">
        <button className={`btn ${tab === "audit" ? "btn-primary" : ""}`} onClick={() => setTab("audit")}>감사 로그</button>
        <button className={`btn ${tab === "diag" ? "btn-primary" : ""}`} onClick={() => setTab("diag")}>진단 로그</button>
        <Bundle />
      </div>
      {tab === "audit" ? <Audit /> : <Diagnostics />}
    </div>
  );
}

function verdictOf(data: Record<string, unknown>): string | undefined {
  const d = (data.decision ?? data) as Record<string, unknown>;
  return (d.verdict as string | undefined) ?? undefined;
}

function Audit() {
  const { client, toast } = useApp();
  const [q, setQ] = useState({ person: "", tool: "", verdict: "" });
  const [applied, setApplied] = useState(q);
  const data = useLoad(() => client.audit({ ...applied, limit: 500 }), [applied]);
  const [verify, setVerify] = useState<VerifyResult | null>(null);
  const [tamper, setTamper] = useState<VerifyResult | null>(null);
  const [row, setRow] = useState<Record<string, unknown> | null>(null);
  return (
    <>
      <Section
        title="무결성"
        right={
          <>
            <button className="btn btn-primary" onClick={async () => { try { setVerify(await client.verifyAudit()); } catch (e) { toast((e as Error).message, "error"); } }}>무결성 검증</button>
            <button className="btn" onClick={async () => { try { setTamper(await client.tamperDemo()); } catch (e) { toast((e as Error).message, "error"); } }}>변조 체험</button>
          </>
        }
      >
        <p className="text-sm text-sub">tool-logger는 줄마다 해시 체인과 HMAC 서명을 남깁니다. 한 글자만 바뀌어도 검증에서 잡힙니다. 변조 체험은 복사본을 고쳐서 검증하고, 원본은 건드리지 않습니다.</p>
        {verify && (
          <div className={`mt-3 rounded-md border p-3 text-sm ${verify.ok ? "border-green-200 bg-green-50" : "border-red-200 bg-red-50"}`}>
            {verify.ok ? `✔ ${verify.records.toLocaleString()}건 (${verify.files}개 파일), 변조 없음, 서명 확인됨 ${verify.signed ?? 0}건` : `✖ 문제 ${verify.problems.length}건`}
            {verify.problems.map((p) => <div key={p} className="code text-red-700">{p}</div>)}
          </div>
        )}
        {tamper && (
          <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm">
            {tamper.note ?? <>복사본 {tamper.source}의 {tamper.changed_line}번째 줄을 고친 뒤 검증 → {tamper.ok ? "통과(?)" : "✖ 잡힘"}</>}
            {tamper.problems?.map((p) => <div key={p} className="code text-red-700">{p}</div>)}
          </div>
        )}
      </Section>
      <Section
        title="감사 로그"
        right={<span className="code text-xs text-sub">{data.data?.folder}</span>}
      >
        <form className="mb-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); setApplied(q); }}>
          <input className="input" placeholder="사람 ID" value={q.person} onChange={(e) => setQ({ ...q, person: e.target.value })} />
          <input className="input" placeholder="툴" value={q.tool} onChange={(e) => setQ({ ...q, tool: e.target.value })} />
          <select className="input" value={q.verdict} onChange={(e) => setQ({ ...q, verdict: e.target.value })}>
            <option value="">모든 판정</option>
            {["allow", "deny", "ask", "modify"].map((v) => <option key={v} value={v}>{VERDICT[v].sym} {VERDICT[v].ko}</option>)}
          </select>
          <button className="btn">찾기</button>
          <span className="ml-auto self-center text-xs text-sub">파일 {data.data?.files.length ?? 0}개 · 최근 {data.data?.records.length ?? 0}건</span>
        </form>
        <ErrorLine error={data.error} />
        <div className="term max-h-[480px] overflow-auto rounded-md">
          <table className="w-full">
            <thead className="sticky top-0 bg-[#111827] text-left text-term-dim">
              <tr><th className="px-2 py-1">seq</th><th className="px-2">시각</th><th className="px-2">이벤트</th><th className="px-2">툴</th><th className="px-2">판정</th><th className="px-2">요약</th></tr>
            </thead>
            <tbody>
              {data.data?.records.map((r, i) => {
                const v = verdictOf(r.data);
                return (
                  <tr key={`${r.seq}-${i}`} className="cursor-pointer hover:bg-white/5" onClick={() => setRow(r as unknown as Record<string, unknown>)}>
                    <td className="px-2 text-term-dim">{r.seq}</td>
                    <td className="px-2 text-term-dim">{r.ts?.slice(11, 23)}</td>
                    <td className="px-2">{r.event}</td>
                    <td className="px-2">{r.tool}</td>
                    <td className="px-2" style={{ color: VERDICT[v ?? ""]?.color }}>{v ? `${VERDICT[v]?.sym ?? ""} ${v}` : ""}</td>
                    <td className="max-w-[420px] truncate px-2 text-term-dim">{JSON.stringify(r.data).slice(0, 160)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Section>
      {row && <Modal title="감사 기록" onClose={() => setRow(null)} wide><Json value={row} dark /></Modal>}
    </>
  );
}

function Diagnostics() {
  const { client } = useApp();
  const [level, setLevel] = useState("");
  const data = useLoad(() => client.diagnosticsLog(level || undefined), [level]);
  return (
    <Section title="진단 로그 (server.log)" right={
      <>
        <select className="input" value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="">전체</option><option value="WARNING">경고 이상</option><option value="ERROR">오류만</option>
        </select>
        <button className="btn" onClick={data.reload}>새로고침</button>
      </>
    }>
      <pre className="term max-h-[560px] overflow-auto rounded-md p-3">{data.data?.lines.join("\n") || "(비어 있음)"}</pre>
    </Section>
  );
}

function Bundle() {
  const { client, toast } = useApp();
  const [open, setOpen] = useState(false);
  const [audit, setAudit] = useState(false);
  const [path, setPath] = useState<string | null>(null);
  return (
    <>
      <button className="btn ml-auto" onClick={() => setOpen(true)}>문제 보고 묶음 만들기</button>
      {open && (
        <Modal title="문제 보고 묶음" onClose={() => { setOpen(false); setPath(null); }}>
          <p className="mb-3 text-sm">버전 정보, 정책 파일, 서버 로그, 최근 콘솔 이벤트 2,000건을 zip으로 묶습니다. 민감값은 가려지고 API 키는 들어가지 않습니다.</p>
          <label className="mb-3 flex items-center gap-2 text-sm"><input type="checkbox" checked={audit} onChange={(e) => setAudit(e.target.checked)} /> 감사 로그도 넣기 (기본: 안 넣음)</label>
          {path && <div className="code mb-3 break-all rounded-md bg-bg2 p-2 text-xs">{path}<div className="mt-1 font-sans text-sub">이 파일을 GitHub 이슈에 그대로 첨부해 주세요.</div></div>}
          <div className="flex justify-end">
            <button className="btn btn-primary" onClick={async () => { try { setPath((await client.diagnosticsBundle(audit)).path); } catch (e) { toast((e as Error).message, "error"); } }}>만들기</button>
          </div>
        </Modal>
      )}
    </>
  );
}
