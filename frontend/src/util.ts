// 날짜와 시각은 기기의 시간대와 상관없이 언제나 한국시간으로 다룬다.
const KST = 9 * 3600_000;
const p2 = (n: number) => String(n).padStart(2, "0");
const kst = (v: string | number | Date) => new Date(new Date(v).getTime() + KST);

export const ymd = (v: string | number | Date) => kst(v).toISOString().slice(0, 10);
export const hm = (v: string | number | Date) => kst(v).toISOString().slice(11, 16);
export const hms = (v: string | number | Date) => kst(v).toISOString().slice(11, 19);
export const stamp = (v: string | null) => (v ? `${ymd(v)} ${hm(v)}` : "-");
export const today = () => ymd(Date.now());
export const addDays = (day: string, n: number) => new Date(Date.parse(`${day}T00:00:00Z`) + n * 86400_000).toISOString().slice(0, 10);
export const weekday = (day: string) => "일월화수목금토"[new Date(`${day}T00:00:00Z`).getUTCDay()];
export const shortDay = (day: string) => `${day.slice(5, 7)}월 ${day.slice(8, 10)}일 (${weekday(day)})`;
export function clock(seconds: number) {
  const s = Math.floor(seconds), h = Math.floor(s / 3600);
  return `${h ? `${h}:` : ""}${p2(Math.floor(s / 60) % 60)}:${p2(s % 60)}`;
}
export const size = (n: number) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)}MB` : `${Math.max(1, Math.round(n / 1024))}KB`);
export function age(birth: string | null) {
  if (!birth) return null;
  const t = today(), years = Number(t.slice(0, 4)) - Number(birth.slice(0, 4));
  return t.slice(5) < birth.slice(5) ? years - 1 : years;
}
export function minutesBetween(a: string, b: string) {
  const m = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
  return Math.max(0, m(b) - m(a));
}
