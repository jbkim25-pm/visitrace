import { useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import { ALARMS, type Nurse, type Recipient, type Schedule } from "../types";
import { CenterPick, Dates, Err, Field, Head, Loading, Modal, Note, Select, Stats, Text, toast, useAction, useLoad } from "../ui";
import { addDays, hm, shortDay, today, ymd } from "../util";
import { recipientOptions } from "./NewRecord";

const alarmText = (m: number | null) => ALARMS.find(([v]) => v === m)?.[1] ?? "";

export default function Schedules() {
  const { user } = useSession(), isNurse = user.role === "nurse";
  const [center, setCenter] = useState<string | null>(null), [r, setR] = useState([today(), addDays(today(), 13)]), [nurse, setNurse] = useState<string | null>(null);
  const [edit, setEdit] = useState<Schedule | "new" | null>(null);
  const people = useLoad(() => Promise.all([isNurse ? Promise.resolve([]) : api<Nurse[]>("/nurses", { query: { institution_id: center } }), api<Recipient[]>("/recipients", { query: { institution_id: center } })]), [center, isNurse]);
  const load = useLoad(() => api<Schedule[]>("/schedules", { query: { date_from: r[0], date_to: r[1], institution_id: center, nurse_id: nurse } }), [r, center, nurse]);
  const [nurses, recipients] = people.data ?? [[], []], items = load.data ?? [], now = Date.now();
  const days = [...new Set(items.map((s) => ymd(s.start_at)))];
  return (
    <main><Head eyebrow="일정" title="간호일정" desc={isNurse ? "내 방문 일정을 등록하고 알림을 설정합니다." : "센터 간호사들의 방문 일정을 관리합니다."} />
      <div className="grid">{!isNurse && <CenterPick value={center} onChange={(c) => { setCenter(c); setNurse(null); }} />}<Dates from={r[0]} to={r[1]} set={(a, b) => setR([a, b])} />{!isNurse && <Select label="간호사" value={nurse} onChange={setNurse} options={[[null, "전체 간호사"], ...nurses.map((n) => [n.id, n.name] as [string, string])]} />}</div>
      <Stats items={[["오늘 일정", `${items.filter((s) => ymd(s.start_at) === today()).length}건`, shortDay(today())], ["기간 내 일정", `${items.length}건`, `${r[0]} ~ ${r[1]}`], ["남은 일정", `${items.filter((s) => Date.parse(s.start_at) >= now).length}건`, "지금 이후"], ["알림 설정", `${items.filter((s) => s.alarm_minutes !== null).length}건`, "로그인할 때 표시"]]} />
      <div className="row"><button className="btn primary" disabled={!people.data} onClick={() => setEdit("new")}>새 일정 등록</button><span className="muted">일정을 누르면 고치거나 지울 수 있습니다.</span></div>
      <Loading {...load} />{load.data && !items.length && <Note>이 기간에 등록된 일정이 없습니다.</Note>}
      <div className="days">{days.map((d) => <section key={d} className={`day${d === today() ? " today" : ""}`}><h3>{shortDay(d)}{d === today() && " 오늘"}</h3>
        {items.filter((s) => ymd(s.start_at) === d).map((s) => <button key={s.id} className={`ev${Date.parse(s.end_at ?? s.start_at) < now ? " past" : ""}`} onClick={() => setEdit(s)}>
          <span>{hm(s.start_at)}{s.end_at && `~${hm(s.end_at)}`}{s.alarm_minutes !== null && ` · 알림 ${alarmText(s.alarm_minutes)}`}</span><b>{s.title}</b><span>{[isNurse ? null : s.nurse_name, s.recipient_name, s.location].filter(Boolean).join(" · ")}</span></button>)}</section>)}</div>
      {edit && people.data && <Modal title={edit === "new" ? "새 일정 등록" : "일정 수정"} onClose={() => setEdit(null)}><Form s={edit === "new" ? null : edit} nurses={nurses} recipients={recipients} isNurse={isNurse} done={(t) => { setEdit(null); toast(t); void load.reload(); }} /></Modal>}</main>
  );
}
function Form({ s, nurses, recipients, isNurse, done }: { s: Schedule | null; nurses: Nurse[]; recipients: Recipient[]; isNurse: boolean; done(t: string): void }) {
  const [f, setF] = useState({ nurse_id: s?.nurse_id ?? (nurses.find((n) => n.role === "nurse") ?? nurses[0])?.id ?? null, care_recipient_id: s?.care_recipient_id ?? null, title: s?.title ?? "정기 방문", day: s ? ymd(s.start_at) : today(), start_time: s ? hm(s.start_at) : "09:00", end_time: s?.end_at ? hm(s.end_at) : "10:00", location: s?.location ?? "", memo: s?.memo ?? "", alarm_minutes: s ? s.alarm_minutes : 30 });
  const set = <K extends keyof typeof f>(k: K) => (v: (typeof f)[K]) => setF((x) => ({ ...x, [k]: v }));
  const { busy, error, run } = useAction();
  if (!isNurse && !nurses.length) return <Note>일정을 등록할 간호사가 없습니다.</Note>;
  const own = nurses.find((n) => n.id === f.nurse_id)?.institution_id;
  return <form className="stack" onSubmit={(e) => { e.preventDefault(); void run(async () => { await api(s ? `/schedules/${s.id}` : "/schedules", { method: s ? "PATCH" : "POST", json: f }); done("일정을 저장했습니다."); }); }}>
    <div className="grid">{!isNurse && <Select label="담당 간호사" value={f.nurse_id} onChange={(v) => setF((x) => ({ ...x, nurse_id: v, care_recipient_id: null }))} options={nurses.map((n) => [n.id, n.name])} />}
      <Select label="대상자" value={f.care_recipient_id} onChange={set("care_recipient_id")} options={[[null, "(선택 안 함)"], ...recipientOptions(isNurse ? recipients : recipients.filter((r) => r.institution_id === own))]} />
      <Text wide label="일정 제목" required maxLength={100} value={f.title} onChange={set("title")} /><Text label="날짜" type="date" required value={f.day} onChange={set("day")} /><Text label="시작 시간" type="time" required value={f.start_time} onChange={set("start_time")} /><Text label="종료 시간" type="time" required value={f.end_time} onChange={set("end_time")} />
      <Select label="알림" value={f.alarm_minutes} onChange={set("alarm_minutes")} options={ALARMS} /><Text wide label="장소(방문 주소)" value={f.location} onChange={set("location")} /></div>
    <Field label="메모"><textarea value={f.memo} onChange={(e) => set("memo")(e.target.value)} /></Field>
    <div className="row"><button className="btn primary" disabled={busy}>일정 저장</button>{s && <button type="button" className="btn danger" disabled={busy} onClick={() => { if (confirm("이 일정을 삭제할까요? 되돌릴 수 없습니다.")) void run(async () => { await api(`/schedules/${s.id}`, { method: "DELETE" }); done("일정을 삭제했습니다."); }); }}>일정 삭제</button>}</div><Err>{error}</Err></form>;
}
