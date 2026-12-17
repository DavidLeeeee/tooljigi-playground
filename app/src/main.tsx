import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { PlaygroundClient } from "./api/client";
import { connect, isTauri, serverLog } from "./platform";
import { AppProvider } from "./state/app";
import "./styles/index.css";

function Boot() {
  const [client, setClient] = useState<PlaygroundClient | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [log, setLog] = useState<string[]>([]);
  useEffect(() => {
    connect()
      .then((c) => setClient(new PlaygroundClient(c.base, c.token)))
      .catch(async (e) => {
        setError(String(e));
        setLog(await serverLog().catch(() => []));
      });
  }, []);
  if (error)
    return (
      <div className="mx-auto mt-20 max-w-2xl space-y-3 p-6">
        <h1 className="text-lg font-semibold text-red-700">서버를 시작하지 못했습니다</h1>
        <p className="text-sm">{error}</p>
        {!isTauri && <p className="text-sm text-sub">개발 모드: <code className="code">uv run playground-server --dev</code>를 먼저 실행하세요.</p>}
        {log.length > 0 && <pre className="term max-h-80 overflow-auto rounded-md p-3">{log.join("\n")}</pre>}
      </div>
    );
  if (!client) return <div className="mt-40 text-center text-sub">tooljigi-playground 서버를 시작하는 중…</div>;
  return (
    <AppProvider client={client}>
      <App />
    </AppProvider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Boot />
  </StrictMode>,
);
