import { useState } from "react";
import { api, type Me } from "../api";
import { useSession } from "../session";
import { ROLES } from "../types";
import { Err, Head, Note, Text, toast, useAction } from "../ui";
import { CenterForm } from "./CenterForm";

export default function MyAccount() {
  const { user, institution, refresh } = useSession(), forced = user.must_change_password;
  const [pw, setPw] = useState({ current: "", new: "", again: "" }), [p, setP] = useState({ name: user.name, phone: user.phone ?? "", email: user.email ?? "", license_no: user.license_no ?? "" });
  const change = useAction(), save = useAction();
  return (
    <main className="narrow"><Head eyebrow="설정" title="내 정보" desc="비밀번호와 연락처를 바꿉니다." />
      {forced && <Note kind="warn">처음 로그인하셨습니다. 발급받은 초기 비밀번호를 새 비밀번호로 바꿔야 다른 메뉴를 쓸 수 있습니다.</Note>}
      <form className="card stack" onSubmit={(e) => { e.preventDefault(); void change.run(async () => { if (pw.new !== pw.again) throw new Error("새 비밀번호 확인이 일치하지 않습니다."); await api("/auth/password", { json: { current: pw.current, new: pw.new } }); setPw({ current: "", new: "", again: "" }); toast("비밀번호를 바꿨습니다. 다른 기기에서는 로그아웃됩니다."); await refresh(); }); }}>
        <h2>비밀번호 변경</h2><Text label="현재 비밀번호" type="password" autoComplete="current-password" required value={pw.current} onChange={(v) => setPw({ ...pw, current: v })} />
        <div className="grid"><Text label="새 비밀번호" type="password" autoComplete="new-password" required hint="8자 이상, 영문과 숫자 포함" value={pw.new} onChange={(v) => setPw({ ...pw, new: v })} /><Text label="새 비밀번호 확인" type="password" autoComplete="new-password" required value={pw.again} onChange={(v) => setPw({ ...pw, again: v })} /></div>
        <button className="btn primary" disabled={change.busy}>비밀번호 변경</button><Err>{change.error}</Err></form>
      {!forced && <form className="card stack" onSubmit={(e) => { e.preventDefault(); void save.run(async () => { await refresh(await api<Me>("/me", { method: "PATCH", json: p })); toast("내 정보를 저장했습니다."); }); }}>
        <h2>내 정보</h2><p className="muted">아이디 {user.login_id} · {ROLES[user.role]}</p>
        <div className="grid"><Text label="이름" required value={p.name} onChange={(v) => setP({ ...p, name: v })} /><Text label="전화번호" type="tel" value={p.phone} onChange={(v) => setP({ ...p, phone: v })} /><Text label="이메일" type="email" value={p.email} onChange={(v) => setP({ ...p, email: v })} />{user.role !== "sysadmin" && <Text label="간호사 면허번호" value={p.license_no} onChange={(v) => setP({ ...p, license_no: v })} />}</div>
        <button className="btn primary" disabled={save.busy}>내 정보 저장</button><Err>{save.error}</Err></form>}
      {!forced && user.role === "center_head" && institution && <section className="card stack"><h2>센터 정보</h2><CenterForm center={institution} onSaved={() => { toast("센터 정보를 저장했습니다."); void refresh(); }} /></section>}</main>
  );
}
