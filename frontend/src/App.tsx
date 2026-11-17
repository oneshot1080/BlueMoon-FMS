import { Result } from "antd";
import { BrowserRouter, Route, Routes } from "react-router-dom";

import { LoginPage } from "./features/auth/LoginPage";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { AppLayout } from "./shared/components/AppLayout";

function Placeholder({ title }: { title: string }) {
  return <Result status="info" title={title} subTitle="Phân hệ đang được triển khai theo lộ trình Sprint 1–4." />;
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/*"
          element={
            <AppLayout>
              <Routes>
                <Route path="/" element={<DashboardPage />} />
                <Route path="/ho-khau" element={<Placeholder title="Quản lý Hộ khẩu & Căn hộ (SC03–SC04)" />} />
                <Route path="/tam-tru-vang" element={<Placeholder title="Quản lý Tạm trú / Tạm vắng (SC05)" />} />
                <Route path="/thu-phi" element={<Placeholder title="Quản lý Thu phí & Phiếu thu gộp (SC06–SC09)" />} />
                <Route path="/quan-tri" element={<Placeholder title="Quản trị, Casbin & Audit Log (SC12)" />} />
              </Routes>
            </AppLayout>
          }
        />
      </Routes>
    </BrowserRouter>
  );
}
