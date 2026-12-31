import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type Me, type Role } from "../api";
import { useAuth } from "../session";
import { ROLES } from "../types";
import { Err, Text, useAction } from "../ui";

export default function Login() {
  const { signIn } = useAuth();
  const [role, setRole] = useState<Role>("nurse"), [id, setId] = useState(""), [pw, setPw] = useState("");
  const { busy, error, run } = useAction();
  return (
    <div className="login">
      <div className="brand">VisiTrace<small>방문간호 기록 코파일럿</small></div>
      <div className="login-main">
        <section className="login-copy">
          <img src="/hero_visit.jpg" alt="어르신 댁을 방문한 방문간호사" />
          <h1>서류 대신, 어르신의 눈을 보는 방문간호 시간</h1>
          <p>방문을 마치고 30초만 말씀하세요. 장기요양급여 제공기록지 초안으로 정리됩니다. 최종 확인과 서명은 간호사가 합니다.</p>
        </section>
        <form onSubmit={(e) => { e.preventDefault(); void run(async () => signIn(await api<Me>("/auth/login", { json: { role, login_id: id, password: pw } }))); }}>
          <h2>로그인</h2>
          <fieldset className="seg"><legend className="sr">로그인 구분</legend>
            {(Object.keys(ROLES) as Role[]).map((r) => <label key={r}><input type="radio" name="role" checked={role === r} onChange={() => setRole(r)} /><span>{ROLES[r]}</span></label>)}
          </fieldset>
          <Text label="아이디" value={id} onChange={setId} autoComplete="username" autoCapitalize="none" required />
          <Text label="비밀번호" type="password" value={pw} onChange={setPw} autoComplete="current-password" required />
          <button className="btn primary full" disabled={busy}>{busy ? "확인하는 중..." : "로그인"}</button>
          <Err>{error}</Err>
          <p className="muted">계정은 시스템관리자가 발급합니다. 비밀번호를 잊으셨다면 시스템관리자에게 초기화를 요청하세요.</p>
        </form>
      </div>
      <p className="muted"><Link to="/privacy">개인정보 처리방침</Link> · <Link to="/terms">이용약관</Link></p>
    </div>
  );
}
