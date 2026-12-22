import { createClient } from "../../../shared/api";

/** 배포된 사이트의 API를 씁니다. 로컬 백엔드로 바꾸려면 EXPO_PUBLIC_API_URL=http://10.0.2.2:8010 */
export const API_URL = process.env.EXPO_PUBLIC_API_URL ?? "https://service-board-two.vercel.app";
export const api = createClient(API_URL);
export * from "../../../shared/api";
