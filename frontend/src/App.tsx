import {
  Activity,
  FileCheck2,
  FlaskConical,
  Gauge,
  HeartPulse,
  LogOut,
  Menu,
  Radar,
  ScrollText,
  UserCheck,
  Wrench,
} from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import { ApiError, clearToken, get, getToken, setToken, type Overview, type Session } from "./api";
import { SessionContext, useResource } from "./hooks";
import { Button, Empty, Problem, Tag } from "./ui";

const page = <K extends string>(load: () => Promise<Record<K, React.ComponentType>>, name: K) =>
  lazy(async () => ({ default: (await load())[name] }));

const PAGES = [
  { path: "/", label: "Overview", icon: Activity, view: page(() => import("./pages/Overview"), "OverviewPage") },
  { path: "/approvals", label: "Approvals", icon: UserCheck, view: page(() => import("./pages/Approvals"), "ApprovalsPage") },
  { path: "/threats", label: "Threat detection", icon: Radar, view: page(() => import("./pages/Threats"), "ThreatsPage") },
  { path: "/tools", label: "Tool inventory", icon: Wrench, view: page(() => import("./pages/Tools"), "ToolsPage") },
  { path: "/audit", label: "Audit log", icon: ScrollText, view: page(() => import("./pages/Audit"), "AuditPage") },
  { path: "/policy", label: "Policy", icon: FileCheck2, view: page(() => import("./pages/Policy"), "PolicyPage") },
  { path: "/playground", label: "Playground", icon: FlaskConical, view: page(() => import("./pages/Playground"), "PlaygroundPage") },
  { path: "/benchmark", label: "Benchmark", icon: Gauge, view: page(() => import("./pages/Benchmark"), "BenchmarkPage") },
  { path: "/health", label: "System health", icon: HeartPulse, view: page(() => import("./pages/Health"), "HealthPage") },
];

function Logo() {
  return (
    <span className="flex items-center gap-2.5 text-[17px] font-semibold tracking-tight">
      <img src="/favicon.svg" alt="" width={26} height={26} />
      MCP Shield
    </span>
  );
}

function SignIn({ onSession }: { onSession: (session: Session) => void }) {
  const [token, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setToken(token.trim());
    try {
      onSession(await get<Session>("/session"));
    } catch (cause) {
      clearToken();
      setError(
        cause instanceof ApiError && cause.status === 401
          ? "This token is not valid. The gateway prints a sign-in link when it starts."
          : (cause as Error).message,
      );
    }
  };
  return (
    <main className="grid min-h-dvh place-items-center p-5">
      <form onSubmit={(event) => void submit(event)} className="w-full max-w-sm space-y-5">
        <Logo />
        <div className="space-y-1.5">
          <label htmlFor="token" className="block font-medium">
            Console token
          </label>
          <input
            id="token"
            type="password"
            autoComplete="off"
            required
            className="field w-full"
            value={token}
            onChange={(event) => setInput(event.target.value)}
          />
          <p className="text-[13px] text-faint">In demo mode, open the link that the gateway prints when it starts.</p>
        </div>
        {error && <Problem message={error} />}
        <Button kind="primary" type="submit" className="w-full">
          Sign in
        </Button>
      </form>
    </main>
  );
}

function Shell({ session, signOut }: { session: Session; signOut: () => void }) {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const { data, error } = useResource<Overview>("/overview", 5000);
  const current = PAGES.find((item) => item.path === location.pathname);
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[232px_minmax(0,1fr)]">
      <aside className="border-line bg-panel max-lg:border-b lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:border-r">
        <div className="flex h-14 items-center justify-between px-4">
          <Logo />
          <button
            type="button"
            className="rounded p-2 lg:hidden"
            aria-label="Menu"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            <Menu size={20} />
          </button>
        </div>
        <nav aria-label="Main" className={`space-y-0.5 px-2.5 pb-3 lg:block lg:pt-2 ${open ? "" : "hidden"}`}>
          {PAGES.map(({ path, label, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              end
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `flex h-9 items-center gap-3 rounded-md px-2.5 transition-colors ${
                  isActive ? "bg-raised font-medium text-ink" : "text-soft hover:bg-raised/60 hover:text-ink"
                }`
              }
            >
              <Icon size={17} aria-hidden />
              <span className="flex-1">{label}</span>
              {path === "/approvals" && !!data?.pending_approvals && (
                <span
                  className="rounded-full bg-sev-medium px-1.5 text-xs font-semibold text-ground"
                  aria-label={`${data.pending_approvals} pending`}
                >
                  {data.pending_approvals}
                </span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto hidden items-center gap-2 border-t border-line p-4 lg:flex">
          <div className="min-w-0 flex-1">
            <p className="truncate font-medium">{session.id}</p>
            <p className="text-[13px] text-faint">
              {session.access} · v{session.version}
            </p>
          </div>
          <button type="button" aria-label="Sign out" title="Sign out" className="p-1.5 text-soft hover:text-ink" onClick={signOut}>
            <LogOut size={17} />
          </button>
        </div>
      </aside>
      <div className="min-w-0">
        <header className="flex min-h-14 flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2.5 sm:px-6">
          <h1 className="text-lg font-semibold">{current?.label ?? "Not found"}</h1>
          <div className="flex items-center gap-3 text-[13px] text-soft">
            {session.demo && <Tag tone="warn">Demo: synthetic data</Tag>}
            <span className="flex items-center gap-1.5" role="status">
              <span className={`size-2 rounded-full ${error ? "bg-deny" : "bg-brand"}`} aria-hidden />
              {error ? "Gateway unreachable" : "Gateway online"}
            </span>
          </div>
        </header>
        <main className="px-4 pb-10 sm:px-6">
          <Suspense fallback={<div className="h-72 animate-pulse rounded-lg bg-panel" />}>
            <Routes>
              {PAGES.map(({ path, view: View }) => (
                <Route key={path} path={path} element={<View />} />
              ))}
              <Route path="*" element={<Empty title="This page does not exist">Choose an area from the menu.</Empty>} />
            </Routes>
          </Suspense>
        </main>
      </div>
    </div>
  );
}

export function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [checking, setChecking] = useState(() => getToken() !== null);
  const [error, setError] = useState<string | null>(null);
  const signOut = useCallback(() => {
    clearToken();
    setSession(null);
  }, []);
  const check = useCallback(async () => {
    try {
      setSession(await get<Session>("/session"));
      setError(null);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) clearToken();
      else setError((cause as Error).message);
    }
    setChecking(false);
  }, []);
  useEffect(() => {
    if (getToken() === null) return;
    const timer = window.setTimeout(() => void check(), 0);
    return () => window.clearTimeout(timer);
  }, [check]);

  const context = useMemo(() => (session ? { session, signOut } : null), [session, signOut]);
  if (checking) return <p className="p-6 text-soft">Connecting to the gateway…</p>;
  if (error)
    return (
      <main className="mx-auto max-w-xl p-6">
        <Problem message={error} onRetry={() => void check()} />
      </main>
    );
  if (!context) return <SignIn onSession={setSession} />;
  return (
    <SessionContext value={context}>
      <Shell session={context.session} signOut={signOut} />
    </SessionContext>
  );
}
