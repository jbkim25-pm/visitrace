import { useState } from "react";
import { api, type Center } from "../api";
import { Err, Text, useAction } from "../ui";

export function CenterForm({ center, onSaved }: { center?: Center; onSaved(c: Center): void }) {
  const [f, setF] = useState({ name: center?.name ?? "", institution_code: center?.institution_code ?? "", address: center?.address ?? "", phone: center?.phone ?? "", manager_name: center?.manager_name ?? "", manager_email: center?.manager_email ?? "" });
  const set = (k: keyof typeof f) => (v: string) => setF((x) => ({ ...x, [k]: v })), { busy, error, run } = useAction();
  return <form className="stack" onSubmit={(e) => { e.preventDefault(); void run(async () => onSaved(await api<Center>(center ? `/institutions/${center.id}` : "/institutions", { method: center ? "PATCH" : "POST", json: f }))); }}>
    <div className="grid"><Text label="센터(기관)명" required value={f.name} onChange={set("name")} /><Text label="장기요양기관기호" value={f.institution_code} onChange={set("institution_code")} /><Text wide label="주소" value={f.address} onChange={set("address")} /><Text label="센터 전화번호" type="tel" value={f.phone} onChange={set("phone")} /><Text label="관리책임자 이름" value={f.manager_name} onChange={set("manager_name")} /><Text wide label="기록지 수신 이메일" type="email" value={f.manager_email} onChange={set("manager_email")} hint="간호사가 메일 발송을 누르면 이 주소로 기록지 PDF가 갑니다." /></div>
    <button className="btn primary" disabled={busy}>{center ? "센터 정보 저장" : "새 센터 등록"}</button><Err>{error}</Err></form>;
}
