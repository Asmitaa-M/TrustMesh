export type Obj = Record<string, any>;

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(status: number, message: string, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;
export const setToken = (t: string | null) => { token = t; };
export const setUnauthorizedHandler = (fn: (() => void) | null) => { onUnauthorized = fn; };

function describe(detail: unknown): { message: string; code?: string } {
  if (typeof detail === "string") return { message: detail };
  if (Array.isArray(detail)) {
    return { message: detail.map((d: Obj) => `${(d.loc ?? []).filter((x: string) => x !== "body").join(".")}: ${d.msg}`).join("; ") };
  }
  if (detail && typeof detail === "object") {
    const d = detail as Obj;
    return { message: d.message ?? JSON.stringify(d), code: d.code };
  }
  return { message: "Request failed" };
}

export async function api<T = Obj>(path: string, opts: { method?: string; body?: unknown; auth?: boolean } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.auth !== false && token) headers["Authorization"] = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api${path}`, { method: opts.method ?? (opts.body !== undefined ? "POST" : "GET"), headers, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined });
  } catch {
    throw new ApiError(0, `Cannot reach the TrustMesh API at ${API_URL}. Is the backend running?`, "NETWORK");
  }
  if (res.status === 401 && opts.auth !== false && token) onUnauthorized?.();
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try { detail = (await res.json()).detail; } catch { /* non-JSON error */ }
    const d = describe(detail);
    throw new ApiError(res.status, d.message, d.code);
  }
  if (res.headers.get("content-type")?.includes("application/json")) return (await res.json()) as T;
  return (await res.text()) as unknown as T;
}

export async function download(path: string, filename: string) {
  const res = await fetch(`${API_URL}/api${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, "Download failed");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  URL.revokeObjectURL(url);
}
