import { useEffect, useState } from "react";
import type { Settings } from "../api/types";
import { Section, useLoad } from "../components/ui";
import { KILL_SHORTCUT } from "../platform";
import { useApp } from "../state/app";

const PROVIDER_NAME: Record<string, string> = { anthropic: "Anthropic", openai: "OpenAI", google: "Google" };

export function SettingsPage() {
  const { client, toast } = useApp();
  const loaded = useLoad(() => client.settings(), []);
  const health = useLoad(() => client.health(), []);
  const [s, setS] = useState<Settings | null>(null);
  const [key, setKey] = useState("");
  const [testing, setTesting] = useState(false);
  useEffect(() => setS(loaded.data), [loaded.data]);
  if (!s) return null;

  const save = async (patch: Partial<Settings>) => {
    try {
      setS(await client.saveSettings(patch));
      toast("설정 저장");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };
  const k = s.keys[s.provider];
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Section title="AI 모델">
        <div className="grid grid-cols-[140px_1fr] items-center gap-3 text-sm">
          <span className="text-sub">제공사</span>
          <div className="flex gap-2">
            {Object.keys(PROVIDER_NAME).map((p) => (
              <button key={p} className={`btn ${s.provider === p ? "btn-primary" : ""}`} onClick={() => void save({ provider: p as Settings["provider"], model: s.models[p]?.[0] ?? s.model })}>
                {PROVIDER_NAME[p]} {s.keys[p]?.set ? "●" : ""}
              </button>
            ))}
          </div>
          <span className="text-sub">모델</span>
          <ModelPicker provider={s.provider} model={s.model} hasKey={!!s.keys[s.provider]?.set} onPick={(model) => void save({ model })} />
          <span className="text-sub">API 키</span>
          <div className="space-y-2">
            {k?.set ? (
              <div className="flex items-center gap-2">
                <span className="code">{k.hint}</span>
                <button className="btn" disabled={testing} onClick={async () => {
                  setTesting(true);
                  try {
                    const r = await client.testApiKey(s.provider);
                    toast(r.ok ? "키 확인: 정상" : `키 확인 실패: ${r.error}`, r.ok ? "info" : "error");
                  } finally { setTesting(false); }
                }}>{testing ? "확인 중…" : "키 확인"}</button>
                <button className="btn" onClick={async () => setS(await client.deleteApiKey(s.provider))}>삭제</button>
              </div>
            ) : (
              <form className="flex gap-2" onSubmit={async (e) => {
                e.preventDefault();
                try { setS(await client.setApiKey(s.provider, key)); setKey(""); toast("키를 저장했습니다"); } catch (err) { toast((err as Error).message, "error"); }
              }}>
                <input className="input code w-80" type="password" autoComplete="off" placeholder={`${PROVIDER_NAME[s.provider]} API 키`} value={key} onChange={(e) => setKey(e.target.value)} />
                <button className="btn btn-primary" disabled={!key}>저장</button>
              </form>
            )}
            <p className="text-xs text-sub">{s.keys_persistent ? "키는 Windows 자격 증명 관리자에 저장되고, 화면에는 앞 4자리만 보입니다. 로그에 남지 않습니다." : "이 PC에는 keyring이 없어 서버가 꺼질 때까지 메모리에만 둡니다."}</p>
          </div>
        </div>
      </Section>
      <Section title="에이전트">
        <div className="grid grid-cols-[180px_1fr] items-center gap-3 text-sm">
          <span className="text-sub">요청당 최대 툴 호출</span>
          <input className="input w-24" type="number" min={1} max={20} defaultValue={s.max_tool_calls} onBlur={(e) => Number(e.target.value) !== s.max_tool_calls && void save({ max_tool_calls: Number(e.target.value) })} />
          <span className="text-sub">요청 시간 제한(초)</span>
          <input className="input w-24" type="number" min={30} max={1800} defaultValue={s.request_timeout} onBlur={(e) => Number(e.target.value) !== s.request_timeout && void save({ request_timeout: Number(e.target.value) })} />
          <span className="text-sub">인젝션 방어 문장</span>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={s.injection_defense} onChange={(e) => void save({ injection_defense: e.target.checked })} />
            <span className="text-xs text-sub">끄면 모델이 파일 속 지시에 더 잘 속습니다. 그래도 tooljigi가 막는지 비교해 보세요.</span>
          </label>
          <span className="text-sub">승인 대기 시간</span>
          <span className="text-xs text-sub">권한관리 → 예산·승인·송금에서 바꿉니다 (정책의 일부).</span>
          <span className="text-sub">비상정지 단축키</span>
          <span className="code">{KILL_SHORTCUT}</span>
        </div>
      </Section>
      <Section title="정보">
        {health.data && (
          <div className="space-y-2 text-sm">
            <div><span className="text-sub">작업 폴더</span> <span className="code">{health.data.workspace}</span></div>
            <div><span className="text-sub">앱 데이터</span> <span className="code">{health.data.data}</span></div>
            <div><span className="text-sub">Python</span> {health.data.python} · {health.data.platform}</div>
            <table className="tbl">
              <tbody>
                {Object.entries(health.data.versions).map(([n, v]) => <tr key={n}><td className="code">{n}</td><td className="code">{v ?? "—"}</td></tr>)}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  );
}

function ModelPicker({ provider, model, hasKey, onPick }: { provider: string; model: string; hasKey: boolean; onPick: (m: string) => void }) {
  const { client } = useApp();
  const [tick, setTick] = useState(0);
  const list = useLoad(() => client.providerModels(provider), [provider, hasKey, tick]);
  const [showUnknown, setShowUnknown] = useState(false);
  const all = list.data?.models ?? [];
  const models = all.filter((m) => showUnknown || m.tools);
  const hidden = all.length - models.length;
  const known = models.some((m) => m.id === model);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <select className="input code w-80" value={known ? model : ""} onChange={(e) => e.target.value && onPick(e.target.value)}>
          {!known && <option value="">{model} (직접 입력)</option>}
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.tools ? "✔ " : "? "}
              {m.id}
              {m.label !== m.id ? ` — ${m.label}` : ""}
              {m.deprecated ? " (지원 종료 예정)" : ""}
            </option>
          ))}
        </select>
        <button className="btn" onClick={() => setTick((t) => t + 1)} disabled={list.loading}>
          {list.loading ? "불러오는 중…" : "↻ 목록 새로고침"}
        </button>
        <label className="flex items-center gap-1 text-xs text-sub" title="공식 문서에서 툴 호출 지원을 확인하지 못한 모델">
          <input type="checkbox" checked={showUnknown} onChange={(e) => setShowUnknown(e.target.checked)} /> 툴 지원 미확인 모델도 보기
          {!showUnknown && hidden > 0 && ` (${hidden}개 숨김)`}
        </label>
      </div>
      <div className="flex items-center gap-2">
        <input
          className="input code w-80"
          key={provider + model}
          defaultValue={model}
          placeholder="모델 ID 직접 입력"
          onBlur={(e) => e.target.value.trim() && e.target.value.trim() !== model && onPick(e.target.value.trim())}
        />
        <span className="text-xs text-sub">목록에 없으면 직접 입력</span>
      </div>
      <p className="text-xs text-sub">
        {list.data?.source === "live"
          ? `이 키로 쓸 수 있는 모델 ${list.data.models.length}개 (제공사에서 바로 읽음, 최신순)`
          : (list.data?.error ?? "기본 목록")}
        . ✔ = 공식 문서 기준 툴 호출 지원, ? = 확인 안 됨(고르면 요청 때 오류가 날 수 있음). Claude 모델은 모두 툴 호출을 지원합니다.
      </p>
    </div>
  );
}
