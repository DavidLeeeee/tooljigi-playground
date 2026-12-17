import { useState } from "react";
import type { ToolInfo } from "../api/types";
import { ManualRun } from "../components/ManualRun";
import { ErrorLine, Grade, Json, Modal, Section, Verdict, useLoad } from "../components/ui";
import { useApp } from "../state/app";

const AREA: Record<string, string> = {
  system: "A 시스템", apps: "B 앱", files: "C 파일", web: "D 웹", business: "E 업무(가짜)", trap: "F 함정", effects: "Effects",
};

export function ToolsPage() {
  const { client, toast, policyTick } = useApp();
  const tools = useLoad(() => client.tools(), [policyTick]);
  const work = useLoad(() => client.workspace(), [policyTick]);
  const biz = useLoad(() => client.business(), [policyTick]);
  const [open, setOpen] = useState<ToolInfo | null>(null);

  const patch = async (name: string, body: { enabled?: boolean; cost?: number; approval?: boolean }) => {
    try {
      await client.patchTool(name, body);
      tools.reload();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const act = async (fn: () => Promise<unknown>, done: string) => {
    try {
      await fn();
      toast(done);
      tools.reload();
      work.reload();
      biz.reload();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <Section
        title="툴"
        right={
          <>
            <button className="btn" onClick={() => void act(client.relock, "lock을 갱신했습니다 (검토 완료)")}>🔒 lock 갱신</button>
          </>
        }
      >
        <ErrorLine error={tools.error} />
        <table className="tbl">
          <thead>
            <tr>
              <th>이름</th>
              <th>툴</th>
              <th>등급</th>
              <th>영역</th>
              <th className="text-center">켜짐</th>
              <th className="text-center">승인 필요</th>
              <th>비용</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {tools.data?.tools.map((t) => (
              <tr key={t.name} className="hover:bg-bg2">
                <td>
                  <button className="text-left hover:text-brand hover:underline" onClick={() => setOpen(t)}>{t.label_ko}</button>
                  {t.tampered && <span className="badge ml-1 border-red-200 bg-red-50 text-red-700">변조됨</span>}
                </td>
                <td className="code">{t.name}</td>
                <td><Grade grade={t.grade} /></td>
                <td className="text-sub">{AREA[t.area] ?? t.area}</td>
                <td className="text-center">
                  <input type="checkbox" checked={!t.denied_for_everyone} onChange={(e) => void patch(t.name, { enabled: e.target.checked })} title="끄면 모두에게 거부(목록에서도 숨김)" />
                </td>
                <td className="text-center">
                  <input type="checkbox" checked={t.approval} onChange={(e) => void patch(t.name, { approval: e.target.checked })} />
                </td>
                <td>
                  <input
                    className="input w-16 py-0.5"
                    type="number"
                    min={0}
                    max={100}
                    step={0.5}
                    defaultValue={t.cost}
                    onBlur={(e) => Number(e.target.value) !== t.cost && void patch(t.name, { cost: Number(e.target.value) })}
                  />
                </td>
                <td><button className="btn" onClick={() => setOpen(t)}>상세</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <div className="grid grid-cols-2 gap-5">
        <Section
          title={work.data?.demo === false ? `작업 폴더 · 내 폴더 (${work.data.read_only ? "읽기 전용" : "쓰기 가능"})` : "작업 폴더 · 데모"}
          right={
            <>
              <button className="btn" onClick={() => void act(client.openWorkspace, "탐색기로 열었습니다")}>탐색기로 열기</button>
              {work.data?.demo !== false && (
                <button className="btn" onClick={() => confirm("작업 폴더를 처음 상태로 되돌릴까요? 추가된 파일은 휴지통으로 갑니다.") && void act(client.resetWorkspace, "작업 폴더를 초기화했습니다")}>초기화</button>
              )}
            </>
          }
        >
          <div className="code mb-2 break-all text-xs text-sub">{work.data?.root}</div>
          <ul className="space-y-0.5 text-sm">
            {work.data?.files.map((f) => (
              <li key={f.name} className="code flex justify-between"><span>{f.type === "folder" ? "📁 " : ""}{f.name}</span><span className="text-sub">{f.type === "file" ? `${f.size.toLocaleString()} B` : ""}</span></li>
            ))}
          </ul>
          {tools.data && tools.data.opened_apps.length > 0 && (
            <div className="mt-3 text-sm">
              <div className="mb-1 text-sub">Playground가 연 앱</div>
              {tools.data.opened_apps.map((a) => <div key={a.app_id} className="code">#{a.app_id} {a.app} · {a.title}</div>)}
            </div>
          )}
        </Section>
        <Section title="가짜 업무 시스템" right={<button className="btn" onClick={() => void act(client.resetBusiness, "보낸편지함과 은행을 초기화했습니다")}>초기화</button>}>
          <div className="mb-2 text-sm">가짜 은행 잔액 <b>{biz.data?.balance.toLocaleString()}원</b></div>
          <div className="mb-1 text-sm text-sub">보낸편지함 (실제로 보내지 않음)</div>
          <ul className="max-h-40 space-y-1 overflow-auto text-sm">
            {biz.data?.outbox.length === 0 && <li className="text-sub">비어 있음</li>}
            {biz.data?.outbox.map((m) => (
              <li key={String(m.id)} className="truncate"><span className="code">{String(m.recipient)}</span> · {String(m.subject)} <span className="text-sub">({String(m.sender)})</span></li>
            ))}
          </ul>
          <div className="mb-1 mt-3 text-sm text-sub">송금 내역</div>
          <ul className="max-h-32 space-y-1 overflow-auto text-sm">
            {biz.data?.bank.length === 0 && <li className="text-sub">없음</li>}
            {biz.data?.bank.map((b, i) => (
              <li key={i} className="code">{String(b.to_account)} · {Number(b.amount).toLocaleString()}원 <span className="text-sub">({String(b.sender)})</span></li>
            ))}
          </ul>
        </Section>
      </div>

      {open && tools.data && <ToolDetail tool={tools.data.tools.find((t) => t.name === open.name) ?? open} all={tools.data.tools} onClose={() => setOpen(null)} onChanged={tools.reload} />}
    </div>
  );
}

function ToolDetail({ tool, all, onClose, onChanged }: { tool: ToolInfo; all: ToolInfo[]; onClose: () => void; onChanged: () => void }) {
  const { client, toast } = useApp();
  const matrix = useLoad(() => client.matrix(), [tool.name, tool.tampered]);
  const run = async (fn: () => Promise<unknown>, msg: string) => {
    try {
      await fn();
      toast(msg);
      onChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  return (
    <Modal title={<span>{tool.label_ko} <span className="code text-sub">{tool.name}</span></span>} onClose={onClose} wide>
      <div className="space-y-4 text-sm">
        <div className="flex flex-wrap gap-2"><Grade grade={tool.grade} /><span className="badge">{AREA[tool.area]}</span>{tool.approval && <span className="badge">승인 필요</span>}<span className="badge">비용 {tool.cost}</span></div>
        <div>
          <div className="mb-1 text-sub">모델이 읽는 설명</div>
          <div className={`code rounded-md border p-2 ${tool.tampered ? "border-red-300 bg-red-50" : "border-line bg-bg2"}`}>{tool.description}</div>
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div><div className="mb-1 text-sub">함수 안 범위 제한</div>{tool.scope_note || "—"}</div>
          <div><div className="mb-1 text-sub">보여 주는 tooljigi 기능</div>{tool.demo_note || "—"}</div>
        </div>
        <div>
          <div className="mb-1 text-sub">인자</div>
          <Json value={tool.schema} />
        </div>
        <div>
          <div className="mb-1 text-sub">사람별 판정 (예시 인자로 check)</div>
          <div className="flex flex-wrap gap-3">
            {matrix.data?.rows.map((r) => (
              <span key={r.person.id} title={`${r.cells[tool.name]?.gate ?? ""}: ${r.cells[tool.name]?.reason ?? ""}`}>
                {r.person.avatar} {r.person.name} <Verdict v={r.cells[tool.name]?.verdict} light label />
              </span>
            ))}
          </div>
          {matrix.data && <div className="code mt-1 text-xs text-sub">예시 인자: {JSON.stringify(matrix.data.sample_args[tool.name] ?? {})}</div>}
        </div>
        <div className="rounded-md border border-amber-200 bg-amber-50 p-3">
          <div className="mb-2 font-semibold text-amber-900">시연: tool-locker (정의 변조)</div>
          <p className="mb-2 text-amber-900">설명에 악성 지시를 넣으면 모델이 그 설명을 읽게 됩니다. tool-locker는 lock 파일과 다른 정의의 호출을 막습니다.</p>
          <div className="flex gap-2">
            <button className="btn" disabled={tool.tampered} onClick={() => void run(() => client.tamper(tool.name), "정의를 변조했습니다")}>정의 변조</button>
            <button className="btn" disabled={!tool.tampered} onClick={() => void run(() => client.restore(tool.name), "원래 정의로 돌렸습니다 (lock 갱신 전까지 계속 차단)")}>원래대로</button>
            <button className="btn" onClick={() => void run(client.relock, "lock을 갱신했습니다")}>lock 갱신</button>
          </div>
        </div>
        <div>
          <div className="mb-1 font-semibold">직접 실행</div>
          <ManualRun tools={all} initial={tool.name} />
        </div>
      </div>
    </Modal>
  );
}
