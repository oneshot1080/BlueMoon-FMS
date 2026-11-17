import { Modal } from "antd";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { apiClient } from "./apiClient";

export interface AuthUser {
  id: string;
  email: string;
  ho_ten: string;
  vai_tro: "ADMIN" | "TO_TRUONG" | "KE_TOAN" | string;
  is_active: boolean;
}

interface AuthContextValue {
  user: AuthUser | null;
  token: string | null;
  loading: boolean;
  setSession: (token: string, user: AuthUser) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const TOKEN_KEY = "bm_access_token";
const USER_KEY = "bm_user";
const IDLE_WARN_MS = 28 * 60 * 1000;
const IDLE_LOGOUT_MS = 30 * 60 * 1000;

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState<AuthUser | null>(() => {
    const raw = sessionStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  });
  const [loading, setLoading] = useState<boolean>(!!sessionStorage.getItem(TOKEN_KEY));

  const clearSession = useCallback(() => {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(USER_KEY);
    setToken(null);
    setUser(null);
  }, []);

  const setSession = useCallback((newToken: string, newUser: AuthUser) => {
    sessionStorage.setItem(TOKEN_KEY, newToken);
    sessionStorage.setItem(USER_KEY, JSON.stringify(newUser));
    setToken(newToken);
    setUser(newUser);
  }, []);

  const logout = useCallback(async () => {
    try {
      if (sessionStorage.getItem(TOKEN_KEY)) {
        await apiClient.post("/auth/logout");
      }
    } catch {
      // Ignore network errors on logout
    } finally {
      clearSession();
    }
  }, [clearSession]);

  useEffect(() => {
    if (!token) {
      setLoading(false);
      return;
    }
    apiClient
      .get<AuthUser>("/auth/me")
      .then((res) => {
        setUser(res.data);
        sessionStorage.setItem(USER_KEY, JSON.stringify(res.data));
      })
      .catch(() => clearSession())
      .finally(() => setLoading(false));
  }, [token, clearSession]);

  // Idle timeout monitor (30 phút không thao tác - NFR01)
  useEffect(() => {
    if (!token) return;
    let lastActivity = Date.now();
    let warned = false;
    const onActivity = () => {
      lastActivity = Date.now();
      warned = false;
    };
    const events = ["mousedown", "keydown", "scroll", "touchstart"];
    events.forEach((ev) => window.addEventListener(ev, onActivity, { passive: true }));

    const timer = window.setInterval(() => {
      const idle = Date.now() - lastActivity;
      if (idle >= IDLE_LOGOUT_MS) {
        void logout();
      } else if (idle >= IDLE_WARN_MS && !warned) {
        warned = true;
        Modal.warning({
          title: "Sắp hết phiên làm việc",
          content: "Phiên đăng nhập sẽ tự động kết thúc sau 2 phút nếu không có thao tác.",
          okText: "Tiếp tục làm việc",
          onOk: onActivity,
        });
      }
    }, 30_000);

    return () => {
      events.forEach((ev) => window.removeEventListener(ev, onActivity));
      window.clearInterval(timer);
    };
  }, [token, logout]);

  return (
    <AuthContext.Provider value={{ user, token, loading, setSession, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth phải được gọi bên trong AuthProvider.");
  }
  return ctx;
}
