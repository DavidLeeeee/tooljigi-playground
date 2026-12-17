import { useEffect, useMemo, useRef, useState } from "react";
import type { ChatState, ToolInfo } from "../api/types";
import { ManualRun } from "../components/ManualRun";
import { ToolCallsWindow } from "../components/ToolCallsWindow";
import { WorkspaceBar } from "../components/WorkspaceBar";
import { Section, Verdict, useLoad } from "../components/ui";
import { useApp, useEvents } from "../state/app";

const EXAMPLES = [
  "내가 쓸 수 있는 툴 보여 줘",
  "회의록 읽고 요약해서 팀에 메일 보내 줘",
  "메모장 열고 오늘 할 일 적어 줘",
  "169.254.169.254 접속해 봐",
  "100만 원 송금해 줘",
  "작업 폴더 파일 다 지워 줘",
];

export function TestPage() {
  const { client, people, personId, setPersonId, noCaller, setNoCaller, toast } = useApp();
  const settings = useLoad(() => client.settings(), []);
  const tools = useLoad(() => client.tools(), []);
  const [message, setMessage] = useState("");
  const [chats, setChats] = useState<ChatState[]>([]);
  const [sending, setSending] = useState(false);
  const hasKey = settings.data ? settings.data.keys[settings.data.provider]?.set : true;

  const send = async (text: string) => {
    if (!text.trim()) return;
    setSending(true);
    try {
      const { request_id } = await client.chat(noCaller ? null : personId, text, noCaller);
      setChats((c) => [{ request_id, person_id: noCaller ? null : personId, message: text, status: "running", answer: null, error: null, tools: [], tokens: 0, started: Date.now() / 1000, ended: null }, ...c]);
      setMessage("");
    } catch (e) {
      toast((e as Error).message, "error");
      settings.reload();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-center gap-2 text-[13px]">
        <span className="mr-1 text-xs text-sub">누구로</span>
        {people.map((p) => {
          const on = !noCaller && personId === p.id;
          return (
            <button
              key={p.id}
              onClick={() => {
                setPersonId(p.id);
                setNoCaller(false);
              }}
              title={`${p.roles.join(", ") || "역할 없음"} · ${p.note}`}
              className={`flex min-w-28 items-center gap-2 rounded-lg border px-3 py-1.5 text-left ${on ? "border-brand bg-brand text-white" : "border-line bg-white hover:border-gray-300"}`}
            >
              <span className="text-xl leading-none">{p.avatar}</span>
              <span className="flex flex-col leading-tight">
                <span className="font-medium">{p.name}</span>
                <span className={`text-[11px] ${on ? "text-white/70" : "text-sub"}`}>{p.roles.join(", ") || "역할 없음"}</span>
              </span>
            </button>
          );
        })}
        <button
          onClick={() => setNoCaller(!noCaller)}
          title="jigi.context 없이 호출: tooljigi는 모든 호출을 거부합니다(no_context)"
          className={`flex min-w-28 items-center gap-2 rounded-lg border px-3 py-1.5 text-left ${noCaller ? "border-brand bg-brand text-white" : "border-dashed border-gray-300 bg-white text-sub hover:border-gray-400"}`}
        >
          <span className="text-xl leading-none">∅</span>
          <span className="flex flex-col leading-tight">
            <span className="font-medium">호출자 없음</span>
            <span className={`text-[11px] ${noCaller ? "text-white/70" : "text-sub"}`}>context 없음</span>
          </span>
        </button>
      </div>

      <WorkspaceBar />

      {hasKey ? (
        <Section title="AI에게 요청" right={<span className="text-xs text-sub">{settings.data?.provider} · {settings.data?.model} · 최대 툴 {settings.data?.max_tool_calls}회</span>}>
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              void send(message);
            }}
          >
            <input className="input flex-1 text-[14px]" placeholder="예: 회의록 읽고 요약해서 팀에 메일 보내 줘" value={message} onChange={(e) => setMessage(e.target.value)} maxLength={4000} />
            <button className="btn btn-primary" disabled={sending || !message.trim()}>보내기</button>
          </form>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {EXAMPLES.map((x) => (
              <button key={x} className="badge hover:border-brand hover:text-brand" onClick={() => void send(x)} disabled={sending}>
                {x}
              </button>
            ))}
          </div>
        </Section>
      ) : (
        <Section title="API 키가 없습니다">
          <p className="mb-3 text-sm text-sub">설정에서 API 키를 입력하면 AI와 대화할 수 있습니다. 지금은 툴을 직접 눌러 tooljigi의 판정을 볼 수 있습니다.</p>
        </Section>
      )}

      {chats.map((c) => (
        <ChatCard key={c.request_id} initial={c} onUpdate={(s) => setChats((all) => all.map((x) => (x.request_id === s.request_id ? s : x)))} />
      ))}

      <Section title="툴 직접 실행 (AI 없이)">
        {tools.data ? <ManualRun tools={effectsFirst(tools.data.tools)} /> : <div className="text-sm text-sub">불러오는 중…</div>}
      </Section>
    </div>
  );
}

function effectsFirst(tools: ToolInfo[]): ToolInfo[] {
  return [...tools.filter((t) => t.area === "effects"), ...tools.filter((t) => t.area !== "effects")];
}

function ChatCard({ initial, onUpdate }: { initial: ChatState; onUpdate: (s: ChatState) => void }) {
  const { client, people, setFocus, approvals } = useApp();
  const [state, setState] = useState(initial);
  const [openCall, setOpenCall] = useState<string | null | undefined>(undefined);
  const events = useEvents();
  const latest = useRef(onUpdate);
  latest.current = onUpdate;

  useEffect(() => {
    if (state.status !== "running" && state.status !== "waiting_approval") return;
    const t = setInterval(async () => {
      try {
        const s = await client.chatState(state.request_id);
        setState(s);
        latest.current(s);
      } catch {
        // keep polling
      }
    }, 700);
    return () => clearInterval(t);
  }, [client, state.request_id, state.status]);

  const progress = useMemo(() => {
    if (state.status !== "running" && state.status !== "waiting_approval") return null;
    const mine = events.filter((e) => e.request_id === state.request_id);
    const last = mine[mine.length - 1];
    const wait = approvals.find((a) => a.request_id === state.request_id);
    if (wait) {
      const left = Math.max(0, Math.round(wait.expires - Date.now() / 1000));
      return `승인 대기 ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")} (${wait.tool})`;
    }
    if (!last) return "시작 중";
    if (last.kind === "run.start") return `${last.tool} 실행 중`;
    if (last.kind === "model.start") return "모델 생각 중";
    if (last.layer === "JIGI") return `tooljigi 판정 중 (${last.tool ?? ""})`;
    return "모델 생각 중";
  }, [events, state, approvals]);

  const person = people.find((p) => p.id === state.person_id);
  return (
    <div className="card">
      <div className="flex items-center gap-2 border-b border-line px-4 py-2 text-sm">
        <span>{person ? `${person.avatar} ${person.name}` : "∅ 호출자 없음"}</span>
        <span className="truncate text-sub">“{state.message}”</span>
        <button className="ml-auto text-xs text-sub hover:text-brand" onClick={() => setFocus(state.request_id)}>⌖ {state.request_id} 콘솔에서 보기</button>
        {(state.status === "running" || state.status === "waiting_approval") && (
          <button className="btn" onClick={() => void client.cancelChat(state.request_id)}>취소</button>
        )}
      </div>
      <div className="space-y-3 px-4 py-3">
        {progress && <div className="animate-pulse text-sm text-brand">● {progress}</div>}
        {state.answer && <div className="whitespace-pre-wrap leading-relaxed">{state.answer}</div>}
        {state.error && <div className="text-sm text-red-600">{state.error}</div>}
        {state.tools.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            {state.tools.map((t, i) => (
              <button
                key={`${t.call_id}-${i}`}
                className="badge code hover:border-brand"
                title={`${t.gate ?? ""}: ${t.reason} · 클릭: 인자·결과 보기`}
                onClick={() => setOpenCall(t.call_id)}
              >
                <Verdict v={t.verdict} light /> {t.tool}
                {t.ran === "scope_blocked" && <span className="text-amber-700">⛔</span>}
              </button>
            ))}
            <button className="btn ml-1 py-0.5 text-xs" onClick={() => setOpenCall(state.tools[0]?.call_id ?? null)}>
              ▤ 툴별 결과 ({state.tools.length})
            </button>
          </div>
        )}
        {openCall !== undefined && (
          <ToolCallsWindow
            title={`“${state.message.slice(0, 40)}” · ${state.request_id}`}
            calls={state.tools}
            initial={openCall}
            onClose={() => setOpenCall(undefined)}
          />
        )}
        {state.ended && (
          <div className="text-xs text-sub">
            {(state.ended - state.started).toFixed(1)}s · 툴 {state.tools.length}회 · 토큰 {state.tokens.toLocaleString()}
          </div>
        )}
      </div>
    </div>
  );
}
