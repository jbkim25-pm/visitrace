import { useState } from "react";
import { api } from "../api";
import { KIND, REQUEST, ROLES, type VoiceRequest } from "../types";
import { Err, Head, Loading, Note, Table, toast, useAction, useLoad } from "../ui";
import { stamp } from "../util";
import { Listen, Transcript } from "./Transcript";

const who = (r: VoiceRequest) => `${r.requester_name} (${ROLES[r.requester_role as keyof typeof ROLES] ?? "-"})`;
export default function VoiceRequests() {
  const load = useLoad(() => api<VoiceRequest[]>("/voice/requests"), []), { busy, error, run } = useAction(), [open, setOpen] = useState<string | null>(null);
  const pending = (load.data ?? []).filter((r) => r.status === "pending"), done = (load.data ?? []).filter((r) => r.status !== "pending"), again = done.find((r) => r.id === open);
  const decide = (r: VoiceRequest, approve: boolean) => run(async () => { await api(`/voice/requests/${r.id}/decide`, { json: { approve } }); toast(approve ? "처리 완료로 바꿨습니다." : "반려했습니다."); await load.reload(); });
  return (
    <main><Head eyebrow="음성 블랙박스" title="다운로드·변환 신청 관리" desc="파일이나 녹취록을 받아 신청자에게 전달한 뒤 '처리 완료'를 누르세요." />
      <Loading {...load} /><Err>{error}</Err>{load.data && <h2 className="section">처리할 신청 {pending.length}건</h2>}
      {pending.map((r) => <section className="card stack" key={r.id}><h2>[{KIND[r.kind]}] {r.file_name}</h2><p className="muted">{r.institution_name} · {who(r)} · {stamp(r.created_at)} 신청</p>
        {r.kind === "download" ? <Listen id={r.drive_file_id} name={r.file_name} canSave /> : <Transcript id={r.drive_file_id} />}
        <div className="row"><button className="btn primary" disabled={busy} onClick={() => decide(r, true)}>처리 완료</button><button className="btn" disabled={busy} onClick={() => decide(r, false)}>반려</button></div></section>)}
      {load.data && !pending.length && <Note>처리할 신청이 없습니다.</Note>}
      {done.length > 0 && <><h2 className="section">처리 내역</h2><Table rows={done} picked={open} action="다시 받기" onPick={(r) => setOpen(r.id)} columns={[{ name: "신청일", cell: (r) => stamp(r.created_at), num: true }, { name: "종류", cell: (r) => KIND[r.kind] }, { name: "결과", cell: (r) => REQUEST[r.status] }, { name: "신청자", cell: who }, { name: "센터", cell: (r) => r.institution_name }, { name: "처리자", cell: (r) => r.decided_name }, { name: "파일명", cell: (r) => r.file_name }]} /></>}
      {again && <section className="card stack" key={again.id}><h2>{again.file_name}</h2><Listen id={again.drive_file_id} name={again.file_name} canSave /><Transcript id={again.drive_file_id} /></section>}</main>
  );
}
