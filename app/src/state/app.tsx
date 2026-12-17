import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import type { ReactNode } from "react";
import { PlaygroundClient } from "../api/client";
import type { Approval, ConsoleEvent, Person, ServerState } from "../api/types";
import { notify, onKillShortcut } from "../platform";

const KEEP = 5000;

/** Console events outside React state: thousands of lines arrive fast, screens re-render once per frame. */
export class EventStore {
  private items: ConsoleEvent[] = [];
  private listeners = new Set<() => void>();
  private scheduled = false;
  private snapshot: ConsoleEvent[] = [];

  add(events: ConsoleEvent[]) {
    if (!events.length) return;
    const lastSeq = this.items.length ? this.items[this.items.length - 1].seq : 0;
    const fresh = events.filter((e) => e.seq > lastSeq);
    if (!fresh.length) return;
    this.items = this.items.concat(fresh);
    if (this.items.length > KEEP) this.items = this.items.slice(-KEEP);
    if (!this.scheduled) {
      this.scheduled = true;
      requestAnimationFrame(() => {
        this.scheduled = false;
        this.snapshot = this.items;
        this.listeners.forEach((l) => l());
      });
    }
  }

  clear() {
    this.items = [];
    this.snapshot = [];
    this.listeners.forEach((l) => l());
  }

  lastSeq() {
    return this.items.length ? this.items[this.items.length - 1].seq : 0;
  }

  subscribe = (l: () => void) => {
    this.listeners.add(l);
    return () => this.listeners.delete(l);
  };

  get = () => this.snapshot;
}

export type Page = "test" | "tools" | "policy" | "people" | "logs" | "settings";

export interface Toast {
  id: number;
  kind: "info" | "error" | "warn";
  text: string;
}

interface AppContextValue {
  client: PlaygroundClient;
  events: EventStore;
  connected: boolean;
  server: ServerState;
  people: Person[];
  reloadPeople: () => Promise<void>;
  personId: string;
  setPersonId: (id: string) => void;
  noCaller: boolean;
  setNoCaller: (v: boolean) => void;
  approvals: Approval[];
  dropApproval: (id: string) => void;
  selected: ConsoleEvent | null;
  select: (e: ConsoleEvent | null) => void;
  focus: string | null;
  setFocus: (id: string | null) => void;
  page: Page;
  setPage: (p: Page) => void;
  toasts: Toast[];
  toast: (text: string, kind?: Toast["kind"]) => void;
  setKill: (on: boolean) => Promise<void>;
  policyTick: number;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ client, children }: { client: PlaygroundClient; children: ReactNode }) {
  const events = useMemo(() => new EventStore(), []);
  const [connected, setConnected] = useState(false);
  const [server, setServer] = useState<ServerState>({ kill_switch: false, policy_version: 0 });
  const [people, setPeople] = useState<Person[]>([]);
  const [personId, setPersonId] = useState("lead");
  const [noCaller, setNoCaller] = useState(false);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [selected, select] = useState<ConsoleEvent | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  const [page, setPage] = useState<Page>("test");
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [policyTick, setPolicyTick] = useState(0);
  const toastId = useRef(0);

  const toast = useCallback((text: string, kind: Toast["kind"] = "info") => {
    const id = ++toastId.current;
    setToasts((t) => [...t.slice(-4), { id, kind, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "error" ? 8000 : 4500);
  }, []);

  const reloadPeople = useCallback(async () => {
    const { people } = await client.people();
    setPeople(people);
  }, [client]);

  const dropApproval = useCallback((id: string) => setApprovals((a) => a.filter((x) => x.id !== id)), []);

  const setKill = useCallback(
    async (on: boolean) => {
      try {
        const res = await client.setKillSwitch(on);
        setServer((s) => ({ ...s, kill_switch: res.on }));
      } catch (e) {
        toast(`비상정지 변경 실패: ${(e as Error).message}`, "error");
      }
    },
    [client, toast],
  );

  useEffect(() => {
    let stop = () => {};
    let cancelled = false;
    (async () => {
      try {
        const [recent, pending] = await Promise.all([client.recentEvents(2000), client.approvals()]);
        if (cancelled) return;
        events.add(recent.events);
        setApprovals(pending.approvals);
        await reloadPeople();
      } catch (e) {
        toast(`초기 데이터를 못 읽었습니다: ${(e as Error).message}`, "error");
      }
      if (cancelled) return;
      stop = client.stream(
        {
          console: (e) => {
            events.add([e]);
            if (e.kind === "approval.answered" || e.kind === "decision") {
              const id = (e.data?.approval_id as string) ?? null;
              if (id) setApprovals((a) => a.filter((x) => x.id !== id));
            }
            if (e.kind === "person.saved" || e.kind === "person.deleted") void reloadPeople();
            if (e.kind === "policy.reloaded") setPolicyTick((t) => t + 1);
            if (e.layer === "JIGI" && e.kind === "decision" && e.reason?.startsWith("changed_during_approval"))
              toast(`승인했지만 재검사에서 거부됨: ${e.reason}`, "warn");
          },
          approval: (item) => {
            // The console copy is redacted; the approver must see the real final arguments.
            client.approvals().then((r) => setApprovals(r.approvals)).catch(() => setApprovals((a) => (a.some((x) => x.id === item.id) ? a : [...a, item])));
            if (document.hidden) void notify("승인 요청", `${item.requester.name ?? item.requester.id} · ${item.tool}`);
          },
          state: (s) => setServer(s),
          notification: (n) => {
            void notify(n.title, n.message);
            toast(`🔔 ${n.title} — ${n.message}`);
          },
          connection: setConnected,
        },
        events.lastSeq(),
      );
    })();
    return () => {
      cancelled = true;
      stop();
    };
  }, [client, events, reloadPeople, toast]);

  useEffect(() => {
    let off = () => {};
    void onKillShortcut(() => {
      void setKill(true);
      toast("단축키로 비상정지를 켰습니다", "warn");
    }).then((f) => (off = f));
    return () => off();
  }, [setKill, toast]);

  // Approvals expire on the server; drop them here too.
  useEffect(() => {
    const t = setInterval(() => setApprovals((a) => a.filter((x) => x.expires * 1000 > Date.now())), 1000);
    return () => clearInterval(t);
  }, []);

  const value: AppContextValue = {
    client, events, connected, server, people, reloadPeople, personId, setPersonId, noCaller, setNoCaller,
    approvals, dropApproval, selected, select, focus, setFocus, page, setPage, toasts, toast, setKill, policyTick,
  };
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp outside AppProvider");
  return ctx;
}

export function useEvents(): ConsoleEvent[] {
  const { events } = useApp();
  return useSyncExternalStore(events.subscribe, events.get);
}

export function usePerson(): Person | undefined {
  const { people, personId } = useApp();
  return people.find((p) => p.id === personId);
}
