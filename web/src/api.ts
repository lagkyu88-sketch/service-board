import { createClient } from "../../shared/api.ts";

// 같은 주소의 /api 를 씁니다 (개발 중에는 Vite가 백엔드로 넘김).
export const api = createClient(import.meta.env.VITE_API_URL ?? "");
export * from "../../shared/api.ts";
