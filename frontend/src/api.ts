import { Capacitor } from "@capacitor/core";

export const IS_APP = Capacitor.isNativePlatform();
const BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ?? "";

export type Role = "nurse" | "center_head" | "sysadmin";
export interface User {
  id: string; name: string; role: Role; login_id: string; email: string | null; phone: string | null;
  license_no: string | null; institution_id: string | null; must_change_password: boolean;
}
export interface Center {
  id: string; name: string; institution_code: string | null; address: string | null; phone: string | null;
  manager_name: string | null; manager_email: string | null;
}
export interface Me { user: User; institution: Center | null; idle_minutes: number; token?: string }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

// 앱의 접속 토큰은 메모리와 세션 저장소에만 둔다. 앱을 완전히 끄면 다시 로그인해야 한다.
const TOKEN = "vt_token";
let token = IS_APP ? sessionStorage.getItem(TOKEN) : null;
export function setToken(value: string | null) {
  token = value;
  if (value) sessionStorage.setItem(TOKEN, value); else sessionStorage.removeItem(TOKEN);
}

let onSignedOut = () => {};
export const whenSignedOut = (fn: () => void) => { onSignedOut = fn; };

type Query = Record<string, string | number | boolean | null | undefined>;
interface Options { method?: string; json?: unknown; body?: Blob; query?: Query }

async function send(path: string, { method, json, body, query }: Options = {}): Promise<Response> {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) if (v !== null && v !== undefined && v !== "") q.set(k, String(v));
  const headers: Record<string, string> = { "X-VisiTrace-Client": IS_APP ? "app" : "web" };
  if (json !== undefined) headers["Content-Type"] = "application/json";
  if (body) headers["Content-Type"] = body.type || "audio/webm";
  if (token) headers.Authorization = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`${BASE}/api${path}${q.size ? `?${q}` : ""}`, {
      method: method ?? (json !== undefined || body ? "POST" : "GET"), headers,
      body: json !== undefined ? JSON.stringify(json) : body,
    });
  } catch {
    throw new ApiError(0, !IS_APP && location.hostname === "localhost"
      ? "PC에서 VisiTrace 프로그램이 꺼져 있습니다. start.cmd 를 다시 실행한 뒤 시도해주세요."
      : "서버에 연결하지 못했습니다. 인터넷 연결을 확인하고 다시 시도해주세요.");
  }
  if (!res.ok) {
    const detail = await res.json().then((d) => d.detail, () => null);
    if (res.status === 401 && path !== "/auth/login" && path !== "/auth/me") onSignedOut();
    throw new ApiError(res.status, typeof detail === "string" ? detail : "처리하지 못했습니다. 잠시 후 다시 시도해주세요.");
  }
  return res;
}

export const api = async <T = unknown>(path: string, options?: Options): Promise<T> => (await send(path, options)).json();
export const apiBlob = async (path: string, options?: Options): Promise<{ blob: Blob; name: string }> => {
  const res = await send(path, options);
  const name = /filename\*=UTF-8''([^;]+)/.exec(res.headers.get("Content-Disposition") ?? "")?.[1];
  return { blob: await res.blob(), name: name ? decodeURIComponent(name) : "" };
};
export const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
