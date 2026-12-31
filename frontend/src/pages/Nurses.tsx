import { useState } from "react";
import { api } from "../api";
import type { Nurse, VisitRow } from "../types";
import { CenterPick, Dates, Head, Loading, Note, Stats, Table, useLoad } from "../ui";
import { stamp, today } from "../util";
import { recordColumns } from "./Records";
import { ManagedRecord } from "./Sheet";

export default function Nurses() {
  const [center, setCenter] = useState<string | null>(null), [r, setR] = useState([today().slice(0, 8) + "01", today()]);
  const [who, setWho] = useState<string | null>(null), [open, setOpen] = useState<string | null>(null);
  const load = useLoad(() => Promise.all([api<Nurse[]>("/nurses", { query: { institution_id: center } }), api<VisitRow[]>("/visits", { query: { institution_id: center, date_from: r[0], date_to: r[1] } })]), [center, r]);
  const [all, records] = load.data ?? [[], []];
  const of = (id: string) => records.filter((x) => x.nurse_id === id);
  const nurses = all.filter((n) => n.role !== "center_head" || of(n.id).length);   // 센터장은 직접 쓴 기록지가 있을 때만
  const nurse = nurses.find((n) => n.id === who);
  return (
    <main><Head eyebrow="기록지 관리" title="간호사별 관리" desc="간호사별 작성 현황을 보고, 간호사를 골라 기록지를 확인합니다." />
      <div className="grid"><CenterPick value={center} onChange={(c) => { setCenter(c); setWho(null); setOpen(null); }} /><Dates from={r[0]} to={r[1]} set={(a, b) => setR([a, b])} /></div>
      <Stats items={[["간호사", `${nurses.length}명`, "조회한 센터"], ["기간 내 기록지", `${records.length}건`, `${r[0]} ~ ${r[1]}`], ["발송완료", `${records.filter((x) => x.status === "sent").length}건`, "메일 발송"], ["미확인", `${records.filter((x) => !x.admin_reviewed).length}건`, "확인이 필요한 기록지"]]} />
      <Loading {...load} />
      {load.data && (nurses.length ? <Table rows={nurses} action="기록지 보기" picked={who} onPick={(n) => { setWho(n.id); setOpen(null); }} columns={[
        { name: "간호사", cell: (n) => n.name }, { name: "기록지", cell: (n) => of(n.id).length, num: true }, { name: "발송완료", cell: (n) => of(n.id).filter((x) => x.status === "sent").length, num: true },
        { name: "작성중", cell: (n) => of(n.id).filter((x) => x.status === "draft").length, num: true }, { name: "미확인", cell: (n) => of(n.id).filter((x) => !x.admin_reviewed).length, num: true },
        { name: "총 방문시간", cell: (n) => `${of(n.id).reduce((m, x) => m + (x.total_minutes ?? 0), 0)}분`, num: true },
        { name: "평균 AI 일치율", cell: (n) => { const c = of(n.id).flatMap((x) => x.ai_confidence ?? []); return c.length ? `${Math.round(c.reduce((a, b) => a + b) / c.length)}%` : "-"; }, num: true },
        { name: "최근 방문일", cell: (n) => of(n.id)[0]?.visit_date ?? "-", num: true }, { name: "계정", cell: (n) => (n.is_active ? "사용중" : "중지") },
      ]} /> : <Note>등록된 간호사가 없습니다. 시스템관리자에게 계정 발급을 요청하세요.</Note>)}
      {nurse && <><h2 className="section">{nurse.name} 님의 기록지</h2><p className="muted">아이디 {nurse.login_id ?? "없음"} · 이메일 {nurse.email ?? "-"} · 최근 로그인 {stamp(nurse.last_login_at)}</p>
        {of(nurse.id).length ? <Table rows={of(nurse.id)} columns={recordColumns.filter((c) => c.name !== "간호사")} onPick={(x) => setOpen(x.id)} picked={open} /> : <Note>이 기간에 작성한 기록지가 없습니다.</Note>}</>}
      {open && <ManagedRecord id={open} onChanged={load.reload} />}</main>
  );
}
