import { defineConfig, devices } from "@playwright/test";

const python = process.env.PYTHON ?? (process.platform === "win32" ? ".venv\\Scripts\\python" : "python");
const port = process.env.E2E_PORT ?? "8123";   // 포트를 다르게 하면 PC와 휴대폰 시험을 동시에 돌릴 수 있다
const use = {
  baseURL: `http://127.0.0.1:${port}`, locale: "ko-KR", permissions: ["microphone"], channel: process.env.CI ? undefined : "msedge",
  launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] },
};
export default defineConfig({
  testDir: "e2e", workers: 1, timeout: 45_000, reporter: "line", outputDir: `test-results/${port}`,
  use,
  projects: [
    { name: "pc", use: { ...devices["Desktop Chrome"], ...use, viewport: { width: 1366, height: 860 } } },
    { name: "phone", use: { ...devices["Pixel 7"], ...use } },
  ],
  webServer: { command: `${python} tests/e2e_server.py`, cwd: "../backend", url: `http://127.0.0.1:${port}/api/health`, timeout: 60_000, env: { PYTHONUTF8: "1", E2E_PORT: port } },
});
