"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { BrowserProvider, Wallet } from "ethers";
import { api, ApiError, Obj, setToken, setUnauthorizedHandler } from "./api";

type User = { id: string; wallet_address: string; did: string; display_name: string; role: string };
type Ctx = {
  user: User | null; ready: boolean; busy: boolean; error: string | null;
  signInMetaMask: () => Promise<void>; signInDemo: (index: number) => Promise<void>; signOut: () => void; refresh: () => Promise<void>;
  mode: "metamask" | "demo" | null;
};
const AuthCtx = createContext<Ctx>(null as unknown as Ctx);
export const useAuth = () => useContext(AuthCtx);
const KEY = "trustmesh.session";

declare global { interface Window { ethereum?: { request: (a: { method: string; params?: unknown[] }) => Promise<unknown> } } }

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [mode, setMode] = useState<Ctx["mode"]>(null);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const signOut = useCallback(() => { setToken(null); setUser(null); setMode(null); sessionStorage.removeItem(KEY); }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => { signOut(); setError("Your session expired. Sign in again."); });
    const raw = sessionStorage.getItem(KEY);
    if (!raw) { setReady(true); return; }
    const s = JSON.parse(raw) as { token: string; mode: Ctx["mode"] };
    setToken(s.token);
    api<User>("/me").then((u) => { setUser(u); setMode(s.mode); }).catch(() => signOut()).finally(() => setReady(true));
    return () => setUnauthorizedHandler(null);
  }, [signOut]);

  const finish = useCallback(async (address: string, sign: (m: string) => Promise<string>, m: "metamask" | "demo") => {
    const ch = await api<Obj>("/auth/nonce", { body: { address }, auth: false });
    const signature = await sign(ch.message);
    const res = await api<Obj>("/auth/verify", { body: { address, signature }, auth: false });
    setToken(res.token); setUser(res.user); setMode(m);
    sessionStorage.setItem(KEY, JSON.stringify({ token: res.token, mode: m }));
  }, []);

  const run = useCallback(async (fn: () => Promise<void>) => {
    setBusy(true); setError(null);
    try { await fn(); } catch (e) {
      const err = e as { code?: number | string; message?: string };
      if (err.code === 4001 || err.code === "ACTION_REJECTED") setError("You cancelled the signature request in your wallet. Nothing was signed.");
      else setError(e instanceof ApiError ? e.message : err.message ?? "Sign-in failed");
    } finally { setBusy(false); }
  }, []);

  const signInMetaMask = useCallback(() => run(async () => {
    if (!window.ethereum) throw new Error("MetaMask was not found in this browser. Install it, or use a demo wallet below.");
    const provider = new BrowserProvider(window.ethereum);
    await provider.send("eth_requestAccounts", []);
    const signer = await provider.getSigner();
    await finish(await signer.getAddress(), (m) => signer.signMessage(m), "metamask");
  }), [run, finish]);

  const signInDemo = useCallback((index: number) => run(async () => {
    const d = await api<Obj>("/demo/wallets", { auth: false });
    const w = d.wallets[index];
    const wallet = new Wallet(w.private_key);
    await finish(wallet.address, (m) => wallet.signMessage(m), "demo");
  }), [run, finish]);

  const refresh = useCallback(async () => { setUser(await api<User>("/me")); }, []);
  const value = useMemo(() => ({ user, ready, busy, error, signInMetaMask, signInDemo, signOut, refresh, mode }), [user, ready, busy, error, signInMetaMask, signInDemo, signOut, refresh, mode]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}
