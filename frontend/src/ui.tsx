import { useCallback, useEffect, useRef, useState, type DependencyList, type InputHTMLAttributes, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { api, message, type Center } from "./api";
import { useSession } from "./session";

const PATHS: Record<string, string> = {
  home: "M3 11l9-8 9 8M5 9.5V21h14V9.5M10 21v-6h4v6",
  mic: "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3zM19 10v2a7 7 0 0 1-14 0v-2M12 19v4M8 23h8",
  review: "M4 4h16v13H9l-5 4zM8 9h8M8 13h5",
  folder: "M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  doc: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M16 13H8M16 17H8",
  users: "M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M23 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8",
  calendar: "M3 6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 10h18M8 2v4M16 2v4",
  wave: "M3 10v4M7 6v12M11 3v18M15 7v10M19 10v4",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16M21 21l-4.3-4.3",
  chart: "M4 20V10M10 20V4M16 20v-7M21 20H2",
  download: "M12 3v12M7 10l5 5 5-5M4 21h16",
  settings: "M4 6h10M18 6h2M4 12h2M10 12h10M4 18h8M16 18h4M16 4v4M8 10v4M14 16v4",
  person: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8",
  menu: "M3 6h18M3 12h18M3 18h18",
  close: "M5 5l14 14M19 5L5 19",
};
export const Icon = ({ name }: { name: string }) => (
  <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>
);

export const Head = ({ eyebrow, title, desc }: { eyebrow: string; title: string; desc?: string }) => (
  <header className="head"><div className="eyebrow">{eyebrow}</div><h1>{title}</h1>{desc && <p>{desc}</p>}</header>
);
export const Stats = ({ items }: { items: [string, string, string][] }) => (
  <div className="stats">{items.map(([label, value, sub]) => <div key={label}><span>{label}</span><b>{value}</b><small>{sub}</small></div>)}</div>
);
export const Note = ({ kind = "", children }: { kind?: "" | "warn" | "good"; children: ReactNode }) => <div className={`note ${kind}`}>{children}</div>;
export const Pill = ({ kind = "", children }: { kind?: "" | "warn" | "good"; children: ReactNode }) => <span className={`pill ${kind}`}>{children}</span>;
export const Err = ({ children }: { children?: ReactNode }) => (children ? <p className="error" role="alert">{children}</p> : null);

export function Field({ label, hint, children, wide }: { label: string; hint?: string; children: ReactNode; wide?: boolean }) {
  return <label className={`field${wide ? " wide" : ""}`}><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;
}
type TextProps = Omit<InputHTMLAttributes<HTMLInputElement>, "onChange" | "value"> & { label: string; hint?: string; wide?: boolean; value: string | null; onChange(v: string): void };
export const Text = ({ label, hint, wide, value, onChange, ...rest }: TextProps) => (
  <Field label={label} hint={hint} wide={wide}><input {...rest} value={value ?? ""} onChange={(e) => onChange(e.target.value)} /></Field>
);
export const Num = ({ label, value, onChange, ...rest }: { label: string; value: number | null; onChange(v: number | null): void; min?: number; max?: number; step?: number }) => (
  <Field label={label}><input type="number" inputMode="decimal" min={0} {...rest} value={value ?? ""} onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))} /></Field>
);
export function Select<T extends string | number | null>({ label, value, options, onChange, disabled }: { label: string; value: T; options: [T, string][]; onChange(v: NoInfer<T>): void; disabled?: boolean }) {
  return (
    <Field label={label}>
      <select disabled={disabled} value={options.findIndex(([v]) => v === value)} onChange={(e) => onChange(options[Number(e.target.value)][0])}>
        {options.map(([v, text], i) => <option key={String(v)} value={i}>{text}</option>)}
      </select>
    </Field>
  );
}
export const Check = ({ label, checked, onChange, disabled }: { label: string; checked: boolean; onChange(v: boolean): void; disabled?: boolean }) => (
  <label className="check"><input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} /><span>{label}</span></label>
);

export function Modal({ title, onClose, children }: { title: string; onClose(): void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return createPortal(
    <dialog ref={ref} className="modal" onCancel={(e) => { e.preventDefault(); onClose(); }}>
      <div className="modal-head"><h2>{title}</h2><button className="icon-btn" aria-label="닫기" onClick={onClose}><Icon name="close" /></button></div>
      {children}
    </dialog>, document.body);
}

/** 화면에 잠깐 보이는 완료 안내 */
let show = (_: string) => {};
export const toast = (text: string) => show(text);
export function Toasts() {
  const [text, setText] = useState("");
  useEffect(() => { show = setText; }, []);
  useEffect(() => { if (text) { const t = setTimeout(() => setText(""), 5000); return () => clearTimeout(t); } }, [text]);
  return <div className="toast" role="status" hidden={!text}>{text}</div>;
}

/** 서버에서 자료를 읽어 온다. deps 가 바뀌면 다시 읽고, 늦게 온 예전 응답은 버린다. */
export function useLoad<T>(load: () => Promise<T>, deps: DependencyList) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true });
  const turn = useRef(0);
  const reload = useCallback(async () => {
    const n = ++turn.current;
    setState((s) => ({ ...s, loading: true, error: undefined }));
    try { const data = await load(); if (n === turn.current) setState({ data, loading: false }); }
    catch (e) { if (n === turn.current) setState((s) => ({ ...s, loading: false, error: message(e) })); }
  }, deps); // eslint-disable-line
  useEffect(() => { void reload(); return () => { turn.current++; }; }, [reload]);
  return { ...state, reload };
}
/** 버튼을 누른 동안 다시 누르지 못하게 하고 오류를 보여준다. */
export function useAction() {
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const run = async (fn: () => Promise<unknown>) => {
    if (busy) return;
    setBusy(true); setError("");
    try { await fn(); } catch (e) { setError(message(e)); } finally { setBusy(false); }
  };
  return { busy, error, run, setError };
}
export const Loading = ({ loading, error }: { loading: boolean; error?: string }) => (error ? <Err>{error}</Err> : loading ? <p className="muted" role="status">불러오는 중...</p> : null);

/** 조회할 센터. 시스템관리자는 고르고, 나머지는 자기 센터로 고정된다. */
export function CenterPick({ value, onChange }: { value: string | null; onChange(id: string | null): void }) {
  const { user, institution } = useSession();
  const { data } = useLoad(() => (user.role === "sysadmin" ? api<Center[]>("/institutions") : Promise.resolve([])), [user.role]);
  if (user.role !== "sysadmin") return <Field label="센터"><input disabled value={institution?.name ?? ""} /></Field>;
  return <Select label="센터" value={value} onChange={onChange} options={[[null, "전체 센터"], ...(data ?? []).map((c) => [c.id, c.name] as [string, string])]} />;
}
export const Dates = ({ from, to, set }: { from: string; to: string; set(from: string, to: string): void }) => <>
  <Text label="시작일" type="date" value={from} onChange={(v) => v && set(v, to)} />
  <Text label="종료일" type="date" value={to} onChange={(v) => v && set(from, v)} />
</>;

export interface Column<T> { name: string; cell(row: T): ReactNode; num?: boolean }
/** 표. 좁은 휴대폰에서는 한 줄이 카드 하나로 바뀐다. */
export function Table<T extends { id: string }>({ rows, columns, onPick, picked, action }: {
  rows: T[]; columns: Column<NoInfer<T>>[]; onPick?(row: NoInfer<T>): void; picked?: string | null; action?: string;
}) {
  return (
    <div className="table"><table>
      <thead><tr>{columns.map((c) => <th key={c.name}>{c.name}</th>)}{onPick && <th><span className="sr">열기</span></th>}</tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={r.id} className={picked === r.id ? "picked" : ""}>
          {columns.map((c) => <td key={c.name} data-label={c.name} className={c.num ? "num" : ""}>{c.cell(r)}</td>)}
          {onPick && <td className="act"><button className="btn small" onClick={() => onPick(r)}>{action ?? "보기"}</button></td>}
        </tr>
      ))}</tbody>
    </table></div>
  );
}
