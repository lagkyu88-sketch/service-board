import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { api, type AuthState } from "./api.ts";

interface AuthValue extends AuthState {
  loading: boolean;
  /** Google 로그인 화면으로 이동했다가 지금 페이지로 돌아옵니다. */
  login: () => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ enabled: false, user: null });
  const [loading, setLoading] = useState(true);
  const location = useLocation();

  useEffect(() => {
    api.me().then(setState).catch(() => setState({ enabled: false, user: null })).finally(() => setLoading(false));
  }, []);

  const login = useCallback(() => {
    window.location.assign(api.loginUrl(location.pathname + location.search.replace(/[?&]login_error=[^&]*/, "")));
  }, [location]);

  const logout = useCallback(async () => {
    await api.logout();
    setState((s) => ({ ...s, user: null }));
  }, []);

  return <AuthContext.Provider value={{ ...state, loading, login, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(AuthContext);
  if (!v) throw new Error("AuthProvider 안에서 써야 합니다.");
  return v;
}

/** 헤더의 로그인 / 계정 영역 */
export function AccountMenu() {
  const { enabled, user, loading, login, logout } = useAuth();
  if (loading || !enabled) return null;
  if (!user) {
    return (
      <button className="btn btn-google" type="button" onClick={login}>
        <GoogleMark /> Google로 로그인
      </button>
    );
  }
  return (
    <div className="account">
      {user.picture
        ? <img className="avatar" src={user.picture} alt="" referrerPolicy="no-referrer" width={30} height={30} />
        : <span className="avatar avatar-text" aria-hidden="true">{user.name.slice(0, 1)}</span>}
      <span className="account-name" title={user.email}>{user.name}</span>
      <button className="btn btn-small" type="button" onClick={() => void logout()}>로그아웃</button>
    </div>
  );
}

/** 로그인에 실패해 돌아왔을 때(?login_error=) 알림 */
export function LoginErrorBanner() {
  const { search } = useLocation();
  const message = new URLSearchParams(search).get("login_error");
  if (!message) return null;
  return <p className="banner error" role="alert">{message}</p>;
}

function GoogleMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9 3.6l6.7-6.7C35.6 2.4 30.2 0 24 0 14.6 0 6.6 5.4 2.6 13.2l7.8 6.1C12.3 13.6 17.7 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.1 24.6c0-1.6-.1-3.1-.4-4.6H24v9h12.4c-.5 2.9-2.1 5.3-4.6 7l7.1 5.5c4.2-3.9 7.2-9.6 7.2-16.9z" />
      <path fill="#FBBC05" d="M10.4 28.7c-.5-1.4-.8-3-.8-4.7s.3-3.2.8-4.7l-7.8-6.1C.9 16.5 0 20.1 0 24s.9 7.5 2.6 10.8l7.8-6.1z" />
      <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.1-5.5c-2.2 1.5-5 2.3-8.8 2.3-6.3 0-11.7-4.1-13.6-9.8l-7.8 6.1C6.6 42.6 14.6 48 24 48z" />
    </svg>
  );
}
