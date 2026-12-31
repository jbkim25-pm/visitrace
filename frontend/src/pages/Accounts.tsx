import { useState } from "react";
import { api, type Center, type Role, type User } from "../api";
import { useSession } from "../session";
import { ROLES } from "../types";
import { Check, Err, Head, Loading, Modal, Select, Stats, Table, Text, toast, useAction, useLoad } from "../ui";
import { stamp } from "../util";
import { CenterForm } from "./CenterForm";

type Account = User & { is_active: boolean; last_login_at: string | null };
export default function Accounts() {
  const load = useLoad(() => Promise.all([api<Account[]>("/accounts"), api<Center[]>("/institutions")]), []);
  const [edit, setEdit] = useState<Account | "new" | null>(null), [center, setCenter] = useState<Center | "new" | null>(null), [accounts, centers] = load.data ?? [[], []];
  const name = (id: string | null) => centers.find((c) => c.id === id)?.name ?? "-";
  return (
    <main><Head eyebrow="설정" title="계정 관리" desc="센터를 등록하고 계정을 발급합니다. 초기 비밀번호는 사용자에게 따로 전달하세요." />
      <Stats items={[["전체 계정", `${accounts.length}개`, "사용 중지 포함"], ["센터", `${centers.length}곳`, "등록된 센터"], ["첫 로그인 대기", `${accounts.filter((a) => a.must_change_password).length}명`, "초기 비밀번호 미변경"], ["로그인 미설정", `${accounts.filter((a) => !a.login_id).length}명`, "아이디 지정 필요"]]} />
      <div className="row"><button className="btn primary" onClick={() => setEdit("new")}>새 계정 발급</button><button className="btn" onClick={() => setCenter("new")}>새 센터 등록</button></div><Loading {...load} />
      {load.data && <><h2 className="section">계정</h2><Table rows={accounts} action="수정" onPick={setEdit} columns={[{ name: "이름", cell: (a) => a.name }, { name: "구분", cell: (a) => ROLES[a.role] }, { name: "아이디", cell: (a) => a.login_id ?? "(미설정)" }, { name: "센터", cell: (a) => name(a.institution_id) }, { name: "상태", cell: (a) => (!a.is_active ? "중지" : !a.login_id ? "로그인 미설정" : a.must_change_password ? "첫 로그인 대기" : "사용중") }, { name: "최근 로그인", cell: (a) => stamp(a.last_login_at), num: true }]} />
        <h2 className="section">센터</h2><Table rows={centers} action="수정" onPick={setCenter} columns={[{ name: "센터명", cell: (c) => c.name }, { name: "기관기호", cell: (c) => c.institution_code ?? "-" }, { name: "전화번호", cell: (c) => c.phone ?? "-" }, { name: "수신 이메일", cell: (c) => c.manager_email ?? "미등록" }]} /></>}
      {edit && <Modal title={edit === "new" ? "새 계정 발급" : "계정 수정"} onClose={() => setEdit(null)}><Form a={edit === "new" ? null : edit} centers={centers} done={() => { setEdit(null); toast("계정을 저장했습니다."); void load.reload(); }} /></Modal>}
      {center && <Modal title={center === "new" ? "새 센터 등록" : "센터 정보 수정"} onClose={() => setCenter(null)}><CenterForm center={center === "new" ? undefined : center} onSaved={() => { setCenter(null); toast("센터 정보를 저장했습니다."); void load.reload(); }} /></Modal>}</main>
  );
}
function Form({ a, centers, done }: { a: Account | null; centers: Center[]; done(): void }) {
  const { user } = useSession(), self = a?.id === user.id;
  const [f, setF] = useState({ name: a?.name ?? "", role: a?.role ?? ("nurse" as Role), institution_id: a ? a.institution_id : centers.length === 1 ? centers[0].id : null, login_id: a?.login_id ?? "", password: "", phone: a?.phone ?? "", email: a?.email ?? "", license_no: a?.license_no ?? "", is_active: a?.is_active ?? true });
  const set = <K extends keyof typeof f>(k: K) => (v: (typeof f)[K]) => setF((x) => ({ ...x, [k]: v })), [again, setAgain] = useState(""), { busy, error, run } = useAction();
  return <form className="stack" autoComplete="off" onSubmit={(e) => { e.preventDefault(); void run(async () => { if (f.password !== again) throw new Error("비밀번호 확인이 일치하지 않습니다."); await api(a ? `/accounts/${a.id}` : "/accounts", { method: a ? "PATCH" : "POST", json: { ...f, password: f.password || null } }); done(); }); }}>
    <div className="grid"><Text label="이름" required value={f.name} onChange={set("name")} /><Select label="구분" disabled={self} value={f.role} onChange={set("role")} options={Object.entries(ROLES) as [Role, string][]} /><Select label="소속 센터" value={f.institution_id} onChange={set("institution_id")} options={[[null, "(소속 없음 · 시스템관리자)"], ...centers.map((c) => [c.id, c.name] as [string, string])]} />
      <Text label="아이디" autoCapitalize="none" value={f.login_id} onChange={set("login_id")} hint="영문 소문자·숫자 3자 이상" /><Text label={a?.login_id ? "비밀번호 초기화 (바꿀 때만)" : "초기 비밀번호"} type="password" autoComplete="new-password" value={f.password} onChange={set("password")} hint="8자 이상, 영문과 숫자" /><Text label="비밀번호 확인" type="password" autoComplete="new-password" value={again} onChange={setAgain} />
      <Text label="전화번호" type="tel" value={f.phone} onChange={set("phone")} /><Text label="이메일" type="email" value={f.email} onChange={set("email")} /><Text label="간호사 면허번호" value={f.license_no} onChange={set("license_no")} /></div>
    {a && <Check label="로그인 허용 (끄면 바로 로그아웃되고 사용이 중지됩니다)" disabled={self} checked={f.is_active} onChange={set("is_active")} />}<button className="btn primary" disabled={busy}>저장</button><Err>{error}</Err></form>;
}
