"use client";
import { GraphView } from "./graph";
import { Maintenance, Security, Exchange, Integrations, Chat } from "./tools";
import {
  MessageSquare,
  Workflow,
  ArrowLeftRight,
  Settings,
} from "lucide-react";
import { Memories, Documents } from "./memories";
import { Database, Files, History } from "lucide-react";
import { useState, useEffect } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  Folder,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Plus,
  Sun,
  SquarePen,
  Layers,
  Plug,
  Inbox,
} from "lucide-react";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Project, User, Audit, Stats, useRead, useWrite } from "./api";
import { Button, Modal, Feedback } from "./ui";

function Brand() {
  return (
    <div className="brand">
      <svg viewBox="-16 -16 32 32" aria-hidden>
        {Array.from({ length: 12 }, (_, i) => (
          <path
            key={i}
            d="M-2 -6 L3 -14"
            stroke="#ff7143"
            strokeWidth="3.4"
            transform={"rotate(" + i * 30 + ")"}
          />
        ))}
      </svg>
      Cortex
    </div>
  );
}
function Auth() {
  const options = useRead<{ registration: boolean }>("/auth/options");
  const [register, toggle] = useState(false);
  const submit = useWrite();
  return (
    <main className="auth">
      <div className="cover">
        <Brand />
        <svg viewBox="-300 -300 600 600" role="presentation">
          {Array.from({ length: 66 }, (_, i) => (
            <ellipse
              key={i}
              rx={248 - i * 2}
              ry="105"
              fill="none"
              stroke={i % 9 === 0 ? "#ff7241" : "#efd9ba"}
              strokeOpacity={i % 9 === 0 ? 1 : 0.58}
              transform={"rotate(" + i * 3 + ") translate(0 48)"}
            />
          ))}
        </svg>
        <div>
          <h1>
            One memory system.
            <br />
            Multiple AI minds.
          </h1>
          <p>Portable intelligence & memory infrastructure</p>
        </div>
      </div>
      <section>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submit.mutate({
              path: register ? "/auth/register" : "/auth/login",
              body: Object.fromEntries(new FormData(e.currentTarget)),
            });
          }}
        >
          <Brand />
          <h1>{register ? "Create your account" : "Welcome back"}</h1>
          <p>
            {register
              ? "Start a personal memory workspace."
              : "Sign in to your Cortex workspace."}
          </p>
          <label>
            Email address
            <input
              required
              name="email"
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
            />
          </label>
          <label>
            Password
            <input
              type="password"
              required
              minLength={register ? 12 : 1}
              placeholder={
                register ? "At least 12 characters" : "Your password"
              }
              name="password"
              autoComplete={register ? "new-password" : "current-password"}
            />
          </label>
          <Feedback error={submit.error} />
          <Button disabled={submit.isPending}>
            {register ? "Create account" : "Sign in"} <ArrowRight />
          </Button>
          {options.data?.registration ? (
            <p className="text-center">
              {register ? "Already have an account?" : "New to Cortex?"}{" "}
              <button
                type="button"
                className="link"
                onClick={() => {
                  toggle(!register);
                  submit.reset();
                }}
              >
                {register ? "Sign in" : "Create account"}
              </button>
            </p>
          ) : (
            <Feedback error={options.error} />
          )}
        </form>
      </section>
    </main>
  );
}
const pages = {
  Dashboard: LayoutDashboard,
  "Cortex chat": MessageSquare,
  "Knowledge graph": Workflow,
  "Memory explorer": Database,
  Timeline: History,
  Projects: Folder,
  Documents: Files,
  Integrations: Plug,
  "Import & export": ArrowLeftRight,
  "Memory audit": Activity,
  Settings,
};
type Page = keyof typeof pages;
function Events({ limit }: { limit?: number }) {
  const log = useRead<Audit[]>("/audit");
  return (
    <>
      <Feedback error={log.error} busy={log.isPending} />
      {log.data?.length === 0 ? (
        <p>No activity yet.</p>
      ) : (
        log.data?.slice(0, limit).map((row) => (
          <div className="row" key={row.id}>
            <Activity />
            <div className="flex-1">
              <strong>{row.action.replace(/[._]/g, " ")}</strong>
              <p>{row.target}</p>
            </div>
            <small>{new Date(row.created_at).toLocaleString()}</small>
          </div>
        ))
      )}
    </>
  );
}
function Dashboard({ go }: { go: (page: Page) => void }) {
  const stats = useRead<Stats>("/dashboard"),
    s = stats.data;
  const growth = Object.entries(s?.growth ?? {})
    .sort()
    .map(([date, count]) => ({ date, count }));
  return (
    <>
      <Feedback error={stats.error} busy={stats.isPending} />
      {s && (
        <>
          <section className="stats box">
            {(
              [
                ["Memories", s.memories, Layers],
                ["Projects", s.projects, Folder],
                ["Integrations", s.integrations, Plug],
                ["Pending review", s.pending, Inbox],
              ] as const
            ).map(([name, value, Icon]) => (
              <div key={name}>
                <p className="flex items-center gap-2">
                  <Icon />
                  {name}
                </p>
                <b>{value}</b>
              </div>
            ))}
          </section>
          <section className="grid md:grid-cols-[1.7fr_1fr] gap-5">
            <div className="box">
              <h2>Memory growth</h2>
              {growth.length ? (
                <ResponsiveContainer width="100%" height={170}>
                  <AreaChart data={growth}>
                    <XAxis dataKey="date" fontSize={11} />
                    <YAxis width={30} allowDecimals={false} />
                    <Tooltip contentStyle={{ background: "var(--panel)" }} />
                    <Area
                      dataKey="count"
                      dot
                      stroke="#f26d3b"
                      fill="#f26d3b"
                      fillOpacity={0.16}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <p className="empty">Your first memory starts the chart.</p>
              )}
            </div>
            <div className="box">
              <h2>Categories</h2>
              {["semantic", "episodic", "procedural", "decision"].map((k) => (
                <div key={k} className="row capitalize">
                  {k}
                  <b>{s.categories[k] || 0}</b>
                </div>
              ))}
              <p>{s.conflicts} flagged conflicts</p>
            </div>
          </section>
        </>
      )}
      <section className="box">
        <header>
          <h2>Recent activity</h2>
          <Button variant="ghost" onClick={() => go("Memory audit")}>
            View audit <ArrowRight />
          </Button>
        </header>
        <Events limit={5} />
      </section>
    </>
  );
}
function Workspace({ user }: { user: User }) {
  const [page, go] = useState<Page>("Dashboard"),
    [mobile, open] = useState(false);
  const [project, edit] = useState<Project | null>(null);
  const list = useRead<Project[]>("/projects"),
    save = useWrite(() => edit(null));
  const logout = useWrite(() => window.location.reload());
  const [dark, setDark] = useState(false);
  useEffect(() => setDark(localStorage.theme === "dark"), []);
  function start(p = { id: "", name: "", description: "" }) {
    save.reset();
    edit(p);
  }
  return (
    <div
      className={"workspace " + (mobile ? "show " : "") + (dark ? "dark" : "")}
    >
      {mobile && (
        <button
          aria-label="Close navigation"
          className="fixed inset-0 z-10 bg-black/30"
          onClick={() => open(false)}
        />
      )}
      <aside>
        <Brand />
        <nav>
          {Object.entries(pages).map(([key, Icon]) => (
            <button
              key={key}
              aria-current={page === key ? "page" : undefined}
              onClick={() => {
                go(key as Page);
                open(false);
              }}
            >
              <Icon />
              {key}
            </button>
          ))}
        </nav>
        <footer>
          <p className="truncate">{user.email}</p>
          <Button
            variant="ghost"
            onClick={() => logout.mutate({ path: "/auth/logout", body: {} })}
          >
            <LogOut />
            Sign out
          </Button>
          <Feedback error={logout.error} />
        </footer>
      </aside>
      <main>
        <header className="bar">
          <button
            aria-label="Navigation"
            className="md:hidden"
            onClick={() => open(true)}
          >
            <Menu />
          </button>
          <p>Personal workspace</p>
          <Button
            variant="ghost"
            aria-label="Switch theme"
            onClick={() => {
              localStorage.theme = dark ? "light" : "dark";
              setDark(!dark);
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </Button>
        </header>
        <article key={page}>
          <header>
            <h1>{page}</h1>
            {(page === "Dashboard" || page === "Projects") && (
              <Button onClick={() => start()}>
                <Plus />
                New project
              </Button>
            )}
          </header>
          {page === "Settings" && (
            <>
              <section className="box stack">
                <h2>Profile</h2>
                <p>{user.email}</p>
                <Button variant="outline" onClick={() => go("Integrations")}>
                  Manage access
                </Button>
                <Button variant="outline" onClick={() => go("Import & export")}>
                  Backup and restore
                </Button>
                <p>
                  Model configuration is managed by the server operator.
                  Credentials stay on the server.
                </p>
              </section>
              <Security />
            </>
          )}
          {page === "Integrations" && (
            <Integrations projects={list.data || []} />
          )}
          {page === "Knowledge graph" && (
            <GraphView projects={list.data || []} />
          )}
          {page === "Cortex chat" && <Chat />}
          {page === "Import & export" && <Exchange />}
          {page === "Memory explorer" && <Memories />}
          {page === "Timeline" && <Memories timeline />}
          {page === "Projects" && <Maintenance />}
          {page === "Documents" && <Documents />}
          {page === "Dashboard" && <Dashboard go={go} />}
          {page === "Memory audit" && (
            <section className="box">
              <Events />
            </section>
          )}
          {page === "Projects" && (
            <section className="box">
              <Feedback error={list.error} busy={list.isPending} />
              {list.data?.length === 0 && (
                <p className="empty">
                  Create a project to group related memories.
                </p>
              )}
              {list.data?.map((p) => (
                <div className="row" key={p.id}>
                  <Folder />
                  <div className="flex-1">
                    <strong>{p.name}</strong>
                    <p>{p.description}</p>
                  </div>
                  <Button variant="ghost" onClick={() => start(p)}>
                    <SquarePen />
                    Edit
                  </Button>
                </div>
              ))}
            </section>
          )}
        </article>
      </main>
      {project && (
        <Modal
          title={project.id ? "Edit project" : "New project"}
          close={() => edit(null)}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              save.mutate({
                path: "/projects" + (project.id ? "/" + project.id : ""),
                method: project.id ? "PATCH" : "POST",
                body: Object.fromEntries(new FormData(e.currentTarget)),
              });
            }}
          >
            <label>
              Name
              <input name="name" defaultValue={project.name} required />
            </label>
            <label>
              Description
              <textarea name="description" defaultValue={project.description} />
            </label>
            <Feedback error={save.error} />
            <Button disabled={save.isPending}>Save project</Button>
          </form>
        </Modal>
      )}
    </div>
  );
}
function Isolated({ user }: { user: User }) {
  const [client] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: false } } }),
  );
  return (
    <QueryClientProvider client={client}>
      <Workspace user={user} />
    </QueryClientProvider>
  );
}
function Root() {
  const session = useRead<User | null>("/auth/me");
  if (session.isPending)
    return (
      <div className="p-10">
        <Brand />
      </div>
    );
  if (session.error)
    return (
      <div className="p-10">
        <Feedback error={session.error} />
        <Button onClick={() => session.refetch()}>Retry</Button>
      </div>
    );
  return session.data ? (
    <Isolated key={session.data.id} user={session.data} />
  ) : (
    <Auth />
  );
}
export default function Page() {
  const [client] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: false } } }),
  );
  return (
    <QueryClientProvider client={client}>
      <Root />
    </QueryClientProvider>
  );
}
