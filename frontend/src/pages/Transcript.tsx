import { useState } from "react";
import { api, apiBlob } from "../api";
import { saveFile } from "../files";
import { Player } from "../Recorder";
import { Err, useAction } from "../ui";

export function Listen({ id, name, canSave }: { id: string; name: string; canSave: boolean }) {
  const [blob, setBlob] = useState<Blob | null>(null), { busy, error, run } = useAction();
  return <div className="stack">{blob ? <Player blob={blob} /> : <button className="btn" disabled={busy} onClick={() => run(async () => setBlob((await apiBlob(`/voice/files/${encodeURIComponent(id)}/audio`)).blob))}>{busy ? "불러오는 중..." : "녹음 듣기"}</button>}
    {blob && canSave && <button className="btn" onClick={() => run(() => saveFile(blob, name))}>음성 파일 받기</button>}<Err>{error}</Err></div>;
}
/** 시스템관리자 전용: 개인정보를 *** 로 가린 녹취록 */
export function Transcript({ id }: { id: string }) {
  const [t, setT] = useState<{ text: string; masked: number; file_name: string } | null>(null), { busy, error, run } = useAction();
  return <div className="stack"><button className="btn" disabled={busy} onClick={() => run(async () => setT(await api(`/voice/files/${encodeURIComponent(id)}/transcript`, { method: "POST" })))}>{busy ? "바꾸는 중... 긴 녹음은 몇 분 걸립니다" : "텍스트로 변환"}</button><Err>{error}</Err>
    {t && (t.text ? <><p className="muted">개인정보 {t.masked}곳을 *** 로 가렸습니다. 전달하기 전에 한 번 더 확인해주세요.</p><textarea readOnly rows={9} aria-label="녹취록" value={t.text} /><button className="btn" onClick={() => run(() => saveFile(new Blob(["\ufeff", t.text], { type: "text/plain" }), t.file_name))}>텍스트 파일 받기</button></> : <p>말소리를 알아듣지 못했습니다.</p>)}</div>;
}
