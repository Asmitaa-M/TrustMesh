"use client";
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, Obj } from "./api";
import { useAuth } from "./auth";
import { useFeedback } from "@/components/ui";

export function useGet<T = Obj>(path: string | null, refetchMs?: number) {
  const { user } = useAuth();
  return useQuery<T>({ queryKey: [path], queryFn: () => api<T>(path as string), enabled: !!user && path !== null, refetchInterval: refetchMs });
}

/** Runs an async action, toasts success/failure with the server's message, and refreshes all cached data. */
export function useAct() {
  const { toast } = useFeedback();
  const qc = useQueryClient();
  return async <T,>(fn: () => Promise<T>, okMsg?: string): Promise<T | undefined> => {
    try { const r = await fn(); if (okMsg) toast("ok", okMsg); await qc.invalidateQueries(); return r; }
    catch (e) { toast("bad", (e as Error).message); return undefined; }
  };
}

export function useNow(ms = 1000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), ms); return () => clearInterval(t); }, [ms]);
  return now;
}
