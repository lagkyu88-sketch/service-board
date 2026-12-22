import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 개발 중에는 백엔드(uvicorn, 8000번)로 API·MCP·안내 파일 요청을 넘깁니다.
const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    fs: { allow: [".."] }, // ../shared 사용
    proxy: {
      "/api": backend,
      "/mcp": backend,
      "/llms.txt": backend,
      "/prompt.txt": backend,
      "/static": backend,
    },
  },
});
