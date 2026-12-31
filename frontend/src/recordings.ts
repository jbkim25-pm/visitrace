// 녹음을 전송할 때까지 이 기기에 암호화(AES-256-GCM)해 둔다. 5초마다 저장하므로 통신이 끊기거나 앱이 꺼져도 남는다.
// 암호화 키는 로그인한 본인에게만 서버가 주고 기기에는 저장하지 않는다. 기기를 잃어버려도 로그인 없이는 풀 수 없다.
import { api } from "./api";

export type Kind = "stt" | "voice";
export interface Recording {
  id: string; userId: string; kind: Kind; recipientId: string | null; institutionId: string | null; mime: string;
  startedAt: number; endedAt: number; durationMs: number; done: boolean;
}
interface Chunk { rec: string; seq: number; iv: Uint8Array<ArrayBuffer>; data: ArrayBuffer }

let key: CryptoKey | null = null;
let owner = "";
let active = 0;
export const isRecording = () => active > 0;
export const markRecording = (on: boolean) => { active += on ? 1 : -1; };

export async function unlock(userId: string) {
  if (key && owner === userId) return;
  const { key: hex } = await api<{ key: string }>("/voice/device-key");
  const raw = Uint8Array.from(hex.match(/../g)!, (b) => parseInt(b, 16));
  key = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt", "decrypt"]);
  owner = userId;
}
export function lock() { key = null; owner = ""; }

let opening: Promise<IDBDatabase> | null = null;
const open = () => (opening ??= new Promise((ok, no) => {
  const r = indexedDB.open("visitrace", 1);
  r.onupgradeneeded = () => {
    r.result.createObjectStore("recordings", { keyPath: "id" });
    r.result.createObjectStore("chunks", { keyPath: ["rec", "seq"] });
  };
  r.onsuccess = () => ok(r.result); r.onerror = () => { opening = null; no(r.error); };
}));
async function tx<T>(stores: string[], mode: IDBTransactionMode, run: (t: IDBTransaction) => IDBRequest<T> | void): Promise<T> {
  const t = (await open()).transaction(stores, mode), req = run(t);
  return new Promise((ok, no) => { t.oncomplete = () => ok(req?.result as T); t.onerror = t.onabort = () => no(t.error); });
}
const range = (id: string) => IDBKeyRange.bound([id, 0], [id, Infinity]);

export const saveMeta = (r: Recording) => tx(["recordings"], "readwrite", (t) => { t.objectStore("recordings").put(r); });
export async function saveChunk(rec: string, seq: number, blob: Blob) {
  if (!key) throw new Error("locked");
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, await blob.arrayBuffer());
  await tx(["chunks"], "readwrite", (t) => { t.objectStore("chunks").put({ rec, seq, iv, data } satisfies Chunk); });
}
export async function list(userId: string, kind: Kind): Promise<Recording[]> {
  const all = await tx<Recording[]>(["recordings"], "readonly", (t) => t.objectStore("recordings").getAll());
  return all.filter((r) => r.userId === userId && r.kind === kind).sort((a, b) => b.startedAt - a.startedAt);
}
export async function read(r: Recording): Promise<Blob> {
  if (!key) throw new Error("녹음을 열 수 없습니다. 다시 로그인해주세요.");
  const chunks = await tx<Chunk[]>(["chunks"], "readonly", (t) => t.objectStore("chunks").getAll(range(r.id)));
  const parts = await Promise.all(chunks.map((c) => crypto.subtle.decrypt({ name: "AES-GCM", iv: c.iv }, key!, c.data)));
  return new Blob(parts, { type: r.mime.split(";")[0] });
}
export const remove = (id: string) => tx(["recordings", "chunks"], "readwrite", (t) => {
  t.objectStore("recordings").delete(id); t.objectStore("chunks").delete(range(id));
});
