import { useState } from "react";
import { FileUp, Plus, ChevronRight, FileText } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, useRead, useWrite, Project } from "./api";
import { Button, Feedback, Modal } from "./ui";
export type Memory = {
  id: string;
  project_id: string | null;
  title: string;
  content: string;
  types: string[];
  subject: string;
  predicate: string;
  object: string;
  entities: string[];
  source_id: string;
  source_type: string;
  created_at: string;
  updated_at: string;
  valid_from: string;
  valid_until: string | null;
  status: string;
  shared: boolean;
  version: number;
  confidence: number;
  importance: number;
  conflicts: string[];
  sensitivity: string;
};
type Evidence = {
  id: string;
  name: string;
  kind: string;
  created_at: string;
  content: string;
};
const types = ["semantic", "episodic", "procedural", "decision"];
type Close = { close: () => void };
export function Projects({
  blank = "All projects",
  ...props
}: { blank?: string } & React.ComponentProps<"select">) {
  const projects = useRead<Project[]>("/projects");
  return (
    <select aria-label="Project" name="project_id" {...props}>
      <option value="">{blank}</option>
      {projects.data?.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name}
        </option>
      ))}
    </select>
  );
}
function Source({ id }: { id: string }) {
  const s = useRead<Evidence>("/sources/" + id);
  return (
    <>
      <Feedback busy={s.isPending} error={s.error} />
      {s.data && (
        <div className="stack">
          <a
            className="link"
            href={"/api/v1/sources/" + id + "/original"}
            download={s.data.name}
          >
            Download {s.data.name}
          </a>
          <p className="whitespace-pre-wrap max-h-72 overflow-auto">
            {s.data.content}
          </p>
        </div>
      )}
    </>
  );
}
export function Documents() {
  const [id, select] = useState(""),
    [upload, set] = useState(false);
  const sources = useRead<Evidence[]>("/sources?limit=1000");
  return (
    <section className="box">
      <header>
        <h2>Original sources</h2>
        <Button onClick={() => set(true)}>
          <FileUp />
          Upload
        </Button>
      </header>
      <Feedback error={sources.error} busy={sources.isPending} />
      {sources.data?.length === 0 && <p>No sources yet.</p>}
      {sources.data?.map((s) => (
        <button
          key={s.id}
          className="row w-full text-left"
          onClick={() => select(s.id)}
        >
          <FileText />
          <span className="flex-1">{s.name}</span>
          <small>
            {s.kind} · {s.created_at.slice(0, 10)}
          </small>
        </button>
      ))}
      {id && (
        <Modal title="Source" close={() => select("")}>
          <Source id={id} />
        </Modal>
      )}
      {upload && <Upload close={() => set(false)} />}
    </section>
  );
}
function Upload({ close, project }: { project?: string } & Close) {
  const client = useQueryClient();
  const [progress, show] = useState("");
  const upload = useMutation({
    mutationFn: async (body: FormData) => {
      const file = body.get("file") as File;
      if (file.size <= 100000) return api<{ created: number }>("/ingest", body);
      type Job = {
        id: string;
        status: string;
        error: string | null;
        created: number;
      };
      let job = await api<Job>("/jobs/ingest", body);
      for (let tries = 0; tries < 120; tries++) {
        if (job.status === "done") return job;
        if (job.status === "dead")
          throw new Error(job.error || "Processing failed");
        show("Ingestion " + job.status + " · " + job.id);
        await new Promise((resolve) => setTimeout(resolve, 1500));
        job = await api<Job>("/jobs/" + job.id);
      }
      throw new Error(
        "Still processing. Check the audit log or submit the same file to check progress.",
      );
    },
    onSuccess: () => void client.invalidateQueries(),
  });
  return (
    <Modal title="Upload document" close={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const body = new FormData(e.currentTarget);
          if (!body.get("project_id")) body.delete("project_id");
          show("");
          upload.mutate(body);
        }}
      >
        <label>
          Project
          <Projects blank="Unassigned" defaultValue={project} />
        </label>
        <label>
          File up to 2 MB
          <input
            name="file"
            type="file"
            required
            accept=".txt,.md,.pdf,.docx,.csv,.json"
          />
        </label>
        <p>
          TXT, Markdown, PDF, DOCX, CSV or JSON. Review extracted memories
          before sharing them.
        </p>
        <Feedback error={upload.error} />
        {upload.isPending && progress && (
          <small role="status">{progress}</small>
        )}
        {upload.data ? (
          <>
            <p role="status">{upload.data.created} memories added</p>
            <Button type="button" onClick={close}>
              Done
            </Button>
          </>
        ) : (
          <Button disabled={upload.isPending}>
            {upload.isPending ? "Processing…" : "Extract memories"}
          </Button>
        )}
      </form>
    </Modal>
  );
}
function History({ id }: { id: string }) {
  const versions = useRead<Memory[]>("/memories/" + id + "/versions");
  return (
    <>
      <Feedback error={versions.error} />
      {versions.data?.map((m) => (
        <div key={m.version} className="py-2">
          <strong>
            v{m.version} · {m.updated_at.slice(0, 10)} · {m.status}
          </strong>
          <p>{m.content}</p>
          <small>
            {m.valid_from} — {m.valid_until || "ongoing"} ·{" "}
            {m.shared ? "Shared" : "Private"}
          </small>
        </div>
      ))}
    </>
  );
}
export function Editor({
  m,
  close,
  project,
  initial,
}: { m?: Memory; project?: string; initial?: string } & Close) {
  const save = useWrite(close);
  return (
    <Modal title={m ? "Memory · v" + m.version : "New memory"} close={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget),
            types = data.getAll("types");
          const body = {
            title: data.get("title") || undefined,
            content: data.get("content"),
            types: types.length ? types : undefined,
            shared: data.has("shared"),
            valid_from: data.get("valid_from") || undefined,
            valid_until: data.get("valid_until") || null,
          };
          save.mutate(
            m
              ? {
                  path: "/memories/" + m.id,
                  method: "PATCH",
                  body: {
                    ...body,
                    status: data.get("status"),
                    expected_version: m.version,
                  },
                }
              : {
                  path: "/memories",
                  body: { ...body, project_id: data.get("project_id") || null },
                },
          );
        }}
      >
        {m ? (
          <>
            <p>
              {m.source_type} · {m.sensitivity} ·{" "}
              {Math.round(m.confidence * 100)}% confidence ·{" "}
              {Math.round(m.importance * 100)}% importance
            </p>
            {m.predicate && (
              <p>
                {m.subject} → {m.predicate} → {m.object}
              </p>
            )}
            {m.conflicts.length > 0 && (
              <p role="alert">
                Potential conflicts with {m.conflicts.join(", ")}
              </p>
            )}
            <details>
              <summary>Original source</summary>
              <Source id={m.source_id} />
            </details>
            <details>
              <summary>Version history</summary>
              <History id={m.id} />
            </details>
          </>
        ) : (
          <label>
            Project
            <Projects blank="Unassigned" defaultValue={project} />
          </label>
        )}
        <label>
          Title
          <input
            name="title"
            maxLength={240}
            defaultValue={m?.title}
            placeholder="Use first line"
          />
        </label>
        <label>
          Content
          <textarea
            name="content"
            required
            maxLength={16000}
            defaultValue={m?.content || initial}
          />
        </label>
        <fieldset className="flex gap-3 flex-wrap">
          <legend>Categories</legend>
          {types.map((t) => (
            <label className="flex items-center capitalize" key={t}>
              <input
                type="checkbox"
                name="types"
                value={t}
                defaultChecked={m?.types.includes(t)}
              />
              {t}
            </label>
          ))}
        </fieldset>
        <div className="grid grid-cols-2 gap-3">
          <label>
            Valid from
            <input type="date" name="valid_from" defaultValue={m?.valid_from} />
          </label>
          <label>
            Until (exclusive)
            <input
              type="date"
              name="valid_until"
              defaultValue={m?.valid_until || ""}
            />
          </label>
        </div>
        {m && (
          <label>
            Status
            <select name="status" defaultValue={m.status}>
              <option value="active">Active</option>
              <option value="archived">Archived</option>
            </select>
          </label>
        )}
        <label className="flex items-center">
          <input type="checkbox" name="shared" defaultChecked={m?.shared} />
          Share with authorized project readers
        </label>
        <Feedback error={save.error} />
        <Button disabled={save.isPending}>Save memory</Button>
      </form>
    </Modal>
  );
}
export function Rows({
  items,
  timeline = false,
}: {
  items: Memory[];
  timeline?: boolean;
}) {
  const [item, set] = useState<Memory>();
  return (
    <>
      {!items.length && <p className="empty">No memories to show.</p>}
      {items.map((m) => (
        <button
          key={m.id}
          className="row w-full text-left"
          onClick={() => set(m)}
        >
          {timeline && <time>{m.valid_from}</time>}
          <div className="flex-1">
            <strong>{m.title}</strong>
            <p className="line-clamp-2">{m.content}</p>
            <small>
              {m.types.join(" / ")} · {m.source_type} · {m.status} ·{" "}
              {m.shared ? "Shared" : "Private"}{" "}
              {m.conflicts.length > 0 && " · Conflict"}
            </small>
          </div>
          <ChevronRight />
        </button>
      ))}
      {item && <Editor m={item} close={() => set(undefined)} />}
    </>
  );
}
export function Memories({ timeline = false }: { timeline?: boolean }) {
  const [project, setProject] = useState(""),
    [q, search] = useState(""),
    [type, filter] = useState(""),
    [date, asOf] = useState(""),
    [modal, set] = useState(""),
    [offset, page] = useState(0);
  const path =
    (timeline && project
      ? "/projects/" + project + "/timeline?"
      : "/memories?project_id=" + project + "&") +
    "limit=100&offset=" +
    offset;
  const results = useQuery({
    queryKey: [path, q, date, type],
    queryFn: () =>
      q
        ? api<Memory[]>("/memories/search", {
            query: q,
            project_id: project || null,
            as_of: date || null,
            type: type || null,
            limit: 100,
          })
        : api<Memory[]>(path),
  });
  let items = (results.data || []).filter(
    (m) =>
      (!type || m.types.includes(type)) &&
      (!date ||
        (m.valid_from <= date && (!m.valid_until || m.valid_until > date))),
  );
  if (timeline) items.sort((a, b) => a.valid_from.localeCompare(b.valid_from));
  return (
    <section className="box">
      {!timeline && (
        <header>
          <Button variant="outline" onClick={() => set("upload")}>
            <FileUp />
            Upload
          </Button>
          <Button onClick={() => set("new")}>
            <Plus />
            New memory
          </Button>
        </header>
      )}
      <form
        className="mb-5"
        onSubmit={(e) => {
          e.preventDefault();
          search(String(new FormData(e.currentTarget).get("query")).trim());
          page(0);
        }}
      >
        <div className="flex gap-2">
          <input
            type="search"
            name="query"
            placeholder="Search memories"
            aria-label="Search memories"
          />
          <Button>Search</Button>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Projects
            value={project}
            onChange={(e) => {
              setProject(e.target.value);
              page(0);
            }}
          />
          <select
            aria-label="Category"
            onChange={(e) => filter(e.target.value)}
          >
            <option value="">All categories</option>
            {types.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
          <input
            type="date"
            aria-label="Valid on"
            value={date}
            onChange={(e) => asOf(e.target.value)}
          />
        </div>
      </form>
      <Feedback error={results.error} busy={results.isPending} />
      {results.data && <Rows items={items} timeline={timeline} />}
      {!q && (
        <div className="row">
          {offset > 0 && (
            <Button variant="outline" onClick={() => page(offset - 100)}>
              Previous
            </Button>
          )}
          <small>Filters apply to this page.</small>
          {results.data?.length === 100 && (
            <Button variant="outline" onClick={() => page(offset + 100)}>
              Next
            </Button>
          )}
        </div>
      )}
      {modal === "new" && <Editor project={project} close={() => set("")} />}
      {modal === "upload" && <Upload project={project} close={() => set("")} />}
    </section>
  );
}
