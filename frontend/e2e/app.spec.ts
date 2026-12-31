import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "Test1234pw";
const problems: string[] = [];
const phone = () => test.info().project.name === "phone";
const shot = (page: Page, name: string) => page.screenshot({ path: `test-results/shots/${test.info().project.name}-${name}.png`, fullPage: true });
async function login(page: Page, role: string, id: string) {
  await page.goto("/");
  await page.getByText(role, { exact: true }).click();
  await page.getByLabel("아이디").fill(id);
  await page.getByLabel("비밀번호").fill(PASSWORD);
  await page.getByRole("button", { name: "로그인" }).click();
}
async function open(page: Page, menu: string) {
  if (phone()) await page.getByRole("button", { name: "메뉴 열기" }).click();
  await page.getByRole("navigation", { name: "주 메뉴" }).getByRole("link", { name: menu, exact: true }).click();
}
const fits = async (page: Page) => expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `가로 넘침 ${page.url()}`).toBeLessThanOrEqual(0);

test.describe.configure({ mode: "serial" });
test.beforeEach(({ page }) => {
  problems.length = 0;
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/status of 4\d\d/.test(m.text())) problems.push(m.text()); });
});
test.afterEach(() => expect(problems, "브라우저 오류").toEqual([]));

test("로그인: 틀린 비밀번호, 구분 불일치, 새로고침 유지, 로그아웃", async ({ page }) => {
  await page.goto("/"); await expect(page.getByRole("button", { name: "로그인" })).toBeVisible(); await page.waitForLoadState("networkidle"); await shot(page, "login"); await fits(page);
  await page.getByLabel("아이디").fill("nurse.a"); await page.getByLabel("비밀번호").fill("wrong1234"); await page.getByRole("button", { name: "로그인" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await login(page, "방문간호사", "nurse.a");
  await expect(page.getByText("돌봄 본연의 가치에")).toBeVisible();
  await page.reload(); await expect(page.getByText("돌봄 본연의 가치에")).toBeVisible();
  await shot(page, "home"); await fits(page);
  await page.goto("/accounts"); await expect(page).toHaveURL(/\/$/);   // 권한 없는 화면
  if (phone()) await page.getByRole("button", { name: "메뉴 열기" }).click();
  await page.waitForTimeout(300); await shot(page, "menu");
  await page.getByRole("button", { name: "로그아웃" }).click(); await expect(page.getByRole("button", { name: "로그인" })).toBeVisible();
});

test("간호사: 녹음 → 초안 → 검토 → PDF → 발송 → 내 기록지", async ({ page }) => {
  await login(page, "방문간호사", "nurse.a"); await open(page, "음성 기록지 생성");
  await page.getByRole("button", { name: "신규 대상자 등록" }).click();
  await page.getByLabel("수급자 성명").fill("김영희"); await page.getByLabel("생년월일").fill("1940-05-06"); await page.getByRole("button", { name: "대상자 등록", exact: true }).click();
  await expect(page.getByText("김영희 어르신")).toBeVisible();
  await page.getByRole("button", { name: "음성 기록 시작" }).click(); await expect(page.getByText("녹음 중", { exact: true })).toBeVisible();
  await page.waitForTimeout(1500); await page.getByRole("button", { name: "일시정지" }).click(); await page.getByRole("button", { name: "이어서 녹음" }).click(); await page.waitForTimeout(500);
  await page.getByRole("button", { name: "녹음 완료" }).click();
  await expect(page.getByLabel("구술 텍스트")).toHaveValue(/혈압 130에 80/); await shot(page, "new"); await fits(page);
  await page.getByRole("button", { name: "기록지 초안 만들기" }).click();
  await expect(page.getByRole("heading", { name: "김영희 어르신 기록지" })).toBeVisible();
  await expect(page.getByLabel("혈압(수축)")).toHaveValue("130");
  await expect(page.getByLabel("특이사항")).toHaveValue(/처음보는항목/);
  await page.getByLabel("맥박(회/분)").fill("75"); await page.getByLabel("담당 간호사 서명 완료").check(); await page.getByLabel("수급자 또는 보호자 서명 완료").check();
  await shot(page, "review"); await fits(page);
  const file = page.waitForEvent("download"); await page.getByRole("button", { name: "PDF 파일 받기" }).click(); expect((await file).suggestedFilename()).toMatch(/김영희.*\.pdf$/);
  await page.getByRole("button", { name: "작성 내용 저장" }).click(); await expect(page.getByText("저장했습니다.")).toBeVisible();
  await page.getByRole("button", { name: "메일 발송" }).click(); await page.getByRole("dialog").getByRole("button", { name: "발송" }).click();
  await expect(page.getByText("이미 발송한 기록지입니다.")).toBeVisible();
  await open(page, "내 기록지"); await page.getByRole("button", { name: "보기" }).first().click(); await expect(page.locator(".sheet")).toContainText("130/80"); await shot(page, "my-records"); await fits(page);
});

test("블랙박스: 새로고침해도 남는 녹음, 전송 후 기기에서 삭제, 조회와 신청", async ({ page }) => {
  await login(page, "방문간호사", "nurse.a"); await open(page, "블랙박스 녹음");
  await page.getByRole("button", { name: "녹음 시작" }).click(); await page.waitForTimeout(6500);
  page.once("dialog", (d) => d.accept()); await page.reload();   // 녹음 중에 화면이 닫힌 상황
  await expect(page.getByText("저장하지 않은 녹음")).toBeVisible(); await shot(page, "blackbox"); await fits(page);
  await page.getByRole("button", { name: "음성기록서버에 저장" }).click(); await expect(page.getByText("음성기록서버에 저장했습니다")).toBeVisible();
  await expect(page.getByText("저장하지 않은 녹음")).toHaveCount(0);
  expect(await page.evaluate(() => new Promise((ok) => { const r = indexedDB.open("visitrace"); r.onsuccess = () => { const q = r.result.transaction("chunks").objectStore("chunks").count(); q.onsuccess = () => ok(q.result); }; }))).toBe(0);
  // 녹음 중 다른 화면으로 이동하면 물어본다
  await page.getByRole("button", { name: "녹음 시작" }).click(); await expect(page.getByText("녹음 중", { exact: true })).toBeVisible();
  await open(page, "블랙박스 조회"); await page.getByRole("button", { name: "녹음 끝내고 이동" }).click();
  await page.getByRole("button", { name: "열기", exact: true }).first().click(); await page.getByRole("button", { name: "녹음 듣기" }).click(); await expect(page.locator("audio")).toBeVisible();
  await page.getByRole("checkbox").first().check(); await page.getByRole("button", { name: /텍스트 변환 신청/ }).click(); await expect(page.getByText(/1건을 신청했습니다|이미 신청/)).toBeVisible();
  await shot(page, "voice"); await fits(page);
  await open(page, "블랙박스 대시보드"); await page.getByRole("button", { name: "목록 보기" }).first().click(); await shot(page, "voice-stats"); await fits(page);
});

test("센터장: 기록지 확인과 코멘트, 간호사별 관리, 일정", async ({ page }) => {
  await login(page, "센터장", "center_head.a"); await open(page, "기록지 확인");
  await page.getByRole("button", { name: "보기" }).first().click(); await page.getByLabel("이 기록지를 확인했습니다").check(); await page.getByLabel("간호사에게 남길 코멘트").fill("확인했습니다");
  await page.getByRole("button", { name: "확인 내용 저장" }).click(); await expect(page.locator(".stamp")).toBeVisible(); await shot(page, "records"); await fits(page);
  await open(page, "간호사별 관리"); await page.getByRole("button", { name: "기록지 보기" }).first().click(); await shot(page, "nurses"); await fits(page);
  await open(page, "간호일정"); await page.getByRole("button", { name: "새 일정 등록" }).click(); await shot(page, "schedule-form");
  await page.getByLabel("일정 제목").fill("욕창 드레싱 방문"); await page.getByRole("button", { name: "일정 저장" }).click();
  await expect(page.getByText("욕창 드레싱 방문").first()).toBeVisible(); await shot(page, "schedules"); await fits(page);
  await open(page, "내 정보"); await shot(page, "me"); await fits(page);
});

test("시스템관리자: 센터 선택, 계정 발급, 신청 처리", async ({ page }) => {
  await login(page, "시스템관리자", "admin"); await open(page, "신청 관리");
  await page.getByRole("button", { name: "텍스트로 변환" }).first().click(); await expect(page.getByLabel("녹취록").first()).toHaveValue(/\*\*\*/); await shot(page, "requests"); await fits(page);
  await page.getByRole("button", { name: "처리 완료" }).first().click(); await expect(page.getByText("처리 완료로 바꿨습니다.")).toBeVisible();
  await open(page, "계정 관리"); await page.getByRole("button", { name: "새 계정 발급" }).click();
  const id = `n${Date.now() % 1e8}`; const box = page.getByRole("dialog");
  await box.getByLabel("이름", { exact: true }).fill("박간호"); await box.getByLabel("소속 센터").selectOption({ label: "행복방문간호센터" }); await box.getByLabel("아이디").fill(id); await box.getByLabel("초기 비밀번호").fill(PASSWORD); await box.getByLabel("비밀번호 확인").fill(PASSWORD);
  await shot(page, "account-form"); await box.getByRole("button", { name: "저장", exact: true }).click(); await expect(page.getByText(id)).toBeVisible(); await shot(page, "accounts"); await fits(page);
  await open(page, "블랙박스 녹음"); await expect(page.getByText("센터를 먼저 골라주세요")).toBeVisible();
});

test("첫 로그인은 비밀번호를 바꿔야 하고 약관은 누구나 본다", async ({ page }) => {
  test.skip(phone(), "계정 하나로 한 번만 시험한다");
  await login(page, "방문간호사", "new.nurse"); await expect(page.getByText("처음 로그인하셨습니다")).toBeVisible();
  await page.goto("/new"); await expect(page).toHaveURL(/\/me$/);
  await page.getByLabel("현재 비밀번호").fill(PASSWORD); await page.getByLabel(/^새 비밀번호\s*8자/).fill("Newpass123"); await page.getByLabel("새 비밀번호 확인").fill("Newpass123"); await page.getByRole("button", { name: "비밀번호 변경" }).click();
  await expect(page.getByRole("heading", { name: "내 정보" }).nth(1)).toBeVisible();
  await page.goto("/privacy"); await expect(page.getByRole("heading", { name: "개인정보 처리방침", level: 1 })).toBeVisible(); await shot(page, "privacy"); await fits(page);
});
