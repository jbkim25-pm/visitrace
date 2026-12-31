import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { VisitDetail, VisitRow } from "../types";
import { Dates, Head, Loading, Note, Stats, Table, useLoad } from "../ui";
import { addDays, today } from "../util";
import { recordColumns } from "./Records";
import { PdfButton, Sheet } from "./Sheet";

export default function MyRecords() {
  const [r, setR] = useState([addDays(today(), -30), today()]), [open, setOpen] = useState<string | null>(null);
  const load = useLoad(() => api<VisitRow[]>("/visits", { query: { mine: true, date_from: r[0], date_to: r[1] } }), [r]);
  const rows = load.data ?? [];
  return (
    <main><Head eyebrow="방문간호 기록지" title="내 기록지" desc="작성한 기록지의 상태와 센터 확인 결과를 봅니다. 작성중인 기록지는 이어서 쓸 수 있습니다." />
      <div className="grid"><Dates from={r[0]} to={r[1]} set={(a, b) => setR([a, b])} /></div>
      <Stats items={[["작성한 기록지", `${rows.length}건`, "선택한 기간"], ["발송완료", `${rows.filter((x) => x.status === "sent").length}건`, "센터로 메일 발송"], ["작성중", `${rows.filter((x) => x.status === "draft").length}건`, "검토와 서명 필요"], ["센터 확인완료", `${rows.filter((x) => x.admin_reviewed).length}건`, "센터장 확인"]]} />
      <Loading {...load} />{load.data && (rows.length ? <Table rows={rows} columns={recordColumns.filter((c) => c.name !== "간호사")} onPick={(x) => setOpen(x.id)} picked={open} /> : <Note>이 기간에 작성한 기록지가 없습니다.</Note>)}
      {open && <Detail id={open} />}</main>
  );
}
function Detail({ id }: { id: string }) {
  const load = useLoad(() => api<VisitDetail>(`/visits/${id}`), [id]);
  if (!load.data) return <Loading {...load} />;
  return <div className="split"><Sheet d={load.data} /><div className="stack">{load.data.visit.admin_comment && <Note><b>센터 코멘트</b><p className="pre">{load.data.visit.admin_comment}</p></Note>}<Link className="btn primary" to={`/review/${id}`}>검토·메일 발송 열기</Link><PdfButton id={id} /></div></div>;
}
