import { useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import { KIND, REQUEST, type VoiceRow } from "../types";
import { CenterPick, Dates, Err, Head, Loading, Note, Table, Text, toast, useAction, useLoad, type Column } from "../ui";
import { addDays, clock, stamp, today } from "../util";
import { Listen, Transcript } from "./Transcript";

export default function VoiceSearch() {
  const { user } = useSession(), admin = user.role === "sysadmin", head = user.role === "center_head";
  const [center, setCenter] = useState<string | null>(null), [r, setR] = useState([addDays(today(), -6), today()]), [name, setName] = useState("");
  const [open, setOpen] = useState<string | null>(null), [marks, setMarks] = useState<Set<string>>(new Set());
  const load = useLoad(() => { setMarks(new Set()); return api<VoiceRow[]>("/voice", { query: { date_from: r[0], date_to: r[1], institution_id: center } }); }, [r, center]);
  const rows = (load.data ?? []).filter((x) => x.recipient_name.includes(name.trim()) || x.nurse_name.includes(name.trim())), picked = rows.filter((x) => marks.has(x.id)), row = rows.find((x) => x.id === open);
  const { busy, error, run } = useAction();
  const ask = (kind: "download" | "transcript") => run(async () => { const a = await api<{ added: number; skipped: number }>("/voice/requests", { json: { file_ids: picked.map((x) => x.id), kind } }); toast(a.added ? `${KIND[kind]} ${a.added}건을 신청했습니다.${a.skipped ? ` 이미 신청 중인 ${a.skipped}건은 뺐습니다.` : ""}` : "선택한 녹음은 이미 신청 중입니다."); await load.reload(); });
  const columns: Column<VoiceRow>[] = [
    ...(admin ? [] : [{ name: "선택", cell: (x: VoiceRow) => <input type="checkbox" aria-label={`${x.name} 선택`} style={{ width: 20, height: 20 }} checked={marks.has(x.id)} onChange={() => setMarks((m) => { const n = new Set(m); if (!n.delete(x.id)) n.add(x.id); return n; })} /> }]),
    { name: "녹음 시각", cell: (x) => stamp(x.recorded_at), num: true }, ...(admin ? [{ name: "센터", cell: (x: VoiceRow) => x.institution_name }] : []), ...(user.role === "nurse" ? [] : [{ name: "간호사", cell: (x: VoiceRow) => x.nurse_name }]),
    { name: "환자", cell: (x) => x.recipient_name }, { name: "길이", cell: (x) => clock(x.duration), num: true },
    ...(head ? [{ name: "다운로드", cell: (x: VoiceRow) => REQUEST[x.download_request ?? ""] ?? "-" }] : []), ...(admin ? [] : [{ name: "텍스트 변환", cell: (x: VoiceRow) => REQUEST[x.transcript_request ?? ""] ?? "-" }]),
  ];
  return (
    <main><Head eyebrow="음성 블랙박스" title="블랙박스 조회" desc={admin ? "녹음을 찾아 듣거나 내려받습니다." : "녹음을 찾아 듣고, 필요한 파일을 신청합니다."} />
      <div className="grid"><CenterPick value={center} onChange={setCenter} /><Dates from={r[0]} to={r[1]} set={(a, b) => setR([a, b])} /><Text label="환자·간호사 이름" value={name} onChange={setName} placeholder="이름 일부" /></div>
      <Loading {...load} />{load.data && (rows.length ? <Table rows={rows} columns={columns} onPick={(x) => setOpen(x.id)} picked={open} action="열기" /> : <Note>조건에 맞는 녹음이 없습니다.</Note>)}
      {!admin && rows.length > 0 && <div className="row">{head && <button className="btn primary" disabled={!picked.length || busy} onClick={() => ask("download")}>다운로드 신청 ({picked.length}건)</button>}<button className="btn" disabled={!picked.length || busy} onClick={() => ask("transcript")}>텍스트 변환 신청 ({picked.length}건)</button><span className="muted">신청한 파일은 시스템관리자가 전달합니다.</span></div>}<Err>{error}</Err>
      {row && <section className="card stack" key={row.id}><h2>{row.name}</h2><Listen id={row.id} name={row.name} canSave={admin} />{admin && <Transcript id={row.id} />}</section>}</main>
  );
}
