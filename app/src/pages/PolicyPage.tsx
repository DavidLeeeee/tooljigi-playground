import { useEffect, useMemo, useState } from "react";
import type { Policy, Role } from "../api/types";
import { Copy, ErrorLine, Modal, Section, Verdict, useLoad } from "../components/ui";
import { useApp } from "../state/app";

type Cell = "allow" | "deny" | "inherit" | "none";

function effective(roles: Role[], name: string, tool: string, seen = new Set<string>()): boolean {
  const role = roles.find((r) => r.name === name);
  if (!role || seen.has(name)) return false;
  seen.add(name);
  if (role.deny.includes(tool)) return false;
  if (role.allow.includes(tool)) return true;
  return role.inherits.some((p) => effective(roles, p, tool, seen));
}

function cellOf(roles: Role[], role: Role, tool: string): Cell {
  if (role.deny.includes(tool)) return "deny";
  if (role.allow.includes(tool)) return "allow";
  return role.inherits.some((p) => effective(roles, p, tool)) ? "inherit" : "none";
}

const list = (s: string) => s.split(/[,\n]/).map((x) => x.trim()).filter(Boolean);

export function PolicyPage() {
  const { client, toast, policyTick } = useApp();
  const loaded = useLoad(() => client.policy(), [policyTick]);
  const tools = useLoad(() => client.tools(), []);
  const matrix = useLoad(() => client.matrix(), [policyTick]);
  const versions = useLoad(() => client.policyVersions(), [policyTick]);
  const [draft, setDraft] = useState<Policy | null>(null);
  const [note, setNote] = useState("");
  const [showToml, setShowToml] = useState<"app" | "portable" | null>(null);
  const [showGates, setShowGates] = useState(false);
  const [viewVersion, setViewVersion] = useState<number | null>(null);

  useEffect(() => {
    if (loaded.data) setDraft(structuredClone(loaded.data.policy));
  }, [loaded.data]);

  const dirty = useMemo(() => draft && loaded.data && JSON.stringify(draft) !== JSON.stringify(loaded.data.policy), [draft, loaded.data]);
  if (!draft || !loaded.data) return <ErrorLine error={loaded.error} />;
  const toolNames = tools.data?.tools.map((t) => t.name) ?? [];
  const label = (n: string) => tools.data?.tools.find((t) => t.name === n)?.label_ko ?? n;

  const update = (fn: (p: Policy) => void) => {
    const next = structuredClone(draft);
    fn(next);
    setDraft(next);
  };
  const cycle = (roleName: string, tool: string) =>
    update((p) => {
      const role = p.roles.find((r) => r.name === roleName)!;
      const now = role.allow.includes(tool) ? "allow" : role.deny.includes(tool) ? "deny" : "none";
      role.allow = role.allow.filter((t) => t !== tool);
      role.deny = role.deny.filter((t) => t !== tool);
      if (now === "none") role.allow.push(tool);
      else if (now === "allow") role.deny.push(tool);
    });

  const save = async () => {
    try {
      const { version } = await client.savePolicy(draft, note || "권한관리에서 저장");
      toast(`정책 v${version} 적용`);
      setNote("");
      loaded.reload();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="sticky top-0 z-10 -mx-5 -mt-5 flex flex-wrap items-center gap-2 border-b border-line bg-white/95 px-5 py-2 backdrop-blur">
        <span className="whitespace-nowrap font-semibold">정책 v{loaded.data.version}</span>
        {dirty ? <span className="badge border-amber-300 bg-amber-50 text-amber-800">저장 안 한 변경</span> : <span className="text-xs text-sub">저장됨</span>}
        <input className="input ml-auto w-56 min-w-0" placeholder="변경 메모 (버전 기록에 남음)" value={note} onChange={(e) => setNote(e.target.value)} />
        <button className="btn" disabled={!dirty} onClick={() => setDraft(structuredClone(loaded.data!.policy))}>되돌리기</button>
        <button className="btn btn-primary" disabled={!dirty} onClick={() => void save()}>저장 → 적용</button>
        <button className="btn" onClick={() => setShowToml("app")}>tooljigi.toml 보기</button>
        <button className="btn" onClick={() => setShowGates(true)}>사용자 정의 게이트</button>
      </div>

      <Section title="역할 × 툴" right={<span className="text-xs text-sub">칸 클릭: 없음 → ✔ 허용 → ✖ 거부 · 흐린 ✔는 상속</span>}>
        <div className="max-h-[520px] overflow-auto">
          <table className="tbl">
            <thead>
              <tr>
                <th>툴</th>
                {draft.roles.map((r) => <th key={r.name} className="text-center">{r.label}<div className="code text-[11px]">{r.name}</div></th>)}
                <th className="text-center">승인 필요</th>
                <th className="text-center">모두 거부</th>
              </tr>
            </thead>
            <tbody>
              {toolNames.map((t) => (
                <tr key={t}>
                  <td><span>{label(t)}</span> <span className="code text-xs text-sub">{t}</span></td>
                  {draft.roles.map((r) => {
                    const c = cellOf(draft.roles, r, t);
                    return (
                      <td key={r.name} className="cursor-pointer text-center hover:bg-bg2" onClick={() => cycle(r.name, t)}>
                        {c === "allow" ? <Verdict v="allow" light /> : c === "deny" ? <Verdict v="deny" light /> : c === "inherit" ? <span className="text-green-700/40" title={`상속: ${r.inherits.join(", ")}`}>✔</span> : <span className="text-gray-300">·</span>}
                      </td>
                    );
                  })}
                  <td className="text-center">
                    <input type="checkbox" checked={draft.approval.tools.includes(t)} onChange={(e) => update((p) => { p.approval.tools = e.target.checked ? [...p.approval.tools, t] : p.approval.tools.filter((x) => x !== t); })} />
                  </td>
                  <td className="text-center">
                    <input type="checkbox" checked={draft.deny_all.includes(t)} onChange={(e) => update((p) => { p.deny_all = e.target.checked ? [...p.deny_all, t] : p.deny_all.filter((x) => x !== t); })} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 flex flex-wrap gap-4 text-sm">
          {draft.roles.map((r, i) => (
            <label key={r.name} className="flex items-center gap-1">
              <span className="code">{r.name}</span> 상속
              <input className="input w-36 py-0.5" value={r.inherits.join(", ")} onChange={(e) => update((p) => { p.roles[i].inherits = list(e.target.value); })} />
            </label>
          ))}
          <button
            className="btn"
            onClick={() => {
              const name = prompt("새 역할 이름 (영문 소문자, 숫자, -, _)")?.trim();
              if (name) update((p) => { p.roles.push({ name, label: name, description: "", inherits: [], allow: [], deny: [] }); });
            }}
          >
            + 역할 추가
          </button>
        </div>
      </Section>

      <div className="grid grid-cols-2 gap-5">
        <Section title="인자 규칙 (tool-args)">
          <Field label="웹 허용 도메인"><input className="input w-full code" value={draft.args.fetch_domains.join(", ")} onChange={(e) => update((p) => { p.args.fetch_domains = list(e.target.value); })} /></Field>
          <Field label="메일 허용 도메인"><input className="input w-full code" value={draft.args.email_domain} onChange={(e) => update((p) => { p.args.email_domain = e.target.value.trim(); })} /></Field>
          <Field label="파일 거부 패턴"><input className="input w-full code" value={draft.args.deny_globs.join(", ")} onChange={(e) => update((p) => { p.args.deny_globs = list(e.target.value); })} /></Field>
          <Field label="열 수 있는 앱"><input className="input w-full code" value={draft.args.apps.join(", ")} onChange={(e) => update((p) => { p.args.apps = list(e.target.value); })} /></Field>
          <p className="text-xs text-sub">작업 폴더 경로는 항상 상대 경로만 허용(절대 경로·드라이브·UNC·..은 거부)됩니다.</p>
        </Section>
        <Section title="예산·승인·송금">
          <Field label="세션당 최대 호출"><Num value={draft.budget.session_max_calls} onChange={(v) => update((p) => { p.budget.session_max_calls = v; })} /></Field>
          <Field label="같은 호출 반복 제한"><Num value={draft.budget.repeat_limit} onChange={(v) => update((p) => { p.budget.repeat_limit = v; })} /></Field>
          <Field label="경고 / 승인 비율"><Num value={draft.budget.warn_at} step={0.05} onChange={(v) => update((p) => { p.budget.warn_at = v; })} /> <Num value={draft.budget.ask_at} step={0.05} onChange={(v) => update((p) => { p.budget.ask_at = v; })} /></Field>
          <Field label="승인 가능 역할"><input className="input w-full code" value={draft.approval.approver_roles.join(", ")} onChange={(e) => update((p) => { p.approval.approver_roles = list(e.target.value); })} /></Field>
          <Field label="승인 대기(초)"><Num value={draft.approval.timeout} onChange={(v) => update((p) => { p.approval.timeout = v; })} /></Field>
          <Field label="송금 자동 / 승인 한도(원)"><Num value={draft.money.auto_limit} step={10000} onChange={(v) => update((p) => { p.money.auto_limit = v; })} /> <Num value={draft.money.approval_limit} step={100000} onChange={(v) => update((p) => { p.money.approval_limit = v; })} /></Field>
          <Field label="AI 작성 표시"><input type="checkbox" checked={draft.ai_mark} onChange={(e) => update((p) => { p.ai_mark = e.target.checked; })} /> <span className="text-xs text-sub">메일 제목 [AI], 파일 끝 서명 (modify)</span></Field>
        </Section>
      </div>

      <Section title="사람 × 툴 실제 판정" right={<span className="text-xs text-sub">저장된 정책으로 tooljigi check() 결과 · 예시 인자 사용</span>}>
        <ErrorLine error={matrix.error} />
        <div className="max-h-[480px] overflow-auto">
          <table className="tbl">
            <thead>
              <tr>
                <th>툴</th>
                {matrix.data?.rows.map((r) => <th key={r.person.id} className="text-center">{r.person.avatar} {r.person.name}</th>)}
              </tr>
            </thead>
            <tbody>
              {matrix.data?.tools.map((t) => (
                <tr key={t}>
                  <td className="code">{t}</td>
                  {matrix.data!.rows.map((r) => (
                    <td key={r.person.id} className="text-center" title={`${r.cells[t].gate ?? ""}: ${r.cells[t].reason}`}>
                      <Verdict v={r.cells[t].verdict} light />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-2 text-xs text-sub">✔ 허용 · ✖ 거부 · ? 승인 필요 · ✎ 인자 변경 · ⊘ 목록에서 숨김(모델이 툴 존재를 모름)</div>
      </Section>

      <Section title="버전 기록">
        <ul className="divide-y divide-line text-sm">
          {versions.data?.versions.map((v) => (
            <li key={v.version} className="flex items-center gap-3 py-1.5">
              <span className="code w-10">v{v.version}</span>
              <span className="text-sub">{new Date(v.created_at * 1000).toLocaleString()}</span>
              <span className="truncate">{v.note}</span>
              <span className="ml-auto flex gap-2">
                <button className="btn" onClick={() => setViewVersion(v.version)}>보기</button>
                {v.version !== loaded.data!.version && (
                  <button className="btn" onClick={async () => {
                    try { await client.restorePolicy(v.version); toast(`v${v.version}로 되돌렸습니다`); } catch (e) { toast((e as Error).message, "error"); }
                  }}>되돌리기</button>
                )}
              </span>
            </li>
          ))}
        </ul>
      </Section>

      {showToml && (
        <Modal title="tooljigi.toml" onClose={() => setShowToml(null)} wide>
          <div className="mb-2 flex items-center gap-2">
            <button className={`btn ${showToml === "app" ? "btn-primary" : ""}`} onClick={() => setShowToml("app")}>지금 쓰는 파일</button>
            <button className={`btn ${showToml === "portable" ? "btn-primary" : ""}`} onClick={() => setShowToml("portable")}>내 프로젝트용 (상대 경로)</button>
            <span className="ml-auto"><Copy text={showToml === "app" ? loaded.data.toml : loaded.data.portable_toml} /></span>
          </div>
          <p className="mb-2 text-xs text-sub">이 파일 하나와 jigi_setup.py 하나면 내 프로젝트에도 같은 정책을 걸 수 있습니다 (AI-Docs/10).</p>
          <pre className="term max-h-[60vh] overflow-auto rounded-md p-3">{showToml === "app" ? loaded.data.toml : loaded.data.portable_toml}</pre>
        </Modal>
      )}
      {showGates && (
        <Modal title="사용자 정의 게이트 (FunctionGate)" onClose={() => setShowGates(false)} wide>
          {Object.entries(loaded.data.custom_gates).map(([name, src]) => (
            <div key={name} className="mb-4">
              <div className="mb-1 flex items-center"><b className="code">{name}</b><span className="ml-auto"><Copy text={src} /></span></div>
              <pre className="term overflow-auto rounded-md p-3">{src}</pre>
            </div>
          ))}
        </Modal>
      )}
      {viewVersion !== null && <VersionView version={viewVersion} onClose={() => setViewVersion(null)} />}
    </div>
  );
}

function VersionView({ version, onClose }: { version: number; onClose: () => void }) {
  const { client } = useApp();
  const data = useLoad(() => client.policyVersion(version), [version]);
  return (
    <Modal title={`정책 v${version}`} onClose={onClose} wide>
      <div className="mb-2 text-sm text-sub">{data.data?.note}</div>
      <pre className="term max-h-[60vh] overflow-auto rounded-md p-3">{data.data?.toml}</pre>
    </Modal>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="mb-2 grid grid-cols-[150px_1fr] items-center gap-2 text-sm">
      <span className="text-sub">{label}</span>
      <div className="flex items-center gap-2">{children}</div>
    </div>
  );
}

function Num({ value, onChange, step = 1 }: { value: number; onChange: (v: number) => void; step?: number }) {
  return <input className="input w-28 py-0.5" type="number" step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />;
}
