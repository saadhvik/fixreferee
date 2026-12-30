"use client";
import { useEffect, useState } from "react";
import { Home } from "@/components/home";
import { Lab } from "@/components/lab/lab";
import { Motion } from "@/components/motion-root";
import { Nav } from "@/components/nav";

/** The same two pages, switched by the # part of the address, for places that can only host one file. */
export function App({ start }: { start: "home" | "lab" }) {
  const [view, setView] = useState(start);
  useEffect(() => {
    const go = () => {
      const id = window.location.hash.slice(1);
      if (id === "main") return;
      const next = id.startsWith("lab") ? "lab" : "home";
      setView(next);
      if (next === "home" && id) requestAnimationFrame(() => requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView()));
    };
    window.addEventListener("hashchange", go);
    return () => window.removeEventListener("hashchange", go);
  }, []);
  return <Motion>{view === "lab" ? <><Nav lab /><main id="main"><Lab /></main></> : <Home />}</Motion>;
}
