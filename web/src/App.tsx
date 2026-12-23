import { useEffect } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import ListPage from "./pages/ListPage.tsx";
import DetailPage from "./pages/DetailPage.tsx";
import PostFormPage from "./pages/PostFormPage.tsx";
import { AccountMenu, LoginErrorBanner } from "./auth.tsx";

export function usePageTitle(title: string | null) {
  useEffect(() => {
    document.title = title ? `${title} - 서비스 쇼케이스` : "서비스 쇼케이스";
  }, [title]);
}

export default function App() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);

  return (
    <>
      <header className="topbar">
        <Link className="brand" to="/">서비스 쇼케이스</Link>
        <nav className="topnav">
          <AccountMenu />
          <Link className="btn btn-primary" to="/posts/new">서비스 등록</Link>
        </nav>
      </header>
      <main aria-live="polite">
        <LoginErrorBanner />
        <Routes>
          <Route path="/" element={<ListPage />} />
          <Route path="/posts/new" element={<PostFormPage />} />
          <Route path="/posts/:id" element={<DetailPage />} />
          <Route path="/posts/:id/edit" element={<PostFormPage />} />
          <Route path="*" element={<ErrorPanel message="없는 페이지입니다." />} />
        </Routes>
      </main>
    </>
  );
}

export function ErrorPanel({ message }: { message: string }) {
  usePageTitle("오류");
  return (
    <div className="panel">
      <p className="error">{message}</p>
      <Link to="/">목록으로</Link>
    </div>
  );
}

export function Loading() {
  return <p className="muted">불러오는 중…</p>;
}
