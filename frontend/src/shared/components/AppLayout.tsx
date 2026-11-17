import {
  AuditOutlined,
  DashboardOutlined,
  DollarOutlined,
  HomeOutlined,
  TeamOutlined,
} from "@ant-design/icons";
import { Layout, Menu, Typography } from "antd";
import type { ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";

const { Header, Sider, Content } = Layout;

export function AppLayout({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const location = useLocation();

  const items = [
    { key: "/", icon: <DashboardOutlined />, label: "Tổng quan (SC02)" },
    { key: "/ho-khau", icon: <HomeOutlined />, label: "Hộ khẩu & Căn hộ (SC03)" },
    { key: "/tam-tru-vang", icon: <TeamOutlined />, label: "Tạm trú / Tạm vắng (SC05)" },
    { key: "/thu-phi", icon: <DollarOutlined />, label: "Thu phí & Phiếu thu (SC08)" },
    { key: "/quan-tri", icon: <AuditOutlined />, label: "Quản trị & Audit (SC12)" },
  ];

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider width={240} theme="dark">
        <div style={{ padding: "16px", color: "#fff", fontWeight: 700, fontSize: 16 }}>
          BlueMoon-FMS
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[location.pathname]}
          items={items}
          onClick={(e) => navigate(e.key)}
        />
      </Sider>
      <Layout>
        <Header style={{ background: "#fff", padding: "0 24px", borderBottom: "1px solid #f0f0f0" }}>
          <Typography.Title level={5} style={{ margin: "18px 0" }}>
            Hệ thống Quản lý Thu phí &amp; Dân cư Chung cư BlueMoon
          </Typography.Title>
        </Header>
        <Content style={{ margin: 24, padding: 24, background: "#fff", borderRadius: 8 }}>
          {children}
        </Content>
      </Layout>
    </Layout>
  );
}
