import { Button, Result, Spin } from "antd";
import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from "react-router-dom";

import { AuthProvider, useAuth } from "./app/authContext";
import { AdminPage } from "./features/admin/AdminPage";
import { LoginPage } from "./features/auth/LoginPage";
import { BillingPage } from "./features/billing/BillingPage";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { HouseholdsPage } from "./features/residence/HouseholdsPage";
import { TempResidencePage } from "./features/residence/TempResidencePage";
import { AppLayout } from "./shared/components/AppLayout";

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

function RequireRole({ roles, children }: { roles: string[]; children: ReactNode }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  if (!user || !roles.includes(user.vai_tro)) {
    return (
      <Result
        status="403"
        title="Không có quyền truy cập"
        subTitle="Tài khoản hiện tại không được phân quyền truy cập trang này."
        extra={
          <Button type="primary" onClick={() => navigate("/")}>
            Về trang Tổng quan
          </Button>
        }
      />
    );
  }
  return <>{children}</>;
}

function NotFoundView() {
  const navigate = useNavigate();
  return (
    <Result
      status="404"
      title="Không tìm thấy trang"
      subTitle="Đường dẫn bạn truy cập không tồn tại trong hệ thống."
      extra={
        <Button type="primary" onClick={() => navigate("/")}>
          Về trang Tổng quan
        </Button>
      }
    />
  );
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
                    <Route
                      path="/ho-khau"
                      element={
                        <RequireRole roles={["TO_TRUONG", "KE_TOAN"]}>
                          <HouseholdsPage />
                        </RequireRole>
                      }
                    />
                    <Route
                      path="/tam-tru-vang"
                      element={
                        <RequireRole roles={["TO_TRUONG"]}>
                          <TempResidencePage />
                        </RequireRole>
                      }
                    />
                    <Route
                      path="/thu-phi"
                      element={
                        <RequireRole roles={["KE_TOAN"]}>
                          <BillingPage />
                        </RequireRole>
                      }
                    />
                    <Route
                      path="/quan-tri"
                      element={
                        <RequireRole roles={["ADMIN"]}>
                          <AdminPage />
                        </RequireRole>
                      }
                    />
                    <Route path="*" element={<NotFoundView />} />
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
