import { useState } from "react";
import type { Person } from "../api/types";
import { Modal, Section, Verdict, fmtTime, useLoad } from "../components/ui";
import { useApp } from "../state/app";

const AVATARS = ["🐣", "🧑‍💻", "🧑‍💼", "🛡️", "👤", "🦊", "🐼", "🤖", "👩‍🔬", "🧙"];

export function PeoplePage() {
  const { people, setPersonId, setPage } = useApp();
  const [editing, setEditing] = useState<Person | "new" | null>(null);
  const [viewing, setViewing] = useState<string | null>(null);
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <Section title="사람" right={<button className="btn btn-primary" onClick={() => setEditing("new")}>+ 추가</button>}>
        <div className="grid grid-cols-3 gap-3">
          {people.map((p) => (
            <div key={p.id} className="card flex flex-col gap-1.5 p-3">
              <div className="flex items-center gap-2">
                <span className="text-3xl">{p.avatar}</span>
                <div>
                  <div className="font-semibold">{p.name}</div>
                  <div className="code text-xs text-sub">{p.id}</div>
                </div>
              </div>
              <div className="flex flex-wrap gap-1">{p.roles.length ? p.roles.map((r) => <span key={r} className="badge">{r}</span>) : <span className="badge">역할 없음</span>}</div>
              <div className="text-xs text-sub">{p.note}</div>
              <div className="mt-auto flex gap-1.5 pt-1">
                <button className="btn" onClick={() => setViewing(p.id)}>상세</button>
                <button className="btn" onClick={() => setEditing(p)}>편집</button>
                <button className="btn" onClick={() => { setPersonId(p.id); setPage("test"); }}>이 사람으로 테스트</button>
              </div>
            </div>
          ))}
        </div>
      </Section>
      {editing && <PersonEditor person={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {viewing && <PersonDetail id={viewing} onClose={() => setViewing(null)} />}
    </div>
  );
}

function PersonEditor({ person, onClose }: { person: Person | null; onClose: () => void }) {
  const { client, toast, reloadPeople } = useApp();
  const policy = useLoad(() => client.policy(), []);
  const [draft, setDraft] = useState<Person>(person ?? { id: "", name: "", roles: [], avatar: "🦊", note: "" });
  const roles = policy.data?.policy.roles ?? [];
  const save = async () => {
    try {
      if (person) await client.savePerson(draft);
      else await client.addPerson(draft);
      await reloadPeople();
      toast(`${draft.name} 저장`);
      onClose();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const remove = async () => {
    if (!person || !confirm(`${person.name}을(를) 삭제할까요?`)) return;
    try {
      await client.deletePerson(person.id);
      await reloadPeople();
      onClose();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  return (
    <Modal title={person ? `편집: ${person.name}` : "사람 추가"} onClose={onClose}>
      <div className="space-y-3 text-sm">
        <label className="block">ID <span className="text-xs text-sub">(영문 소문자로 시작, 바꿀 수 없음)</span>
          <input className="input code mt-1 w-full" value={draft.id} disabled={!!person} onChange={(e) => setDraft({ ...draft, id: e.target.value })} />
        </label>
        <label className="block">이름<input className="input mt-1 w-full" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></label>
        <div>아바타
          <div className="mt-1 flex flex-wrap gap-1">
            {AVATARS.map((a) => (
              <button key={a} className={`rounded-md border px-1.5 text-xl ${draft.avatar === a ? "border-brand bg-blue-50" : "border-line"}`} onClick={() => setDraft({ ...draft, avatar: a })}>{a}</button>
            ))}
          </div>
        </div>
        <div>역할
          <div className="mt-1 flex flex-wrap gap-3">
            {roles.map((r) => (
              <label key={r.name} className="flex items-center gap-1">
                <input type="checkbox" checked={draft.roles.includes(r.name)} onChange={(e) => setDraft({ ...draft, roles: e.target.checked ? [...draft.roles, r.name] : draft.roles.filter((x) => x !== r.name) })} />
                {r.label} <span className="code text-xs text-sub">{r.name}</span>
              </label>
            ))}
          </div>
        </div>
        <label className="block">메모<input className="input mt-1 w-full" value={draft.note} onChange={(e) => setDraft({ ...draft, note: e.target.value })} /></label>
        <div className="flex justify-end gap-2 pt-2">
          {person && <button className="btn mr-auto text-red-600" onClick={() => void remove()}>삭제</button>}
          <button className="btn" onClick={onClose}>취소</button>
          <button className="btn btn-primary" onClick={() => void save()}>저장</button>
        </div>
      </div>
    </Modal>
  );
}

function PersonDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const { client, toast } = useApp();
  const data = useLoad(() => client.overview(id), [id]);
  const o = data.data;
  return (
    <Modal title={o ? `${o.person.avatar} ${o.person.name}` : "…"} onClose={onClose} wide>
      {o && (
        <div className="space-y-4 text-sm">
          <div className="flex items-center gap-3">
            <span className="text-sub">세션</span><span className="code">{o.session}</span>
            <button className="btn" onClick={async () => { await client.resetSession(id); toast("세션을 초기화했습니다 (예산 사용량이 새로 시작)"); data.reload(); }}>세션 초기화</button>
          </div>
          <div>
            <div className="mb-1 text-sub">예산 사용량 (이 세션)</div>
            <div className="flex items-center gap-3">
              <div className="h-2 w-64 overflow-hidden rounded bg-bg2">
                <div className="h-full bg-brand" style={{ width: `${Math.min(100, ((o.budget.calls ?? 0) / o.budget_limit) * 100)}%` }} />
              </div>
              <span className="code">{o.budget.calls ?? 0} / {o.budget_limit}회 · 비용 {o.budget.cost ?? 0}</span>
            </div>
          </div>
          <div>
            <div className="mb-1 text-sub">볼 수 있는 툴 ({o.visible_tools.length}) — jigi.filter() 결과, 모델에 이것만 보입니다</div>
            <div className="flex flex-wrap gap-1">{o.visible_tools.map((t) => <span key={t} className="badge code">{t}</span>)}</div>
          </div>
          <div>
            <div className="mb-1 text-sub">최근 판정</div>
            {o.recent.length === 0 && <div className="text-sub">아직 없음</div>}
            <table className="tbl">
              <tbody>
                {o.recent.map((r, i) => (
                  <tr key={i}>
                    <td className="code w-28 text-sub">{fmtTime(r.at)}</td>
                    <td className="w-8"><Verdict v={r.verdict} light /></td>
                    <td className="code">{r.tool}</td>
                    <td className="text-sub">{r.gate}: {r.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Modal>
  );
}
