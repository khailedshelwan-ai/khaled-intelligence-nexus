"use client";

import { useParams } from "next/navigation";
import { InvestigationLive } from "@/components/pages";

export default function Page() {
  const params = useParams<{ id: string }>();
  return <InvestigationLive id={Number(params.id)} />;
}
