# 서비스 쇼케이스 앱 (Expo)

웹과 같은 API(`shared/api.ts`)를 쓰는 모바일 앱입니다. Expo SDK 58 + Expo Router.

화면: 목록(검색, 당겨서 새로고침, 무한 스크롤) · 상세(데모 영상, 링크, 설명, 댓글, 비밀번호 삭제) · 등록 · 수정

```bash
npm install
npx expo start --android          # Android 에뮬레이터에서 Expo Go로 실행
npm run typecheck
```

API 주소는 `EXPO_PUBLIC_API_URL`로 바꿉니다 (기본: https://service-board-two.vercel.app).
로컬 백엔드를 쓸 때는 `adb reverse tcp:8000 tcp:8000` 후 `EXPO_PUBLIC_API_URL=http://127.0.0.1:8000`.
