import { useState } from "react";
import { api, apiBlob } from "../api";
import { saveFile } from "../files";
import { STATUS, type CareItem, type VisitDetail } from "../types";
import { Check, Err, Field, Loading, Pill, toast, useAction, useLoad } from "../ui";
import { stamp } from "../util";

const v = (x: unknown, unit = "") => (x === null || x === undefined || x === "" || x === 0 ? "-" : `${x}${unit}`);
const Items = ({ items }: { items: CareItem[] }) => {
  const done = items.filter((i) => i.checked);
  return <table><tbody>{done.length ? done.map((i) => <tr key={i.item}><th>{i.item}</th><td className="num">{v(i.minutes, "분")}</td><td>{i.detail}</td></tr>) : <tr><td>수행한 항목 없음</td></tr>}</tbody></table>;
};

export function Sheet({ d }: { d: VisitDetail }) {
  const { visit: r, recipient, nurse } = d;
  return (
    <article className="sheet">
      <div className="sheet-head"><div><span className="muted">장기요양급여 제공기록지 · 방문간호 (별지 제14호)</span><h2>{recipient.name} 어르신 {r.visit_date}</h2></div>
        <div className="row"><Pill kind={r.status === "sent" ? "good" : r.status === "draft" ? "warn" : ""}>{STATUS[r.status]}</Pill>{r.admin_reviewed && <span className="stamp">확인</span>}</div></div>
      <table><tbody>
        <tr><th>담당 간호사</th><td>{nurse.name}</td><th>방문시간</th><td>{(r.start_time ?? "").slice(0, 5)}~{(r.end_time ?? "").slice(0, 5)} ({v(r.total_minutes, "분")})</td></tr>
        <tr><th>등급</th><td>{v(recipient.ltci_grade)}</td><th>AI 일치율</th><td>{v(r.ai_confidence && Math.round(r.ai_confidence), "%")}</td></tr>
        <tr><th>혈압</th><td>{r.bp_systolic && r.bp_diastolic ? `${r.bp_systolic}/${r.bp_diastolic}` : "-"}</td><th>맥박</th><td>{v(r.pulse, "회/분")}</td></tr>
        <tr><th>호흡</th><td>{v(r.respiration, "회/분")}</td><th>체온</th><td>{v(r.temperature, "℃")}</td></tr></tbody></table>
      <h3>건강관리</h3><Items items={r.health_management} /><h3>간호관리</h3><Items items={r.nursing_management} />
      <h3>특이사항</h3><p className="pre">{v(r.special_notes)}</p>
      <h3>서명</h3><table><tbody><tr><th>담당 간호사</th><td>{r.nurse_signed ? "서명 완료" : "미서명"}</td><th>수급자·보호자</th><td>{r.recipient_signed ? `서명 완료 (${r.recipient_signed_by ?? "-"})` : `미서명${r.recipient_sign_note ? `: ${r.recipient_sign_note}` : ""}`}</td></tr></tbody></table>
      {r.raw_transcript && <details><summary>구술 원문 보기</summary><div className="pre">{r.raw_transcript}</div></details>}
    </article>
  );
}
export function PdfButton({ id }: { id: string }) {
  const { busy, error, run } = useAction();
  return <><button className="btn full" disabled={busy} onClick={() => run(async () => { const r = await apiBlob(`/visits/${id}/pdf`); await saveFile(r.blob, r.name || "기록지.pdf"); })}>{busy ? "만드는 중..." : "PDF 파일 받기"}</button><Err>{error}</Err></>;
}

interface Audit { emails: { id: string; status: string; sent_at: string; sent_to: string; error_message: string | null }[]; edits: { id: string; field_name: string; ai_value: string | null; nurse_value: string | null }[] }
const NAMES: Record<string, string> = { bp_systolic: "혈압(수축)", bp_diastolic: "혈압(이완)", pulse: "맥박", respiration: "호흡", temperature: "체온", special_notes: "특이사항" };

/** 센터장·시스템관리자가 기록지 한 건을 보고 확인 처리한다. */
export function ManagedRecord({ id, onChanged }: { id: string; onChanged(): void }) {
  const load = useLoad(() => Promise.all([api<VisitDetail>(`/visits/${id}`), api<Audit>(`/visits/${id}/audit`)]), [id]);
  if (!load.data) return <Loading {...load} />;
  const [d, audit] = load.data;
  return (
    <div className="split"><div className="stack"><Sheet d={d} />
      <details><summary>메일 발송 이력 {audit.emails.length}건</summary><div>{audit.emails.map((e) => <p key={e.id}><Pill kind={e.status === "success" ? "good" : "warn"}>{e.status === "success" ? "성공" : "실패"}</Pill> {stamp(e.sent_at)} · {e.sent_to}</p>)}</div></details>
      <details><summary>AI 초안을 고친 이력 {audit.edits.length}건</summary><div>{audit.edits.map((e) => <p key={e.id}><b>{NAMES[e.field_name] ?? e.field_name}</b> {e.ai_value ?? "없음"} → {e.nurse_value ?? "없음"}</p>)}</div></details></div>
      <div className="stack"><ReviewForm key={d.visit.id} d={d} onSaved={async () => { await load.reload(); onChanged(); }} /><PdfButton id={id} /></div></div>
  );
}
function ReviewForm({ d, onSaved }: { d: VisitDetail; onSaved(): Promise<void> }) {
  const [reviewed, setReviewed] = useState(d.visit.admin_reviewed), [comment, setComment] = useState(d.visit.admin_comment ?? "");
  const { busy, error, run } = useAction();
  return <div className="card stack"><h2>센터 확인</h2><Check label="이 기록지를 확인했습니다" checked={reviewed} onChange={setReviewed} /><Field label="간호사에게 남길 코멘트"><textarea maxLength={2000} value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
    <button className="btn primary" disabled={busy} onClick={() => run(async () => { await api(`/visits/${d.visit.id}/review`, { json: { reviewed, comment } }); toast("확인 내용을 저장했습니다."); await onSaved(); })}>확인 내용 저장</button><Err>{error}</Err></div>;
}
