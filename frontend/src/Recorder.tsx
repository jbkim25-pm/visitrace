import { registerPlugin } from "@capacitor/core";
import { useEffect, useRef, useState } from "react";
import { IS_APP } from "./api";
import { useSession } from "./session";
import * as store from "./recordings";
import { clock, hms, ymd } from "./util";

// 안드로이드 앱: 화면이 꺼지거나 다른 앱으로 옮겨도 녹음이 이어지도록 '녹음 중' 알림과 함께 서비스를 켠다.
const Background = registerPlugin<{ start(): Promise<void>; stop(): Promise<void> }>("RecordingService");

interface Props {
  kind: store.Kind; label: string; bps?: number; recipientId?: string | null; institutionId?: string | null; disabled?: boolean;
  onDone(r: store.Recording): void;
}
type Mode = "idle" | "starting" | "recording" | "paused" | "saving";
const TEXT: Record<Mode, string> = { idle: "녹음 준비", starting: "마이크를 켜는 중", recording: "녹음 중", paused: "일시정지됨", saving: "녹음을 저장하는 중" };

export function Recorder({ kind, label, bps = 32000, recipientId = null, institutionId = null, disabled, onDone }: Props) {
  const { user } = useSession();
  const [mode, setMode] = useState<Mode>("idle");
  const [error, setError] = useState("");
  const [time, setTime] = useState(0);
  const [level, setLevel] = useState(0);
  const live = useRef<{ rec: MediaRecorder; stop(): void; pause(): void; resume(): void } | null>(null);

  useEffect(() => () => live.current?.stop(), []);   // 화면을 떠나면 그때까지의 녹음을 저장하고 끝낸다

  async function start() {
    setError(""); setMode("starting");
    let stream: MediaStream;
    try {
      await store.unlock(user.id);
    } catch {
      setMode("idle"); return setError("녹음을 안전하게 보관할 준비를 하지 못했습니다. 인터넷 연결을 확인하고 다시 눌러주세요.");
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
    } catch (e) {
      setMode("idle");
      return setError((e as Error).name === "NotFoundError" ? "마이크를 찾을 수 없습니다. 마이크 연결을 확인해주세요."
        : IS_APP ? "마이크를 사용할 수 없습니다. 휴대폰 설정에서 이 앱의 마이크 권한을 허용해주세요."
        : "마이크를 사용할 수 없습니다. 브라우저 주소창의 마이크 권한을 '허용'으로 바꿔주세요.");
    }
    if (IS_APP) await Background.start().catch(() => {});
    void navigator.storage?.persist?.();
    const mime = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"].find((m) => MediaRecorder.isTypeSupported(m));
    const rec = new MediaRecorder(stream, { ...(mime ? { mimeType: mime } : {}), audioBitsPerSecond: mime?.includes("opus") ? bps : 32000 });
    const startedAt = Date.now();
    const meta: store.Recording = {
      id: crypto.randomUUID(), userId: user.id, kind, recipientId, institutionId, mime: rec.mimeType || mime || "audio/webm",
      startedAt, endedAt: startedAt, durationMs: 0, done: false,
    };
    let activeMs = 0, resumedAt = startedAt, seq = 0, failed = false;
    let queue: Promise<unknown> = Promise.resolve();
    const elapsed = () => activeMs + (resumedAt ? Date.now() - resumedAt : 0);
    const audio = new AudioContext(), analyser = audio.createAnalyser(), buf = new Uint8Array(analyser.fftSize);
    audio.createMediaStreamSource(stream).connect(analyser);
    let wake: WakeLockSentinel | undefined;
    const awake = async () => { try { wake = await navigator.wakeLock?.request("screen"); } catch { /* 지원하지 않는 기기 */ } };
    const visible = () => { if (document.visibilityState === "visible" && rec.state === "recording") void awake(); };
    document.addEventListener("visibilitychange", visible);
    void awake();
    const timer = setInterval(() => {
      setTime(elapsed() / 1000);
      analyser.getByteTimeDomainData(buf);
      setLevel(resumedAt ? Math.min(1, buf.reduce((m, v) => Math.max(m, Math.abs(v - 128) / 128), 0) * 1.6) : 0);
    }, 150);

    rec.ondataavailable = (e) => {
      if (!e.data.size) return;
      const n = seq++, durationMs = elapsed(), endedAt = Date.now();
      queue = queue.then(() => store.saveChunk(meta.id, n, e.data)).then(() => store.saveMeta(Object.assign(meta, { durationMs, endedAt })))
        .catch(() => { if (!failed) { failed = true; setError("기기의 저장 공간이 부족해 녹음을 더 저장하지 못합니다. 지금 녹음을 완료해주세요."); } });
    };
    rec.onstop = async () => {   // 마이크가 뽑혀도 여기로 온다. 그때까지 녹음한 내용은 살린다.
      activeMs = elapsed(); resumedAt = 0; live.current = null;
      setMode("saving");
      clearInterval(timer); document.removeEventListener("visibilitychange", visible);
      stream.getTracks().forEach((t) => t.stop()); void audio.close(); void wake?.release();
      if (IS_APP) await Background.stop().catch(() => {});
      await queue;
      store.markRecording(false);
      setLevel(0); setTime(0); setMode("idle");
      if (!seq) { await store.remove(meta.id); return setError("녹음된 소리가 없습니다. 다시 녹음해주세요."); }
      Object.assign(meta, { durationMs: activeMs, endedAt: Date.now(), done: true });
      await store.saveMeta(meta);
      onDone(meta);
    };
    live.current = {
      rec,
      stop: () => { if (rec.state !== "inactive") rec.stop(); },
      pause: () => { rec.pause(); activeMs = elapsed(); resumedAt = 0; setMode("paused"); },
      resume: () => { rec.resume(); resumedAt = Date.now(); setMode("recording"); },
    };
    rec.start(5000);
    store.markRecording(true);
    setMode("recording");
  }

  const busy = mode === "recording" || mode === "paused";
  return (
    <div className="recorder">
      <div className="recorder-state" role="status">{TEXT[mode]}</div>
      <div className="recorder-time">{clock(time)}</div>
      <div className="recorder-level"><i style={{ transform: `scaleX(${level})` }} /></div>
      <div className="row center">
        {busy ? <>
          <button className="btn big" onClick={() => (mode === "paused" ? live.current?.resume() : live.current?.pause())}>{mode === "paused" ? "이어서 녹음" : "일시정지"}</button>
          <button className="btn big primary" onClick={() => live.current?.stop()}>녹음 완료</button>
        </> : <button className="btn big primary" disabled={disabled || mode !== "idle"} onClick={start}>{label}</button>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}

/** 듣기 전용 재생기. */
export function Player({ blob }: { blob: Blob }) {
  const [url, setUrl] = useState("");
  useEffect(() => { const u = URL.createObjectURL(blob); setUrl(u); return () => URL.revokeObjectURL(u); }, [blob]);
  return url ? (
    <audio className="player" controls controlsList="nodownload noplaybackrate" src={url} onContextMenu={(e) => e.preventDefault()}
      onLoadedMetadata={(e) => {   // 녹음 파일에는 전체 길이가 없어 끝으로 한 번 옮겨 길이를 알아낸다
        const a = e.currentTarget;
        if (a.duration === Infinity) { a.addEventListener("durationchange", () => { a.currentTime = 0; }, { once: true }); a.currentTime = 1e101; }
      }} />
  ) : null;
}
export const span = (r: store.Recording) => `시작 ${ymd(r.startedAt)} ${hms(r.startedAt)} · 종료 ${hms(r.endedAt)} · 길이 ${clock(r.durationMs / 1000)}`;
