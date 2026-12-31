import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { Player, Recorder, span } from "../Recorder";
import * as store from "../recordings";
import { useSession } from "../session";
import type { Recipient } from "../types";
import { Err, Head, Loading, Modal, Note, Select, Text, toast, useAction, useLoad } from "../ui";
import { age, minutesBetween, today } from "../util";
import { RecipientForm } from "./RecipientForm";

const TAGS = ["활력징후", "드레싱", "투약지도", "비위관", "관장처치"];
// 로그인한 동안 다른 메뉴에 다녀와도 쓰던 구술 내용이 남게 한다(메모리에만 둔다).
const kept = { user: "", text: "", recipient: null as string | null };

export function NeedCenter() { return <Note kind="warn">왼쪽 메뉴의 '방문간호 기록용 센터'에서 기록을 남길 센터를 먼저 골라주세요.</Note>; }
export const recipientOptions = (rows: Recipient[]) => rows.map((r) => [r.id, r.name + (r.birth_date ? ` (${r.birth_date})` : "")] as [string, string]);

export default function NewRecord() {
  const { user, workCenter } = useSession(), go = useNavigate();
  if (kept.user !== user.id) Object.assign(kept, { user: user.id, text: "", recipient: null });
  const people = useLoad(() => (workCenter ? api<Recipient[]>("/recipients", { query: { institution_id: workCenter.id } }) : Promise.resolve([])), [workCenter?.id]);
  const [picked, setPicked] = useState(kept.recipient), [form, setForm] = useState<"" | "new" | "edit">("");
  const [day, setDay] = useState(today()), [start, setStart] = useState("09:00"), [end, setEnd] = useState("09:30");
  const [text, setText] = useState(kept.text);
  const [waiting, setWaiting] = useState<{ rec: store.Recording; blob: Blob }[]>([]);
  const stt = useAction(), draft = useAction();
  const recipient = people.data?.find((r) => r.id === picked) ?? people.data?.[0];
  useEffect(() => { kept.text = text; kept.recipient = picked; }, [text, picked]);

  async function loadWaiting() {
    await store.unlock(user.id);
    const rows = await store.list(user.id, "stt");
    setWaiting(await Promise.all(rows.map(async (rec) => ({ rec, blob: await store.read(rec) }))));
  }
  useEffect(() => { loadWaiting().catch(() => {}); }, [user.id]); // eslint-disable-line

  const convert = (rec: store.Recording) => stt.run(async () => {
    const { text: heard } = await api<{ text: string }>("/stt", { body: await store.read(rec) });
    if (!heard) throw new Error("말소리를 알아듣지 못했습니다. 마이크 가까이에서 다시 녹음해주세요.");
    setText((t) => (t ? `${t} ${heard}` : heard));
    await store.remove(rec.id); await loadWaiting();
    toast("텍스트로 바꿨습니다. 내용을 확인해주세요.");
  });

  if (!workCenter) return <main className="narrow"><Head eyebrow="1단계" title="음성 기록지 생성" /><NeedCenter /></main>;
  const total = minutesBetween(start, end);
  return (
    <main className="narrow">
      <Head eyebrow="1단계 · 음성 기록지 생성" title="오늘 방문 내용을 말씀해주세요" desc={`담당 ${user.name} · ${workCenter.name}`} />
      <section className="card stack">
        <h2>대상자와 방문 시간</h2>
        <Loading {...people} />
        {people.data && !people.data.length && <Note>등록된 대상자가 없습니다. 먼저 대상자를 등록해주세요.</Note>}
        {recipient && <Select label="대상자" value={recipient.id} onChange={setPicked} options={recipientOptions(people.data!)} />}
        {recipient && <p className="muted">{[recipient.name + " 어르신", age(recipient.birth_date) !== null && `${age(recipient.birth_date)}세`, recipient.ltci_grade].filter(Boolean).join(" · ")}</p>}
        <div className="row"><button className="btn" onClick={() => setForm("new")}>신규 대상자 등록</button>{recipient && <button className="btn" onClick={() => setForm("edit")}>대상자·지시서 정보 수정</button>}</div>
        <div className="grid"><Text label="방문일자" type="date" value={day} onChange={(v) => v && setDay(v)} /><Text label="시작시간" type="time" value={start} onChange={(v) => v && setStart(v)} /><Text label="종료시간" type="time" value={end} onChange={(v) => v && setEnd(v)} /></div>
        <p className="muted">총 방문시간 {total}분</p>
      </section>

      <Recorder kind="stt" label="음성 기록 시작" disabled={stt.busy} onDone={(rec) => { void loadWaiting(); void convert(rec); }} />
      {stt.busy && <p className="muted" role="status">음성을 텍스트로 바꾸는 중...</p>}
      <Err>{stt.error}</Err>
      {!stt.busy && waiting.map(({ rec, blob }) => (
        <section className="card stack" key={rec.id}>
          <b>아직 텍스트로 바꾸지 않은 녹음</b><span className="muted">{span(rec)}</span><Player blob={blob} />
          <div className="row"><button className="btn primary" onClick={() => convert(rec)}>이 녹음을 텍스트로 변환</button>
            <button className="btn danger" onClick={() => { if (confirm("이 녹음을 삭제할까요? 되돌릴 수 없습니다.")) void store.remove(rec.id).then(loadWaiting); }}>삭제</button></div>
        </section>
      ))}

      <section className="card stack">
        <h2>구술 텍스트</h2>
        <div className="row">{TAGS.map((t) => <button key={t} className="btn small" onClick={() => setText((x) => `${x}${x ? " " : ""}[${t}]`)}>+ {t}</button>)}</div>
        <textarea aria-label="구술 텍스트" rows={7} maxLength={20000} value={text} onChange={(e) => setText(e.target.value)} placeholder="녹음하면 여기에 글로 나타납니다. 직접 입력해도 됩니다." />
        <details><summary>이렇게 말씀해보세요</summary><div>"오늘 혈압 130에 80, 체온 36.5도, L-tube 교환 10분, 꼬리뼈 부위 2단계 욕창 소독 드레싱 20분 완료. 보호자에게 고단백 유동식 투여 주의사항 교육 10분 진행함."</div></details>
        <button className="btn primary full" disabled={!recipient || !text.trim() || draft.busy || stt.busy} onClick={() => draft.run(async () => {
          const { id } = await api<{ id: string }>("/visits/draft", { json: { recipient_id: recipient!.id, institution_id: workCenter.id, visit_date: day, start_time: start, end_time: end, transcript: text } });
          kept.text = ""; setText(""); go(`/review/${id}`);
        })}>{draft.busy ? "AI가 초안을 작성하는 중..." : "기록지 초안 만들기"}</button>
        <Err>{draft.error}</Err>
      </section>
      {form && <Modal title={form === "new" ? "신규 대상자 등록" : "대상자·지시서 정보 수정"} onClose={() => setForm("")}>
        <RecipientForm recipient={form === "edit" ? recipient : undefined} centerId={workCenter.id} onSaved={async (r) => { setForm(""); toast(`${r.name} 님 정보를 저장했습니다.`); await people.reload(); setPicked(r.id); }} />
      </Modal>}
    </main>
  );
}
