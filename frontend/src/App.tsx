import { lazy, Suspense, useEffect, useState, type ComponentType } from "react";
import { createBrowserRouter, Link, Navigate, NavLink, Outlet, RouterProvider, useBlocker, useLocation } from "react-router-dom";
import { api, type Center, type Role } from "./api";
import { isRecording } from "./recordings";
import { SessionProvider, useAuth, useSession } from "./session";
import { ROLES, type Schedule } from "./types";
import { Icon, Modal, Pill, Select, Toasts, useLoad } from "./ui";
import { hm, shortDay, ymd } from "./util";

const page = (load: () => Promise<{ default: ComponentType }>) => { const P = lazy(load); return <P />; };
const ALL: Role[] = ["nurse", "center_head", "sysadmin"], MANAGERS: Role[] = ["center_head", "sysadmin"], ADMIN: Role[] = ["sysadmin"];

export const MENU: { section: string; path: string; title: string; icon: string; roles: Role[]; element: React.ReactNode }[] = [
  { section: "기록지 관리", path: "/records", title: "기록지 확인", icon: "doc", roles: MANAGERS, element: page(() => import("./pages/Records")) },
  { section: "기록지 관리", path: "/nurses", title: "간호사별 관리", icon: "users", roles: MANAGERS, element: page(() => import("./pages/Nurses")) },
  { section: "일정", path: "/schedules", title: "간호일정", icon: "calendar", roles: ALL, element: page(() => import("./pages/Schedules")) },
  { section: "방문간호 기록지", path: "/new", title: "음성 기록지 생성", icon: "mic", roles: ALL, element: page(() => import("./pages/NewRecord")) },
  { section: "방문간호 기록지", path: "/my-records", title: "내 기록지", icon: "folder", roles: ALL, element: page(() => import("./pages/MyRecords")) },
  { section: "음성 블랙박스", path: "/blackbox", title: "블랙박스 녹음", icon: "wave", roles: ALL, element: page(() => import("./pages/Blackbox")) },
  { section: "음성 블랙박스", path: "/voice", title: "블랙박스 조회", icon: "search", roles: ALL, element: page(() => import("./pages/VoiceSearch")) },
  { section: "음성 블랙박스", path: "/voice-stats", title: "블랙박스 대시보드", icon: "chart", roles: ALL, element: page(() => import("./pages/VoiceStats")) },
  { section: "음성 블랙박스", path: "/voice-requests", title: "신청 관리", icon: "download", roles: ADMIN, element: page(() => import("./pages/VoiceRequests")) },
  { section: "설정", path: "/accounts", title: "계정 관리", icon: "settings", roles: ADMIN, element: page(() => import("./pages/Accounts")) },
  { section: "설정", path: "/me", title: "내 정보", icon: "person", roles: ALL, element: page(() => import("./pages/MyAccount")) },
];
const Login = lazy(() => import("./pages/Login")), Legal = lazy(() => import("./pages/Legal")), Review = lazy(() => import("./pages/Review"));

function Shell() {
  const { me, ready } = useAuth();
  if (!ready) return <p className="muted" style={{ padding: 32 }} role="status">불러오는 중...</p>;
  if (!me) return <Login />;
  return <Signed />;
}

function Signed() {
  const { user, institution, signOut } = useSession();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const forced = user.must_change_password;
  const menu = MENU.filter((m) => m.roles.includes(user.role) && (!forced || m.path === "/me"));
  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [pathname]);

  // 녹음 중에는 실수로 다른 화면으로 옮기거나 창을 닫지 않게 한다.
  const blocker = useBlocker(({ currentLocation, nextLocation }) => isRecording() && currentLocation.pathname !== nextLocation.pathname);
  useEffect(() => {
    const stop = (e: BeforeUnloadEvent) => { if (isRecording()) e.preventDefault(); };
    window.addEventListener("beforeunload", stop);
    return () => window.removeEventListener("beforeunload", stop);
  }, []);

  if (forced && pathname !== "/me") return <Navigate to="/me" replace />;
  return (
    <div className={`shell${open ? " open" : ""}`}>
      <div className="bar"><button className="icon-btn" aria-label="메뉴 열기" aria-expanded={open} onClick={() => setOpen(true)}><Icon name="menu" /></button><Link className="brand" to="/">VisiTrace</Link></div>
      <button className="scrim" aria-label="메뉴 닫기" onClick={() => setOpen(false)} />
      <aside className="side">
        <Link className="brand" to="/">VisiTrace<small>방문간호 기록 코파일럿</small></Link>
        <div className="who"><b>{user.name} 님</b>{institution?.name ?? "전체 센터"} · {ROLES[user.role]}</div>
        {user.role === "sysadmin" && !forced && <WorkCenter />}
        <nav aria-label="주 메뉴">
          {!forced && <NavLink to="/" end><Icon name="home" />홈</NavLink>}
          {menu.map((m, i) => <div key={m.path}>{m.section !== menu[i - 1]?.section && <h3>{m.section}</h3>}<NavLink to={m.path}><Icon name={m.icon} />{m.title}</NavLink></div>)}
        </nav>
        <button className="btn" onClick={() => { if (!isRecording() || confirm("녹음 중입니다. 녹음을 끝내고 로그아웃할까요?")) void signOut(); }}>로그아웃</button>
        <p className="muted"><Link to="/privacy">개인정보 처리방침</Link> · <Link to="/terms">이용약관</Link></p>
      </aside>
      <Suspense fallback={<main><p className="muted">불러오는 중...</p></main>}><Outlet /></Suspense>
      {!forced && <LoginAlarm />}
      {blocker.state === "blocked" && (
        <Modal title="녹음 중입니다" onClose={() => blocker.reset()}>
          <p>다른 화면으로 옮기면 녹음이 끝납니다. 지금까지 녹음한 내용은 이 기기에 남습니다.</p>
          <div className="row"><button className="btn primary" onClick={() => blocker.reset()}>계속 녹음</button><button className="btn" onClick={() => blocker.proceed()}>녹음 끝내고 이동</button></div>
        </Modal>
      )}
    </div>
  );
}

function WorkCenter() {
  const { workCenter, setWorkCenter } = useSession();
  const { data } = useLoad(() => api<Center[]>("/institutions"), []);
  return <Select label="방문간호 기록용 센터" value={workCenter?.id ?? null} onChange={(id) => setWorkCenter(data?.find((c) => c.id === id) ?? null)}
    options={[[null, "(선택 안 함)"], ...(data ?? []).map((c) => [c.id, c.name] as [string, string])]} />;
}

function LoginAlarm() {
  const { user } = useSession();
  const [items, setItems] = useState<Schedule[]>([]);
  useEffect(() => { api<Schedule[]>("/schedules/alarms").then(setItems, () => {}); }, [user.id]);
  if (!items.length) return null;
  return (
    <Modal title="오늘의 일정 알림" onClose={() => setItems([])}>
      {items.map((s) => (
        <div className="note" key={s.id}><b>{shortDay(ymd(s.start_at))} {hm(s.start_at)}</b> {s.due ? <Pill kind="warn">알림 시간</Pill> : <Pill>예정</Pill>}<br />
          {[s.title, user.role === "nurse" ? null : s.nurse_name, s.recipient_name, s.location].filter(Boolean).join(" · ")}</div>
      ))}
      <button className="btn primary full" onClick={() => setItems([])}>확인</button>
    </Modal>
  );
}

function Home() {
  const { user } = useSession();
  return (
    <main className="narrow">
      <section className="hero"><img src="/home_visit.jpg" alt="어르신의 혈압을 재는 방문간호사" width="1400" height="781" /><div><small>VisiTrace</small><p>서류와 민원 걱정 없이,<br />돌봄 본연의 가치에 집중하세요.</p></div></section>
      <nav className="tiles" aria-label="바로가기">{MENU.filter((m) => m.roles.includes(user.role)).map((m) => <Link key={m.path} to={m.path}><i><Icon name={m.icon} /></i>{m.title}</Link>)}</nav>
    </main>
  );
}
function Allowed({ roles, children }: { roles: Role[]; children: React.ReactNode }) {
  const { user } = useSession();
  return roles.includes(user.role) ? children : <Navigate to="/" replace />;
}
const wait = (el: React.ReactNode) => <Suspense fallback={null}>{el}</Suspense>;
const Failed = () => <main className="narrow"><h1>화면을 표시하지 못했습니다</h1><p>새로고침해도 같으면 시스템관리자에게 알려주세요.</p><a className="btn" href="/">처음 화면으로</a></main>;

const router = createBrowserRouter([
  { path: "/privacy", element: wait(<Legal kind="privacy" />) },
  { path: "/terms", element: wait(<Legal kind="terms" />) },
  { path: "/", element: wait(<Shell />), errorElement: <Failed />, children: [
    { index: true, element: <Home /> },
    ...MENU.map((m) => ({ path: m.path, element: <Allowed roles={m.roles}>{m.element}</Allowed> })),
    { path: "/review/:id", element: <Review /> },
    { path: "*", element: <Navigate to="/" replace /> },
  ] },
]);
export default function App() {
  return <SessionProvider><RouterProvider router={router} /><Toasts /></SessionProvider>;
}
