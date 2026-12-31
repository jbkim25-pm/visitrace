import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const api = loadEnv(mode, ".", "VITE_").VITE_API_BASE;
  return {
    plugins: [
      react(),
      // 웹은 서버가 보안 머리글(CSP)을 보내고, 앱은 서버를 거치지 않으므로 화면 파일 안에 같은 규칙을 넣는다.
      api && {
        name: "app-csp",
        transformIndexHtml: (html: string) => html.replace("<head>", `<head><meta http-equiv="Content-Security-Policy" content="default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; font-src 'self'; connect-src 'self' ${new URL(api).origin}; object-src 'none'; base-uri 'none'">`),
      },
    ],
    server: { proxy: { "/api": process.env.API_PROXY ?? "http://127.0.0.1:8000" } },
    build: { target: "es2022" },
  };
});
