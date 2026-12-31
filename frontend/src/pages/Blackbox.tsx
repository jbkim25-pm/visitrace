import { useEffect, useState } from "react";
import { api } from "../api";
import { Player, Recorder, span } from "../Recorder";
import * as store from "../recordings";
import { useSession } from "../session";
import type { Recipient } from "../types";
import { Err, Head, Loading, Note, Select, toast, useAction, useLoad } from "../ui";
import { size } from "../util";
import { NeedCenter, recipientOptions } from "./NewRecord";

export default function Blackbox() {
  const { user, workCenter } = useSession();
  const people = useLoad(() => (workCenter ? api<Recipient[]>("/recipients", { query: { institution_id: workCenter.id } }) : Promise.resolve([])), [workCenter?.id]);
  const [picked, setPicked] = useState<string | null>(null), [waiting, setWaiting] = useState<{ rec: store.Recording; blob: Blob }[]>([]);
  const { error, run } = useAction(), [sending, setSending] = useState<string | null>(null);
  const recipient = people.data?.find((r) => r.id === picked) ?? people.data?.[0];
  const loadWaiting = async () => {
    await store.unlock(user.id);
    const rows = await store.list(user.id, "voice");
    setWaiting(await Promise.all(rows.map(async (rec) => ({ rec, blob: await store.read(rec) }))));
  };
  useEffect(() => { loadWaiting().catch(() => {}); }, [user.id]); // eslint-disable-line
  const upload = (rec: store.Recording) => run(async () => {
    setSending(rec.id);
    try {
      const r = await api<{ file_name: string }>("/voice", { body: await store.read(rec), query: { recipient_id: rec.recipientId, institution_id: rec.institutionId, started_at: rec.startedAt, duration: Math.max(1, Math.round(rec.durationMs / 1000)) } });
      await store.remove(rec.id); await loadWaiting(); toast(`음성기록서버에 저장했습니다: ${r.file_name}`);
    } finally { setSending(null); }
  });
  return (
    <main className="narrow"><Head eyebrow="음성 블랙박스" title="블랙박스 녹음" desc="방문 전 과정을 녹음해 센터 폴더에 보관합니다." />
      <Note><b>음성 파일은 암호화되어 저장되고 30일 이후 삭제됩니다.</b></Note>
      {!workCenter ? <NeedCenter /> : <><Loading {...people} />
        {people.data && !people.data.length && <Note>등록된 대상자가 없습니다. '음성 기록지 생성'에서 먼저 등록해주세요.</Note>}
        {recipient && <><Select label="환자(대상자)" value={recipient.id} onChange={setPicked} options={recipientOptions(people.data!)} />
          <Recorder kind="voice" label="녹음 시작" bps={24000} recipientId={recipient.id} institutionId={workCenter.id} disabled={!!sending} onDone={() => void loadWaiting()} />
          <p className="muted">녹음 전에 환자·보호자의 동의를 확인해주세요.</p></>}</>}
      <Err>{error}</Err>
      {waiting.map(({ rec, blob }) => <section className="card stack" key={rec.id}>
        <h2>저장하지 않은 녹음</h2><p>{people.data?.find((r) => r.id === rec.recipientId)?.name ?? "대상자"} · {size(blob.size)}<br /><span className="muted">{span(rec)}</span></p>
        <Player blob={blob} /><p className="muted">이 기기에만 암호화되어 있습니다. 음성기록서버에 저장하면 기기에서 지웁니다.</p>
        <div className="row"><button className="btn primary" disabled={!!sending} onClick={() => upload(rec)}>{sending === rec.id ? "저장하는 중..." : "음성기록서버에 저장"}</button>
          <button className="btn danger" disabled={!!sending} onClick={() => { if (confirm("이 녹음을 삭제할까요? 되돌릴 수 없습니다.")) void store.remove(rec.id).then(loadWaiting); }}>삭제</button></div></section>)}
    </main>
  );
}
