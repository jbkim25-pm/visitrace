import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, apiBlob } from "../api";
import { saveFile } from "../files";
import { STATUS, type CareItem, type VisitDetail, type VisitForm } from "../types";
import { Check, Err, Field, Head, Loading, Modal, Note, Num, Text, toast, useAction, useLoad } from "../ui";
import { RecipientForm } from "./RecipientForm";

const FIELDS = ["bp_systolic", "bp_diastolic", "pulse", "respiration", "temperature", "health_management", "nursing_management", "special_notes",
  "nurse_signed", "recipient_signed", "recipient_signed_by", "recipient_sign_note", "file_name"] as const;
const sum = (items: CareItem[]) => items.reduce((n, i) => n + (i.checked ? i.minutes ?? 0 : 0), 0);

export default function Review() {
  const { id } = useParams();
  const load = useLoad(() => api<VisitDetail>(`/visits/${id}`), [id]);
  if (!load.data) return <main className="narrow"><Loading {...load} /></main>;
  if (!load.data.editable) return <main className="narrow"><Note kind="warn">기록지는 작성한 간호사 본인만 수정하고 발송할 수 있습니다.</Note></main>;
  return <Editor key={load.data.visit.id} detail={load.data} reload={load.reload} />;
}

function Items({ title, items, onChange }: { title: string; items: CareItem[]; onChange(v: CareItem[]): void }) {
  const set = (i: number, patch: Partial<CareItem>) => onChange(items.map((x, n) => (n === i ? { ...x, ...patch } : x)));
  return (
    <section className="stack"><h2 className="section">{title}</h2>
      {items.map((it, i) => (
        <details key={it.item} open={it.checked || undefined} className={it.checked ? "on" : ""}><summary>{it.item}{it.checked && ` · 수행함${it.minutes ? ` ${it.minutes}분` : ""}`}</summary><div>
          <Check label="수행함" checked={it.checked} onChange={(checked) => set(i, { checked })} />
          <Num label="소요 시간(분)" max={300} value={it.minutes} onChange={(minutes) => set(i, { minutes })} />
          <Field label="세부 내용"><textarea value={it.detail ?? ""} onChange={(e) => set(i, { detail: e.target.value })} /></Field>
        </div></details>
      ))}
    </section>
  );
}

function Editor({ detail, reload }: { detail: VisitDetail; reload(): Promise<void> }) {
  const { visit, recipient, nurse } = detail;
  const [f, setF] = useState<VisitForm>(() => ({
    ...(Object.fromEntries(FIELDS.map((k) => [k, visit[k]])) as unknown as VisitForm),
    recipient_signed_by: visit.recipient_signed_by ?? recipient.name, file_name: visit.file_name ?? detail.default_file_name,
  }));
  const [terms, setTerms] = useState(detail.uncertain), [edit, setEdit] = useState(false), [ask, setAsk] = useState(false), [dirty, setDirty] = useState(false);
  const send = useAction(), save = useAction(), pdf = useAction();
  const set = <K extends keyof VisitForm>(k: K) => (v: VisitForm[K]) => { setDirty(true); setF((x) => ({ ...x, [k]: v })); };
  useEffect(() => {
    const stop = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault(); };
    window.addEventListener("beforeunload", stop); return () => window.removeEventListener("beforeunload", stop);
  }, [dirty]);
  const url = `/visits/${visit.id}`, items = sum(f.health_management) + sum(f.nursing_management), total = visit.total_minutes ?? 0;
  const unsigned = !f.nurse_signed || (!f.recipient_signed && !f.recipient_sign_note);

  const apply = (term: string, choice: string) => {
    const notes = f.special_notes ?? "";
    set("special_notes")(notes.includes(term) ? notes.replaceAll(term, choice) : `${notes}\n[정정] '${term}' → '${choice}'`.trim());
    setTerms((t) => t.filter((x) => x.term !== term));
  };
  return (
    <main className="narrow">
      <Head eyebrow="2단계 · 기록지 검토·발송" title={`${recipient.name} 어르신 기록지`} desc={`${visit.visit_date} ${(visit.start_time ?? "").slice(0, 5)}~${(visit.end_time ?? "").slice(0, 5)} · 담당 ${nurse.name} · ${STATUS[visit.status]}`} />
      {visit.admin_comment && <Note><b>센터 코멘트</b><p className="pre">{visit.admin_comment}</p></Note>}
      <Note><b>법정 책임 고지</b><br />AI는 음성 내용을 바탕으로 초안만 작성합니다. 최종 임상 검토, 항목 수정과 서명은 면허를 보유한 담당 간호사가 직접 확인하고 완료해야 합니다.</Note>
      <div className="row"><span className="muted">장기요양번호 {recipient.ltci_number ?? "-"} · {recipient.ltci_grade ?? "등급 없음"}</span><button className="btn small" onClick={() => setEdit(true)}>대상자·지시서 정보 수정</button></div>
      {total > 0 && items === total ? <Note kind="good">항목 합계 {items}분이 총 방문시간과 일치합니다.</Note>
        : <Note kind="warn">{total ? `항목 합계(${items}분)와 총 방문시간(${total}분)이 다릅니다. 소요 시간을 확인해주세요.` : "총 방문시간이 입력되지 않았습니다."}</Note>}

      <section className="stack"><h2 className="section">1. 활력징후</h2>
        <div className="grid"><Num label="혈압(수축)" max={300} value={f.bp_systolic} onChange={set("bp_systolic")} /><Num label="혈압(이완)" max={200} value={f.bp_diastolic} onChange={set("bp_diastolic")} /><Num label="맥박(회/분)" max={250} value={f.pulse} onChange={set("pulse")} /><Num label="체온(℃)" max={45} step={0.1} value={f.temperature} onChange={set("temperature")} /><Num label="호흡(회/분)" max={100} value={f.respiration} onChange={set("respiration")} /></div>
        {visit.ai_confidence !== null && <p className="muted">AI 일치율(전체 추정) {Math.round(visit.ai_confidence)}%</p>}
        {visit.raw_transcript && <details><summary>구술 원문 보기</summary><div className="pre">{visit.raw_transcript}</div></details>}
      </section>
      <Items title="2. 건강관리" items={f.health_management} onChange={set("health_management")} />
      <Items title="3. 간호관리" items={f.nursing_management} onChange={set("nursing_management")} />

      <section className="stack"><h2 className="section">4. 특이사항</h2>
        <textarea aria-label="특이사항" rows={5} value={f.special_notes ?? ""} onChange={(e) => set("special_notes")(e.target.value)} />
        {terms.length > 0 && <Note kind="warn"><b>정확히 알아듣지 못한 말이 있습니다</b>
          {terms.map((t) => <div key={t.term} className="row" style={{ marginTop: 8 }}><span>"{t.term}"</span>{t.candidates.map((c) => <button key={c} className="btn small" onClick={() => apply(t.term, c)}>{c}</button>)}{!t.candidates.length && <span>위 내용을 직접 고쳐주세요.</span>}</div>)}</Note>}
      </section>

      <section className="card stack"><h2>5. 확인과 서명</h2>
        <Check label="담당 간호사 서명 완료" checked={f.nurse_signed} onChange={set("nurse_signed")} />
        <Check label="수급자 또는 보호자 서명 완료" checked={f.recipient_signed} onChange={set("recipient_signed")} />
        <Text label="수급자 또는 보호자 성명" maxLength={30} value={f.recipient_signed_by} onChange={set("recipient_signed_by")} hint="보호자가 서명하면 보호자 성명으로 바꿔주세요. 예: 박보호(배우자)" />
        {!f.recipient_signed && <Text label="대리 서명 사유 등 (해당할 때)" maxLength={500} value={f.recipient_sign_note} onChange={set("recipient_sign_note")} />}
      </section>

      <section className="card stack"><h2>센터에 알림 메일 발송</h2><p className="muted">메일에는 환자 정보와 PDF를 넣지 않고 기록지가 도착했다는 알림만 보냅니다. 센터장은 로그인해서 기록지를 확인합니다.</p>
        <Text label="PDF 파일명(내려받을 때)" maxLength={150} value={f.file_name} onChange={set("file_name")} />
        <Field label="받는 사람(센터 관리자)" hint="개인정보 보호를 위해 주소 일부를 가렸습니다."><input disabled value={detail.send_to || "등록된 이메일이 없습니다"} /></Field>
        {visit.status === "sent" && <Note kind="good">이미 발송한 기록지입니다.</Note>}
        <button className="btn primary full" disabled={!detail.send_to || send.busy || save.busy} onClick={() => setAsk(true)}>{send.busy ? "발송하는 중..." : "알림 메일 발송"}</button><Err>{send.error}</Err>
        <div className="row"><button className="btn" disabled={save.busy || send.busy} onClick={() => save.run(async () => { await api(url, { method: "PUT", json: f }); setDirty(false); toast("저장했습니다."); await reload(); })}>작성 내용 저장</button>
          <button className="btn" disabled={pdf.busy} onClick={() => pdf.run(async () => { const r = await apiBlob(`${url}/pdf`, { json: f }); await saveFile(r.blob, r.name || f.file_name || "기록지.pdf"); })}>PDF 파일 받기</button><Link className="btn" to="/my-records">내 기록지</Link></div>
        <Err>{save.error || pdf.error}</Err><p className="muted">이메일 발송은 국민건강보험공단 제출 절차를 대체하지 않습니다.</p>
      </section>

      {ask && <Modal title="센터에 알릴까요?" onClose={() => setAsk(false)}>
        <p>{detail.send_to} 으로 기록지 도착 알림을 보냅니다. 메일에는 환자 정보가 들어가지 않습니다.</p>
        {unsigned && <Note kind="warn">서명 확인이 끝나지 않았습니다.</Note>}{visit.status === "sent" && <Note kind="warn">이미 발송한 기록지입니다. 다시 보내면 메일이 한 통 더 갑니다.</Note>}
        <div className="row"><button className="btn primary" onClick={() => { setAsk(false); void send.run(async () => {
          const r = await api<{ sent_to: string; warning: string | null }>(`${url}/send`, { json: f }); setDirty(false); toast(r.warning ?? `${r.sent_to} 으로 발송했습니다.`); await reload();
        }); }}>발송</button><button className="btn" onClick={() => setAsk(false)}>취소</button></div>
      </Modal>}
      {edit && <Modal title="대상자·지시서 정보 수정" onClose={() => setEdit(false)}><RecipientForm recipient={recipient} onSaved={async () => { setEdit(false); toast("대상자 정보를 저장했습니다."); await reload(); }} /></Modal>}
    </main>
  );
}
