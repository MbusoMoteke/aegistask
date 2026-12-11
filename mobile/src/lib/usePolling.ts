import { useEffect, useRef } from "react";

/** Calls `fn` every `ms` while `active` is true. Always uses the latest `fn`. */
export function usePolling(fn: () => void, active: boolean, ms = 3000) {
  const latest = useRef(fn);
  useEffect(() => {
    latest.current = fn;
  }, [fn]);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => latest.current(), ms);
    return () => clearInterval(id);
  }, [active, ms]);
}
