"use client";
import { useState } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MarkerType,
  Position,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Project, useRead } from "./api";
import { Button, Feedback, Modal } from "./ui";

type Relation = {
  id: string;
  source: string;
  target: string;
  predicate: string;
  source_id: string;
  source_type: string;
  valid_from: string;
  valid_until: string | null;
  confidence: number;
  version: number;
};
type Graph = {
  nodes: { id: string; label: string; project_id: string | null }[];
  edges: Relation[];
  total: number;
};

function Evidence({ edge }: { edge: Relation }) {
  const src = useRead<{ content: string; name: string }>(
    "/sources/" + edge.source_id,
  );
  return (
    <div className="stack">
      <p>
        Valid from {edge.valid_from}{" "}
        {edge.valid_until && "until " + edge.valid_until} · Revision{" "}
        {edge.version}
      </p>
      <p>
        {edge.source_type} · {Math.round(edge.confidence * 100)}% confidence
      </p>
      <Feedback error={src.error} busy={src.isPending} />
      {src.data && (
        <>
          <strong>{src.data.name}</strong>
          <p className="max-h-72 overflow-auto whitespace-pre-wrap">
            {src.data.content}
          </p>
        </>
      )}
    </div>
  );
}

export function GraphView({ projects }: { projects: Project[] }) {
  const [project, setProject] = useState(""),
    [day, setDay] = useState(""),
    [query, setQuery] = useState(""),
    [focus, setFocus] = useState(""),
    [detail, setDetail] = useState<Relation | null>(null);
  const [limit, setLimit] = useState(60);
  const params = new URLSearchParams({ limit: String(limit) });
  if (project) params.set("project_id", project);
  if (day) params.set("as_of", day);
  const { data, error, isPending } = useRead<Graph>("/graph?" + params);
  const names = new Map(data?.nodes.map((n) => [n.id, n.label]));
  const matches = (id: string) =>
    focus
      ? focus === id
      : names.get(id)?.toLowerCase().includes(query.toLowerCase());
  const links =
    data?.edges.filter((e) => matches(e.source) || matches(e.target)) || [];
  const ids = new Set(links.flatMap((e) => [e.source, e.target]));
  const left = new Set(links.map((e) => e.source));
  const columns = [0, 0];
  const nodes = Array.from(ids).map((id) => {
    const side = left.has(id) && left.size < ids.size ? 0 : 1;
    const col = left.size === ids.size ? Number(columns[0] > columns[1]) : side;
    return {
      id,
      data: { label: names.get(id) },
      position: { x: col * 415, y: columns[col]++ * 100 },
      sourcePosition: Position.Right,
      targetPosition: Position.Left,
      style: {
        background: focus === id ? "var(--tint)" : "var(--panel)",
        color: "var(--ink)",
        border: "1px solid var(--line)",
        borderRadius: 10,
        width: 176,
        fontWeight: 600,
        fontSize: 14,
        overflowWrap: "anywhere" as const,
      },
    };
  });
  const edges = links.map((e) => ({
    ...e,
    label: e.predicate.replaceAll("_", " ").toLowerCase(),
    labelStyle: { fill: "var(--hot)", fontWeight: 600 },
    labelBgStyle: { fill: "var(--bg)" },
    markerEnd: { type: MarkerType.ArrowClosed },
  }));
  const title = (e: Relation) =>
    [
      names.get(e.source),
      e.predicate.toLowerCase().replaceAll("_", " "),
      names.get(e.target),
    ].join(" ");
  return (
    <section className="box stack">
      <div className="grid gap-3 md:grid-cols-3">
        <label>
          Project
          <select
            value={project}
            onChange={(e) => {
              setProject(e.target.value);
              setFocus("");
            }}
          >
            <option value="">All projects</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Valid on
          <input
            type="date"
            value={day}
            onChange={(e) => {
              setDay(e.target.value);
              setFocus("");
            }}
          />
        </label>
        <label>
          Find entity
          <input
            placeholder="Filter visible relationships"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setFocus("");
            }}
          />
        </label>
      </div>
      <Feedback error={error} busy={isPending} />
      {focus && (
        <Button variant="outline" onClick={() => setFocus("")}>
          Show all entities
        </Button>
      )}
      {data &&
        (!links.length ? (
          <p className="empty">
            No matching relationships. Add a fact with a subject, verb and
            object.
          </p>
        ) : (
          <>
            <div style={{ height: 420, background: "var(--bg)" }}>
              <ReactFlow
                key={params.toString() + focus + query}
                defaultNodes={nodes}
                defaultEdges={edges}
                fitView
                minZoom={0.1}
                maxZoom={2}
                nodesConnectable={false}
                deleteKeyCode={null}
                onNodeClick={(_, node) => setFocus(node.id)}
                onEdgeClick={(_, edge) =>
                  setDetail(links.find((e) => e.id === edge.id) || null)
                }
              >
                <Background />
                <Controls showInteractive={false} />
              </ReactFlow>
            </div>
            <h2>
              Relationships · {links.length} of {data.total}
            </h2>
            <div>
              {links.map((e) => (
                <button
                  key={e.id}
                  className="row w-full text-left"
                  onClick={() => setDetail(e)}
                >
                  <strong>{title(e)}</strong>
                  <small>{e.valid_from}</small>
                </button>
              ))}
            </div>
          </>
        ))}
      {data && data.total > limit && limit < 1000 && (
        <Button
          variant="outline"
          onClick={() => setLimit(Math.min(1000, limit + 60))}
        >
          Load more relationships
        </Button>
      )}
      {detail && (
        <Modal title={title(detail)} close={() => setDetail(null)}>
          <Evidence edge={detail} />
        </Modal>
      )}
    </section>
  );
}
