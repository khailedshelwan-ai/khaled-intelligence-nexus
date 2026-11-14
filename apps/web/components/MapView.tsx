"use client";

import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import { api, type Row } from "@/lib/api";
import { InvSelect, Notice, useInv } from "./bits";

export default function MapView() {
  const inv = useInv();
  const ref = useRef<HTMLDivElement>(null);
  const [points, setPoints] = useState<Row[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!inv.id) return;
    api<Row[]>(`/api/investigations/${inv.id}/map`).then(setPoints).catch((e: Error) => setErr(e.message));
  }, [inv.id]);
  useEffect(() => {
    if (!ref.current) return;
    const map = new maplibregl.Map({
      container: ref.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "© OpenStreetMap",
          },
        },
        layers: [{ id: "osm", type: "raster", source: "osm" }],
      },
      center: [45, 24],
      zoom: 3,
    });
    map.addControl(new maplibregl.NavigationControl(), "top-left");
    for (const p of points) {
      const lat = Number(p.lat);
      const lon = Number(p.lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;
      new maplibregl.Marker({ color: "#e0b15a" })
        .setLngLat([lon, lat])
        .setPopup(new maplibregl.Popup().setText(`${p.name} · ${p.docs}`))
        .addTo(map);
    }
    return () => map.remove();
  }, [points]);
  return (
    <div className="grid gap-3">
      <InvSelect {...inv} />
      {err ? <Notice kind="error" text={err} /> : null}
      <div ref={ref} className="card h-[70vh] overflow-hidden" />
      <p className="text-xs text-moss">Locations are gazetteer centroids for orientation. They are not event coordinates.</p>
    </div>
  );
}
