import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Download, Send, KeyRound } from "lucide-react";
import { api, Project, useRead, useWrite } from "./api";
import { Feedback, Button, Modal } from "./ui";
import { Memory, Projects, Editor, Rows } from "./memories";

type Report = { created: number; duplicates: number };
function download(value: unknown, name: string) {
  const url = URL.createObjectURL(
    value instanceof Blob
      ? value
      : new Blob([JSON.stringify(value, null, 2)], {
          type: "application/json",
        }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = value instanceof Blob ? name : name + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
export function Exchange() {
  const [format, select] = useState("json");
  const [file, choose] = useState<File>(),
    client = useQueryClient();
  const action = useMutation({
    mutationFn: async (apply: boolean) => {
      if (!file) throw new Error("Choose a Cortex file");
      const multipart = /\.(csv|jsonl|md|zip)$/i.test(file.name);
      const data = new FormData();
      data.set("file", file);
      const report = await api<Report>(
        (multipart ? "/restore" : "/import") + "?apply=" + apply,
        multipart ? data : JSON.parse(await file.text()),
      );
      if (apply) void client.invalidateQueries();
      return { report, apply };
    },
  });
  const out = useMutation({
    mutationFn: async (project: string) => {
      if (format !== "json") {
        const result = await fetch("/api/v1/export/" + format, {
          method: "POST",
          headers: { "X-Cortex": "1" },
        });
        if (!result.ok) throw new Error("Could not export this dataset.");
        download(
          await result.blob(),
          "cortex." + (format === "markdown" ? "md" : format),
        );
        return;
      }
      const context = project
        ? await api<Memory[]>("/projects/" + project + "/context")
        : null;
      download(
        context
          ? context.map(({ title, content, source_id, types, valid_from }) => ({
              title,
              content,
              source_id,
              types,
              valid_from,
            }))
          : await api("/export", {}),
        project ? "context" : "cortex",
      );
    },
  });
  return (
    <>
      <section className="box stack">
        <h2>Download a copy</h2>
        <p>
          Full exports contain private records, version history and originals.
          Store these files securely. Project context includes up to 100 current
          non-sensitive memories and may include private content.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            out.mutate(String(new FormData(e.currentTarget).get("project_id")));
          }}
        >
          <select
            aria-label="Format"
            value={format}
            onChange={(e) => select(e.target.value)}
          >
            {["json", "jsonl", "markdown", "zip", "csv"].map((f) => (
              <option key={f} value={f}>
                {f.toUpperCase()}
              </option>
            ))}
          </select>
          {format === "json" && <Projects blank="Full dataset" />}
          <Button disabled={out.isPending}>
            <Download />
            Download
          </Button>
          <Feedback error={out.error} />
        </form>
      </section>
      <section className="box stack">
        <h2>Restore a Cortex dataset</h2>
        <p>
          Preview a full export before applying. Cross-account restores use new
          identifiers and disable sharing.
        </p>
        <input
          aria-label="Cortex dataset"
          type="file"
          accept=".json,.jsonl,.md,.csv,.zip"
          disabled={action.isPending}
          onChange={(e) => {
            choose(e.target.files?.[0]);
            action.reset();
          }}
        />
        <Feedback error={action.error} busy={action.isPending} />
        {action.data && (
          <p role="status">
            {action.data.apply ? "Imported" : "Ready to import"} ·{" "}
            {action.data.report.created} new · {action.data.report.duplicates}{" "}
            duplicates
          </p>
        )}
        {action.data?.apply ? null : (
          <Button
            disabled={!file || action.isPending}
            onClick={() => action.mutate(Boolean(action.data))}
          >
            {action.data ? "Apply import" : "Preview import"}
          </Button>
        )}
      </section>
    </>
  );
}
type Client = {
  id: string;
  name: string;
  project_id: string;
  read: boolean;
  write: boolean;
  revoked: boolean;
  last_access: string | null;
};
type Proposal = {
  id: string;
  integration_id: string;
  content: string;
  status: string;
  memory_id: string | null;
  expected_version: number | null;
  created_at: string;
};
function Previous({ id }: { id: string }) {
  const prior = useRead<Memory>("/memories/" + id);
  return (
    <>
      <Feedback error={prior.error} />
      <p>
        Current v{prior.data?.version} · {prior.data?.content}
      </p>
    </>
  );
}
export function Integrations({ projects }: { projects: Project[] }) {
  const clients = useRead<Client[]>("/integrations"),
    requests = useRead<Proposal[]>("/approvals");
  const issue = useWrite<{ key: string }>(),
    revoke = useWrite(),
    review = useWrite();
  const name = (id: string) => projects.find((p) => p.id === id)?.name ?? id;
  return (
    <>
      <section className="box stack">
        <h2>Project access</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const data = new FormData(e.currentTarget);
            issue.mutate({
              path: "/integrations",
              body: {
                name: data.get("name"),
                project_id: data.get("project_id"),
                read: data.has("read"),
                write: data.has("write"),
              },
            });
          }}
        >
          <div className="grid sm:grid-cols-2 gap-3">
            <label>
              Client name
              <input name="name" required maxLength={120} />
            </label>
            <label>
              Project
              <Projects blank="Select project" required />
            </label>
          </div>
          <div className="flex gap-4 flex-wrap">
            <label className="flex items-center">
              <input name="read" type="checkbox" />
              Read shared memories
            </label>
            <label className="flex items-center">
              <input name="write" type="checkbox" />
              Propose changes
            </label>
          </div>
          <Button disabled={issue.isPending}>
            <KeyRound />
            Generate key
          </Button>
          <Feedback error={issue.error} />
        </form>
        {issue.data && (
          <Modal title="Save this key now" close={() => issue.reset()}>
            <div className="stack">
              <p>
                This credential is shown once. Set CORTEX_API_KEY in your MCP
                client environment.
              </p>
              <code className="select-all">{issue.data.key}</code>
              <Button onClick={() => issue.reset()}>Done</Button>
            </div>
          </Modal>
        )}
        <Feedback error={clients.error || revoke.error} />
        {clients.data?.map((c) => (
          <div className="row" key={c.id}>
            <div>
              <strong>
                {c.name} · {name(c.project_id)}
              </strong>
              <p>
                {c.read && "Read "}
                {c.write && "Propose"} · Last active{" "}
                {c.last_access
                  ? new Date(c.last_access).toLocaleString()
                  : "never"}
              </p>
            </div>
            {c.revoked ? (
              "Revoked"
            ) : (
              <Button
                variant="outline"
                disabled={revoke.isPending}
                onClick={() => {
                  if (confirm("Revoke access for " + c.name + "?"))
                    revoke.mutate({
                      method: "DELETE",
                      path: "/integrations/" + c.id,
                    });
                }}
              >
                Revoke
              </Button>
            )}
          </div>
        ))}
      </section>
      <section className="box stack">
        <h2>Review proposals</h2>
        <p>
          Approval shares non-sensitive entries with authorized readers of the
          project. Check the source and content before approving.
        </p>
        <Feedback error={requests.error || review.error} />
        {!requests.data?.length && <p>No proposals.</p>}
        {requests.data?.map((r) => {
          const c = clients.data?.find((c) => c.id === r.integration_id);
          return (
            <div key={r.id} className="stack">
              <strong>
                {c?.name} · {c && name(c.project_id)} · {r.status} ·{" "}
                {r.created_at.slice(0, 10)}
              </strong>
              {r.memory_id && r.status === "pending" && (
                <Previous id={r.memory_id} />
              )}
              <div>{r.content}</div>
              {r.status === "pending" && (
                <div className="flex gap-3">
                  {[true, false].map((approve) => (
                    <Button
                      key={String(approve)}
                      variant={approve ? "default" : "outline"}
                      disabled={review.isPending || (approve && c?.revoked)}
                      onClick={() =>
                        review.mutate({
                          path: "/approvals/" + r.id,
                          body: { approve },
                        })
                      }
                    >
                      {approve ? "Approve" : "Reject"}
                    </Button>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </section>
    </>
  );
}
type Turn = {
  query: string;
  answer: string;
  sources: Memory[];
  model?: string;
  citations?: number[];
};
async function streamEvidence(
  body: unknown,
  display: (value: string) => void,
): Promise<Turn> {
  const response = await fetch("/api/v1/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Cortex": "1" },
    body: JSON.stringify(body),
  });
  if (!response.ok || !response.body)
    throw new Error(
      "Unable to retrieve evidence. Check your session and filters.",
    );
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "",
    answer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let end = buffer.indexOf("\n\n");
    while (end >= 0) {
      const [event, data] = buffer.slice(0, end).split("\ndata: ");
      buffer = buffer.slice(end + 2);
      if (event === "event: complete") return JSON.parse(data);
      if (event === "event: evidence") {
        answer += JSON.parse(data);
        display(answer);
      }
      end = buffer.indexOf("\n\n");
    }
  }
  throw new Error("The response was interrupted. Check your saved history.");
}
export function Chat() {
  const [provider, pick] = useState("");
  const [partial, display] = useState("");
  const saved = useRead<Turn[]>("/chat/history");
  const [recent, history] = useState<Turn[] | null>(null),
    [draft, edit] = useState("");
  const turns = recent ?? saved.data ?? [];
  const clear = useWrite(() => history([]));
  const send = useMutation({
    mutationFn: async (form: FormData) => {
      display("");
      const query = String(form.get("query"));
      if (provider) {
        const res = await api<{
          model: string;
          answer: string;
          sources: { citation: number; memory_id: string; version: number }[];
        }>("/summarize", {
          query,
          provider,
          project_id: form.get("project_id"),
          task: "reasoning",
        });
        const sources = await Promise.all(
          res.sources.map(async (ref) => {
            const versions = await api<Memory[]>(
              "/memories/" + ref.memory_id + "/versions",
            );
            const source = versions.find((v) => v.version === ref.version);
            if (!source) throw new Error("A cited version is unavailable");
            return source;
          }),
        );
        return {
          query,
          model: res.model,
          answer: res.answer,
          sources,
          citations: res.sources.map((ref) => ref.citation),
        };
      }
      return streamEvidence(
        {
          query,
          project_id: form.get("project_id") || null,
          as_of: form.get("as_of") || null,
          multi_hop: true,
        },
        display,
      );
    },
    onSuccess: (item) => history([item, ...turns]),
  });
  return (
    <>
      <section className="box">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send.mutate(new FormData(e.currentTarget));
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <label>
              Project
              <Projects
                required={!!provider}
                blank={provider ? "Choose project" : "All projects"}
              />
            </label>
            <label>
              As of
              <input name="as_of" type="date" disabled={!!provider} />
            </label>
          </div>
          <label>
            Answer mode
            <select value={provider} onChange={(e) => pick(e.target.value)}>
              <option value="">Cortex · local evidence</option>
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="gemini">Gemini</option>
              <option value="compatible">OpenAI-compatible endpoint</option>
            </select>
          </label>
          {provider && (
            <label className="flex items-center" key={provider}>
              <input type="checkbox" required />
              Send my question and up to eight current shared project excerpts
              to this provider. Requires server configuration.
            </label>
          )}
          <div className="flex gap-2">
            <input
              name="query"
              aria-label="Question"
              placeholder="Ask a question about your memories"
              required
              maxLength={1000}
            />
            <Button
              disabled={send.isPending || saved.isPending || clear.isPending}
            >
              <Send />
              Ask
            </Button>
          </div>
          <Feedback error={send.error} busy={send.isPending} />
          {send.isPending && partial && (
            <p aria-live="polite" className="whitespace-pre-wrap">
              {partial}
            </p>
          )}
          <Feedback error={saved.error || clear.error} />
          <p>
            Local questions and cited evidence are saved here. The latest 20
            appear when you return. Remote responses last until you leave this
            page.
          </p>
          {!!turns.length && (
            <Button
              type="button"
              variant="outline"
              disabled={send.isPending || clear.isPending}
              onClick={() => {
                if (
                  confirm(
                    "Delete all chat history? Saved memories will remain.",
                  )
                )
                  clear.mutate({ path: "/chat/history", method: "DELETE" });
              }}
            >
              Clear chat history
            </Button>
          )}
        </form>
      </section>
      {turns.map((t, i) => (
        <section className="box stack" key={turns.length - i}>
          <h2>{t.query}</h2>
          <div className="whitespace-pre-wrap">{t.answer}</div>
          {t.model ? (
            <p>Generated by {t.model}</p>
          ) : (
            <Button
              variant="outline"
              onClick={() => edit(t.query + "\n" + t.answer)}
            >
              <ArrowUpRight />
              Review as new memory
            </Button>
          )}
          {!!t.sources.length && (
            <details>
              <summary>{t.sources.length} supporting memories</summary>
              {t.citations ? (
                t.sources.map((source, index) => (
                  <div key={source.id}>
                    <strong>[{t.citations![index]}]</strong>
                    <Rows items={[source]} />
                  </div>
                ))
              ) : (
                <Rows items={t.sources} />
              )}
            </details>
          )}
        </section>
      ))}
      {draft && <Editor initial={draft} close={() => edit("")} />}
    </>
  );
}

export function Security() {
  const [remove, set] = useState(false);
  const submit = useWrite(() => window.location.reload());
  return (
    <section className="box stack">
      <h2>{remove ? "Delete account" : "Change password"}</h2>
      <form
        key={String(remove)}
        onSubmit={(e) => {
          e.preventDefault();
          const body = Object.fromEntries(new FormData(e.currentTarget));
          submit.mutate({
            path: remove ? "/auth/account" : "/auth/password",
            method: remove ? "DELETE" : "POST",
            body,
          });
        }}
      >
        <label>
          Current password
          <input
            required
            type="password"
            autoComplete="current-password"
            name="password"
          />
        </label>
        {remove ? (
          <>
            <p role="alert">
              This permanently deletes your account, memories, documents and
              access keys. Export a backup first if you want a copy.
            </p>
            <label>
              Type DELETE to confirm
              <input
                required
                name="confirmation"
                pattern="DELETE"
                autoComplete="off"
              />
            </label>
          </>
        ) : (
          <label>
            New password
            <input
              required
              minLength={12}
              type="password"
              name="new_password"
              placeholder="At least 12 characters"
              autoComplete="new-password"
            />
          </label>
        )}
        <Feedback error={submit.error} />
        <Button disabled={submit.isPending}>
          {remove
            ? "Permanently delete my account"
            : "Change password and sign out"}
        </Button>
      </form>
      <Button
        variant="ghost"
        onClick={() => {
          set(!remove);
          submit.reset();
        }}
      >
        {remove ? "Cancel deletion" : "Delete account…"}
      </Button>
    </section>
  );
}

type Suggestion = {
  text: string;
  evidence: { memory_id: string; version: number; source_id: string }[];
};
type Review = {
  run_id: string;
  summaries: Suggestion[];
  gaps: Suggestion[];
  archive_candidates: Suggestion[];
};
export function Maintenance() {
  const review = useWrite<Review>();
  return (
    <section className="box stack">
      <h2>Memory review</h2>
      <p>
        Inspect suggested summaries, knowledge gaps and archive candidates.
        Suggestions leave existing memories unchanged.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const fields = new FormData(e.currentTarget);
          review.mutate({
            path: "/memories/consolidate",
            body: {
              project_id: fields.get("project_id"),
              retention_days: Number(fields.get("days")),
            },
          });
        }}
      >
        <div className="grid sm:grid-cols-2 gap-3">
          <label>
            Project
            <Projects blank="Choose project" required />
          </label>
          <label>
            Retention period in days
            <input
              name="days"
              type="number"
              min="1"
              max="36500"
              defaultValue="365"
              required
            />
          </label>
        </div>
        <Button disabled={review.isPending}>Run review</Button>
      </form>
      <Feedback busy={review.isPending} error={review.error} />
      {review.data && (
        <>
          <small>Run {review.data.run_id}</small>
          {(["summaries", "gaps", "archive_candidates"] as const).map((key) => (
            <details key={key}>
              <summary className="capitalize">
                {key.replace("_", " ")} · {review.data[key].length}
              </summary>
              {review.data[key].map((item, i) => (
                <div className="py-3" key={i}>
                  <p>{item.text}</p>
                  <small>
                    {item.evidence
                      .map((r) => r.memory_id + " v" + r.version)
                      .join(", ")}
                  </small>
                </div>
              ))}
            </details>
          ))}
        </>
      )}
    </section>
  );
}
