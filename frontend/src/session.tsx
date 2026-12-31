import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, setToken, whenSignedOut, type Center, type Me, type User } from "./api";
import { isRecording, lock, unlock } from "./recordings";
import { Modal } from "./ui";

interface Session {
  user: User; institution: Center | null;
  /** 기록을 남길 센터. 시스템관리자만 고를 수 있고 나머지는 자기 센터다. */
  workCenter: Center | null; setWorkCenter(c: Center | null): void;
  signIn(me: Me): void; signOut(): Promise<void>; refresh(me?: Me): Promise<void>;
}
interface State { me: Me | null; ready: boolean }
const Ctx = createContext<(Omit<Session, "user" | "institution"> & State) | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({ me: null, ready: false });
  const [picked, setPicked] = useState<Center | null>(null);
  const me = state.me;

  const clear = useCallback(() => { setToken(null); lock(); setPicked(null); setState({ me: null, ready: true }); }, []);
  const refresh = useCallback(async (next?: Me) => {
    try { const m = next ?? await api<Me>("/auth/me"); setState({ me: m, ready: true }); }
    catch { clear(); }
  }, [clear]);
  useEffect(() => { whenSignedOut(clear); void refresh(); }, [clear, refresh]);
  useEffect(() => { if (me && !me.user.must_change_password) unlock(me.user.id).catch(() => {}); }, [me]);

  const signOut = useCallback(async () => { await api("/auth/logout", { method: "POST" }).catch(() => {}); clear(); }, [clear]);
  const signIn = (m: Me) => { if (m.token) setToken(m.token); setState({ me: m, ready: true }); };

  return (
    <Ctx.Provider value={{ ...state, signIn, signOut, refresh, workCenter: me?.user.role === "sysadmin" ? picked : me?.institution ?? null, setWorkCenter: setPicked }}>
      {children}
      {me && <IdleGuard minutes={me.idle_minutes} signOut={signOut} />}
    </Ctx.Provider>
  );
}

/** 정해진 시간 동안 쓰지 않으면 자동으로 로그아웃한다. 쓰는 중이거나 녹음 중이면 로그인을 유지한다. */
function IdleGuard({ minutes, signOut }: { minutes: number; signOut(): Promise<void> }) {
  const last = useRef(Date.now());
  const [warn, setWarn] = useState(false);
  useEffect(() => {
    let pinged = Date.now();
    const touch = () => { if (Date.now() - last.current < minutes * 60_000 - 60_000) last.current = Date.now(); };
    const events = ["pointerdown", "keydown", "scroll"] as const;
    events.forEach((e) => window.addEventListener(e, touch, { passive: true, capture: true }));
    const timer = setInterval(() => {
      const now = Date.now();
      if (isRecording()) last.current = now;
      const idle = now - last.current;
      if (idle >= minutes * 60_000) return void signOut();
      setWarn(idle >= minutes * 60_000 - 60_000);
      if (now - pinged > 4 * 60_000 && last.current > pinged) { pinged = now; api("/auth/me").catch((e) => { if (e.status === 401) void signOut(); }); }
    }, 5000);
    return () => { clearInterval(timer); events.forEach((e) => window.removeEventListener(e, touch, { capture: true })); };
  }, [minutes, signOut]);
  return warn ? (
    <Modal title="곧 자동으로 로그아웃됩니다" onClose={() => { last.current = Date.now(); setWarn(false); }}>
      <p>오래 사용하지 않아 1분 안에 로그아웃됩니다. 저장하지 않은 내용은 사라집니다.</p>
      <button className="btn primary full" onClick={() => { last.current = Date.now(); setWarn(false); void api("/auth/me").catch(() => {}); }}>계속 사용</button>
    </Modal>
  ) : null;
}

export function useAuth() { return useContext(Ctx)!; }
export function useSession(): Session {
  const c = useContext(Ctx)!;
  return { ...c, user: c.me!.user, institution: c.me!.institution };
}
