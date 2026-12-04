"use client";
import dynamic from "next/dynamic";
const Graph = dynamic(() => import("@/components/GraphView"), { ssr: false });
export default function Page() { return <Graph />; }
