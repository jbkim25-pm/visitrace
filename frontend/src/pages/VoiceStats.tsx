import { useState } from "react";
import { api } from "../api";
import type { VoiceRow } from "../types";
import { CenterPick, Dates, Head, Loading, Note, Select, Stats, Table, useLoad } from "../ui";
import { addDays, clock, stamp, today } from "../util";

const VIEWS = { all: ["institution_id", "nurse_id", "date"], center: ["institution_id"], nurse: ["institution_id", "nurse_id"], date: ["date"] } as const;
type View = keyof typeof VIEWS;

export default function VoiceStats() {
  const [center, setCenter] = useState<string | null>(null), [r, setR] = useState([addDays(today(), -6), today()]), [view, setView] = useState<View>("all"), [open, setOpen] = useState<string | null>(null);
  const load = useLoad(() => api<VoiceRow[]>("/voice", { query: { date_from: r[0], date_to: r[1], institution_id: center } }), [r, center]);
  const rows = load.data ?? [], keys = VIEWS[view], id = (x: VoiceRow) => keys.map((k) => x[k]).join("|");
  const groups = [...Map.groupBy(rows, id)].map(([key, list]) => ({ id: key, list, first: list[0] })).sort((a, b) => ((keys as readonly string[]).includes("date") ? b.first.date.localeCompare(a.first.date) : b.list.length - a.list.length));
  const NAME = { institution_id: ["센터", (x: VoiceRow) => x.institution_name], nurse_id: ["간호사", (x: VoiceRow) => x.nurse_name], date: ["날짜", (x: VoiceRow) => x.date] } as const, picked = groups.find((g) => g.id === open);
  return (
    <main><Head eyebrow="음성 블랙박스" title="블랙박스 대시보드" desc="센터·간호사·날짜별 녹음 수를 봅니다." />
      <div className="grid"><CenterPick value={center} onChange={setCenter} /><Dates from={r[0]} to={r[1]} set={(a, b) => setR([a, b])} /><Select label="집계 기준" value={view} onChange={(v) => { setView(v); setOpen(null); }} options={[["all", "센터·간호사·날짜"], ["center", "센터별"], ["nurse", "간호사별"], ["date", "날짜별"]]} /></div>
      <Stats items={[["녹음 파일", `${rows.length}건`, `${r[0]} ~ ${r[1]}`], ["오늘 녹음", `${rows.filter((x) => x.date === today()).length}건`, today()], ["센터", `${new Set(rows.map((x) => x.institution_id)).size}곳`, "녹음이 있는 센터"], ["간호사", `${new Set(rows.map((x) => x.nurse_id)).size}명`, "녹음한 간호사"]]} />
      <Loading {...load} />{load.data && !rows.length && <Note>이 기간에 저장된 녹음이 없습니다.</Note>}
      {rows.length > 0 && <Table rows={groups} action="목록 보기" picked={open} onPick={(g) => setOpen(g.id)} columns={[...keys.map((k) => ({ name: NAME[k][0], cell: (g: (typeof groups)[0]) => NAME[k][1](g.first) })), { name: "녹음 수", cell: (g) => `${g.list.length}건`, num: true }]} />}
      {picked && <><h2 className="section">녹음 {picked.list.length}건</h2><Table rows={picked.list} columns={[{ name: "녹음 시각", cell: (x) => stamp(x.recorded_at), num: true }, { name: "간호사", cell: (x) => x.nurse_name }, { name: "환자", cell: (x) => x.recipient_name }, { name: "길이", cell: (x) => clock(x.duration), num: true }]} /></>}</main>
  );
}
