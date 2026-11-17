import { Result, Spin } from "antd";
import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AuthProvider, useAuth } from "./app/authContext";
import { AdminPage } from "./features/admin/AdminPage";
import { LoginPage } from "./features/auth/LoginPage";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { HouseholdsPage } from "./features/residence/HouseholdsPage";
import { AppLayout } from "./shared/components/AppLayout";

function Placeholder({ title }: { title: string }) {
  return (
    <Result
      status="info"
      title={title}
      subTitle="Phân hệ đang được triển khai theo lộ trình Sprint 2–4."
    />
  );
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div style={{ display: "flex", justifyContent: "center", paddingTop: 120 }}>
        <Spin size="large" />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/*"
            element={
              <RequireAuth>
                <AppLayout>
                  <Routes>
                    <Route path="/" element={<DashboardPage />} />
                    <Route path="/ho-khau" element={<HouseholdsPage />} />
                    <Route
                      path="/tam-tru-vang"
                      element={<Placeholder title="Quản lý Tạm trú / Tạm vắng (SC05)" />}
                    />
                    <Route
                      path="/thu-phi"
                      element={<Placeholder title="Quản lý Thu phí & Phiếu thu gộp (SC06–SC09)" />}
                    />
                    <Route path="/quan-tri" element={<AdminPage />} />
                  </Routes>
                </AppLayout>
              </RequireAuth>
            }
          />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
