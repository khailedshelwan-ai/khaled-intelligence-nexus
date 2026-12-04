"use client";

import { Background, Controls, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useEffect, useMemo, useState } from "react";
import { api, type Row } from "@/lib/api";
import { useI18n, useLabel } from "@/lib/i18n";
import { InvSelect, Notice, useInv } from "./bits";

export default function GraphView() {
  const { t } = useI18n();
  const label = useLabel();
  const inv = useInv();
  const [graph, setGraph] = useState<{ nodes: Row[]; edges: Row[] }>({ nodes: [], edges: [] });
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!inv.id) return;
    api<{ nodes: Row[]; edges: Row[] }>(`/api/investigations/${inv.id}/graph`)
      .then(setGraph)
      .catch((e: Error) => setErr(e.message));
  }, [inv.id]);
  const nodes: Node[] = useMemo(() => graph.nodes.map((n, i) => ({
    id: String(n.id),
    position: { x: (i % 4) * 230, y: Math.floor(i / 4) * 120 },
    data: { label: `${n.label}\n${label(String(n.type))}` },
    style: { background: "#16201c", color: "#e7f0ea", border: "1px solid #e0b15a", borderRadius: 12, fontSize: 12, width: 190 },
  })), [graph.nodes, label]);
  const edges: Edge[] = useMemo(() => graph.edges.map((e) => ({
    id: String(e.id),
    source: String(e.src_entity_id),
    target: String(e.dst_entity_id),
    label: label(String(e.rel_type)),
    style: { stroke: e.rel_type === "CO_MENTIONED" ? "#5c6b63" : "#e0b15a" },
    labelStyle: { fill: "#93a79a", fontSize: 10 },
  })), [graph.edges, label]);
  return (
    <div className="grid gap-3">
      <InvSelect {...inv} />
      <p className="text-sm text-moss">{t("disclaimer")}</p>
      {err ? <Notice kind="error" text={err} /> : null}
      <div className="card h-[70vh] overflow-hidden">
        {nodes.length ? <ReactFlow nodes={nodes} edges={edges} fitView colorMode="dark"><Background /><Controls /></ReactFlow> : <div className="p-4"><Notice kind="empty" /></div>}
      </div>
    </div>
  );
}
