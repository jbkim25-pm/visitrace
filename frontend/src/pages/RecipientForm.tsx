import { useState } from "react";
import { api } from "../api";
import { GRADES, type Recipient } from "../types";
import { Err, Num, Select, Text, useAction } from "../ui";

const EMPTY = { name: "", birth_date: null, ltci_grade: null, ltci_number: null, doctor_order_hospital: null, doctor_order_issue_date: null,
  doctor_order_valid_until: null, doctor_order_license_no: null, visits_per_week: null } as Omit<Recipient, "id" | "institution_id">;

export function RecipientForm({ recipient, centerId, onSaved }: { recipient?: Recipient; centerId?: string; onSaved(r: Recipient): void }) {
  const [f, setF] = useState(() => Object.fromEntries(Object.keys(EMPTY).map((k) => [k, (recipient as never)?.[k] ?? (EMPTY as never)[k]])) as unknown as typeof EMPTY);
  const set = (k: keyof typeof EMPTY) => (v: string | number | null) => setF((x) => ({ ...x, [k]: v === "" ? null : v }));
  const { busy, error, run } = useAction();
  return (
    <form className="stack" onSubmit={(e) => { e.preventDefault(); void run(async () => onSaved(await api<Recipient>(recipient ? `/recipients/${recipient.id}` : "/recipients",
      { method: recipient ? "PATCH" : "POST", json: { ...f, name: f.name ?? "" }, query: recipient ? {} : { institution_id: centerId } }))); }}>
      <div className="grid">
        <Text label="수급자 성명" required maxLength={50} value={f.name} onChange={set("name")} />
        <Text label="생년월일" type="date" value={f.birth_date} onChange={set("birth_date")} />
        <Select label="장기요양등급" value={f.ltci_grade} onChange={set("ltci_grade")} options={[[null, "선택 안 함"], ...GRADES.map((g) => [g, g] as [string, string])]} />
        <Text label="장기요양인정번호" value={f.ltci_number} onChange={set("ltci_number")} />
        <Text wide label="방문간호지시서 의료기관 명칭" value={f.doctor_order_hospital} onChange={set("doctor_order_hospital")} placeholder="예: 우리동네의원" />
        <Text label="지시서 발급일" type="date" value={f.doctor_order_issue_date} onChange={set("doctor_order_issue_date")} />
        <Text label="지시서 유효기간(까지)" type="date" value={f.doctor_order_valid_until} onChange={set("doctor_order_valid_until")} />
        <Text label="의사면허번호" value={f.doctor_order_license_no} onChange={set("doctor_order_license_no")} />
        <Num label="방문횟수(주 O회)" max={14} value={f.visits_per_week} onChange={set("visits_per_week")} />
      </div>
      {recipient && <p className="muted">고치면 이 대상자의 모든 기록지 PDF에 적용됩니다.</p>}
      <button className="btn primary" disabled={busy}>{recipient ? "대상자 정보 저장" : "대상자 등록"}</button><Err>{error}</Err>
    </form>
  );
}
