import { useState } from "react";
import { api } from "../api";
import { STATUS, type Nurse, type Status, type VisitRow } from "../types";
import { CenterPick, Dates, Head, Loading, Note, Pill, Select, Stats, Table, Text, useLoad, type Column } from "../ui";
import { addDays, today } from "../util";
import { ManagedRecord } from "./Sheet";

export const recordColumns: Column<VisitRow>[] = [
  { name: "방문일", cell: (r) => r.visit_date, num: true }, { name: "대상자", cell: (r) => r.recipient_name }, { name: "간호사", cell: (r) => r.nurse_name },
  { name: "방문시간", cell: (r) => (r.total_minutes ? `${r.total_minutes}분` : "-"), num: true },
  { name: "상태", cell: (r) => <Pill kind={r.status === "sent" ? "good" : r.status === "draft" ? "warn" : ""}>{STATUS[r.status]}</Pill> },
  { name: "AI 일치율", cell: (r) => (r.ai_confidence === null ? "-" : `${Math.round(r.ai_confidence)}%`), num: true },
  { name: "센터 확인", cell: (r) => (r.admin_reviewed ? "확인완료" : "미확인") }, { name: "코멘트", cell: (r) => (r.admin_comment ? "있음" : "-") },
];

export default function Records() {
  const [center, setCenter] = useState<string | null>(null), [r, setR] = useState([addDays(today(), -30), today()]);
  const [nurse, setNurse] = useState<string | null>(null), [status, setStatus] = useState<Status | null>(null), [checked, setChecked] = useState<string | null>(null), [name, setName] = useState(""), [open, setOpen] = useState<string | null>(null);
  const nurses = useLoad(() => api<Nurse[]>("/nurses", { query: { institution_id: center } }), [center]);
  const load = useLoad(() => api<VisitRow[]>("/visits", { query: { institution_id: center, nurse_id: nurse, status, date_from: r[0], date_to: r[1] } }), [center, nurse, status, r]);
  const rows = (load.data ?? []).filter((x) => (checked === null || x.admin_reviewed === (checked === "yes")) && x.recipient_name.includes(name.trim()));
  return (
    <main><Head eyebrow="기록지 관리" title="기록지 확인" desc="간호사가 작성한 기록지를 확인하고 코멘트를 남깁니다." />
      <div className="grid"><CenterPick value={center} onChange={(c) => { setCenter(c); setNurse(null); setOpen(null); }} /><Dates from={r[0]} to={r[1]} set={(a, b) => setR([a, b])} />
        <Select label="간호사" value={nurse} onChange={setNurse} options={[[null, "전체 간호사"], ...(nurses.data ?? []).map((n) => [n.id, n.name] as [string, string])]} />
        <Select label="작성 상태" value={status} onChange={setStatus} options={[[null, "전체"], ...(Object.entries(STATUS) as [Status, string][])]} /><Select label="센터 확인" value={checked} onChange={setChecked} options={[[null, "전체"], ["no", "미확인"], ["yes", "확인완료"]]} />
        <Text label="대상자 이름" value={name} onChange={setName} placeholder="이름 일부" /></div>
      <Stats items={[["조회된 기록지", `${rows.length}건`, `${r[0]} ~ ${r[1]}`], ["발송완료", `${rows.filter((x) => x.status === "sent").length}건`, "메일 발송"], ["작성중", `${rows.filter((x) => x.status === "draft").length}건`, "서명·발송 전"], ["미확인", `${rows.filter((x) => !x.admin_reviewed).length}건`, "확인이 필요한 기록지"]]} />
      <Loading {...load} />{load.data && (rows.length ? <Table rows={rows} columns={recordColumns} onPick={(x) => setOpen(x.id)} picked={open} /> : <Note>조건에 맞는 기록지가 없습니다. 기간이나 조건을 바꿔보세요.</Note>)}
      {open && <ManagedRecord id={open} onChanged={load.reload} />}</main>
  );
}
