import type { Metadata } from "next";
import { Lab } from "@/components/lab/lab";
import { Nav } from "@/components/nav";

export const metadata: Metadata = { title: "The Lab", description: "Pick a month, switch off a fee, and see exactly which real taxi trips and dollars drop out. Share any view by link." };

export default function LabPage() {
  return (<><Nav lab /><main id="main"><Lab /></main></>);
}
