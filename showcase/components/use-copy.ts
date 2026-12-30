"use client";
import { useCallback, useEffect, useRef, useState } from "react";

function oldCopy(text: string) {
  const box = document.createElement("textarea");
  box.value = text; box.style.position = "fixed"; box.style.opacity = "0";
  document.body.append(box); box.select();
  const ok = document.execCommand("copy"); box.remove();
  return ok;
}

export function useCopy(): [boolean, (text: string) => void] {
  const [done, setDone] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const copy = useCallback(async (text: string) => {
    let ok = true;
    try { await navigator.clipboard.writeText(text); } catch { ok = oldCopy(text); }
    if (!ok) return;
    setDone(true); clearTimeout(timer.current); timer.current = setTimeout(() => setDone(false), 1800);
  }, []);
  return [done, copy];
}
