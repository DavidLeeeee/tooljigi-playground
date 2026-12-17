import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import type { Approval } from "../api/types";
import { KILL_SHORTCUT, forceStop } from "../platform";
import type { Page } from "../state/app";
import { useApp, usePerson } from "../state/app";
import { Console } from "./console/Console";
import { Modal, short } from "./ui";

const NAV: { id: Page; label: string; icon: string }[] = [
  { id: "test", label: "테스트", icon: "▣" },
  { id: "tools", label: "툴관리", icon: "⚒" },
  { id: "policy", label: "권한관리", icon: "⚿" },
  { id: "people", label: "사람관리", icon: "☺" },
  { id: "logs", label: "로그", icon: "≣" },
  { id: "settings", label: "설정", icon: "⚙" },
];

export function Shell({ children }: { children: ReactNode }) {
  const { page, setPage, connected } = useApp();
  return (
    <div className="flex h-full">
      <nav className="flex w-44 shrink-0 flex-col border-r border-line bg-bg2">
        <div className="px-4 py-4">
          <div className="text-[15px] font-bold text-brand">tooljigi</div>
          <div className="text-xs text-sub">playground</div>
        </div>
        {NAV.map((n) => (
          <button
            key={n.id}
            onClick={() => setPage(n.id)}
            className={`mx-2 mb-0.5 flex items-center gap-2 rounded-md px-3 py-2 text-left ${page === n.id ? "bg-brand text-white" : "text-ink hover:bg-white"}`}
          >
            <span className="w-4 text-center">{n.icon}</span>
            {n.label}
          </button>
        ))}
        <div className="mt-auto px-4 py-3 text-xs text-sub">
          <span style={{ color: connected ? "#16a34a" : "#dc2626" }}>●</span> {connected ? "서버 연결됨" : "서버 연결 끊김"}
        </div>
      </nav>
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <div className="flex min-h-0 flex-1">
          <main className="min-w-0 flex-1 overflow-auto p-5">{children}</main>
          <Console />
        </div>
      </div>
      <Approvals />
      <Toasts />
    </div>
  );
}

function TopBar() {
  const { people, personId, setPersonId, server, setKill, noCaller } = useApp();
  const person = usePerson();
  const kill = server.kill_switch;
  return (
    <header className={`flex items-center gap-3 border-b px-4 py-2 ${kill ? "border-red-700 bg-danger text-white" : "border-line bg-white"}`}>
      <label className="flex items-center gap-2 text-sm">
        <span className={kill ? "" : "text-sub"}>현재 사람</span>
        <select className="input text-ink" value={personId} onChange={(e) => setPersonId(e.target.value)} disabled={noCaller}>
          {people.map((p) => (
            <option key={p.id} value={p.id}>
              {p.avatar} {p.name} ({p.roles.join(", ") || "역할 없음"})
            </option>
          ))}
        </select>
      </label>
      {noCaller && <span className="badge">호출자 없음 모드</span>}
      {person && !noCaller && <span className={`text-xs ${kill ? "" : "text-sub"}`}>{person.note}</span>}
      <span className={`ml-auto text-xs ${kill ? "" : "text-sub"}`}>정책 v{server.policy_version}</span>
      {kill && <span className="font-semibold">■ 모든 툴 정지됨</span>}
      <button
        className={kill ? "btn bg-white text-danger" : "btn btn-danger"}
        title={`비상정지 (${KILL_SHORTCUT})`}
        onClick={async () => {
          if (!kill) await forceStop().catch(() => undefined);
          await setKill(!kill);
        }}
      >
        {kill ? "▶ 비상정지 해제" : "■ 비상정지"}
      </button>
    </header>
  );
}

function Approvals() {
  const { approvals } = useApp();
  const first = approvals[0];
  if (!first) return null;
  return <ApprovalWindow key={first.id} item={first} more={approvals.length - 1} />;
}

function ApprovalWindow({ item, more }: { item: Approval; more: number }) {
  const { client, dropApproval, toast } = useApp();
  const firstEligible = item.eligible_approvers.find((a) => a.eligible)?.id ?? "";
  const [approver, setApprover] = useState(firstEligible);
  const [left, setLeft] = useState(Math.max(0, Math.round(item.expires - Date.now() / 1000)));
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const t = setInterval(() => setLeft(Math.max(0, Math.round(item.expires - Date.now() / 1000))), 500);
    return () => clearInterval(t);
  }, [item.expires]);

  const answer = async (approved: boolean) => {
    setBusy(true);
    try {
      await client.answerApproval(item.id, approved, approver || item.eligible_approvers[0]?.id || "");
      dropApproval(item.id);
      toast(approved ? `승인: ${item.tool}` : `거절: ${item.tool}`);
    } catch (e) {
      toast(`승인 처리 실패: ${(e as Error).message}`, "error");
      dropApproval(item.id);
    } finally {
      setBusy(false);
    }
  };
  const who = item.requester.name ?? item.requester.id ?? "(호출자 없음)";
  return (
    <Modal title={<span>승인 요청 <span className="ml-2 font-mono text-sm text-amber-700">{Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</span></span>} onClose={() => undefined}>
      <p className="mb-3">
        <b>{who}</b>({item.requester.roles.join(", ") || "역할 없음"})이 <code className="code rounded bg-bg2 px-1">{item.tool}</code> 실행을 요청했습니다
        {item.request_id && <span className="ml-1 text-xs text-sub">· {item.call_id ?? item.request_id}</span>}
      </p>
      <table className="mb-3 w-full text-sm">
        <tbody>
          <tr>
            <td className="w-28 py-1 align-top text-sub">인자 (최종)</td>
            <td className="code">{Object.entries(item.args).map(([k, v]) => <div key={k}>{k} = {short(v, 200)}</div>)}</td>
          </tr>
          <tr>
            <td className="py-1 text-sub">요청한 게이트</td>
            <td>approve · {item.reason}</td>
          </tr>
        </tbody>
      </table>
      <div className="mb-4">
        <div className="mb-1 text-sm text-sub">승인자</div>
        {item.eligible_approvers.map((a) => (
          <label key={a.id} className={`flex items-center gap-2 py-0.5 text-sm ${a.eligible ? "" : "text-sub"}`}>
            <input type="radio" name="approver" disabled={!a.eligible} checked={approver === a.id} onChange={() => setApprover(a.id)} />
            {a.name} ({a.roles.join(", ") || "역할 없음"})
            {a.self && <span className="text-xs text-red-600">← 본인 요청은 승인 불가</span>}
            {!a.self && !a.eligible && <span className="text-xs">← 승인 역할 아님</span>}
          </label>
        ))}
      </div>
      <div className="flex justify-end gap-2">
        {more > 0 && <span className="mr-auto self-center text-xs text-sub">대기 중 {more}건 더</span>}
        <button className="btn" disabled={busy} onClick={() => void answer(false)}>거절</button>
        <button className="btn btn-primary" disabled={busy || !approver} onClick={() => void answer(true)}>승인</button>
      </div>
    </Modal>
  );
}

function Toasts() {
  const { toasts } = useApp();
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-96 flex-col gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`pointer-events-auto rounded-md border px-3 py-2 text-sm shadow-md ${t.kind === "error" ? "border-red-200 bg-red-50 text-red-800" : t.kind === "warn" ? "border-amber-200 bg-amber-50 text-amber-900" : "border-line bg-white"}`}
        >
          {t.text}
        </div>
      ))}
    </div>
  );
}
