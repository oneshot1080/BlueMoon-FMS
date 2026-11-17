import {
  AuditOutlined,
  DashboardOutlined,
  HomeOutlined,
  KeyOutlined,
  LogoutOutlined,
  PrinterOutlined,
  TeamOutlined,
  WalletOutlined,
} from "@ant-design/icons";
import { Button, Form, Input, Layout, Menu, Modal, Space, Tag, Typography, message } from "antd";
import axios from "axios";
import { useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { apiClient } from "../../app/apiClient";
import { useAuth } from "../../app/authContext";

const { Header, Sider, Content } = Layout;

const ROLE_LABELS: Record<string, { text: string; color: string }> = {
  ADMIN: { text: "Quản trị viên", color: "purple" },
  TO_TRUONG: { text: "Tổ trưởng dân phố", color: "blue" },
  KE_TOAN: { text: "Kế toán BQT", color: "green" },
};

export function AppLayout({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuth();
  const [pwdOpen, setPwdOpen] = useState(false);
  const [pwdForm] = Form.useForm();

  const items = [
    { key: "/", icon: <DashboardOutlined />, label: "Tổng quan (SC02)" },
    ...(user?.vai_tro === "TO_TRUONG" || user?.vai_tro === "KE_TOAN"
      ? [{ key: "/ho-khau", icon: <HomeOutlined />, label: "Hộ khẩu & Căn hộ (SC03)" }]
      : []),
    ...(user?.vai_tro === "TO_TRUONG"
      ? [{ key: "/tam-tru-vang", icon: <TeamOutlined />, label: "Tạm trú / Tạm vắng (SC05)" }]
      : []),
    ...(user?.vai_tro === "KE_TOAN"
      ? [
          {
            key: "/thu-phi",
            icon: <WalletOutlined />,
            label: (
              <span className="bm-menu-dual">
                <span>Thu phí &amp; Phiếu thu (SC08)</span>
                <PrinterOutlined className="bm-menu-trail" />
              </span>
            ),
          },
        ]
      : []),
    ...(user?.vai_tro === "ADMIN"
      ? [{ key: "/quan-tri", icon: <AuditOutlined />, label: "Quản trị & Audit (SC12)" }]
      : []),
  ];

  const roleBadge = user ? ROLE_LABELS[user.vai_tro] ?? { text: user.vai_tro, color: "default" } : null;

  const handleChangePassword = async (values: { old_password: string; new_password: string }) => {
    try {
      await apiClient.post("/auth/change-password", values);
      message.success("Đổi mật khẩu thành công. Vui lòng đăng nhập lại.");
      setPwdOpen(false);
      pwdForm.resetFields();
      await logout();
      navigate("/login");
    } catch (err) {
      const detail = axios.isAxiosError(err) ? err.response?.data?.detail : null;
      message.error(detail ? String(detail) : "Không thể đổi mật khẩu.");
    }
  };

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider width={240} theme="dark">
        <div style={{ padding: "16px", color: "#fff", fontWeight: 700, fontSize: 16 }}>
          BlueMoon-FMS
        </div>
        <Menu
          className="bm-sider-menu"
          theme="dark"
          mode="inline"
          selectedKeys={[location.pathname]}
          items={items}
          onClick={(e) => navigate(e.key)}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            background: "#fff",
            padding: "0 24px",
            borderBottom: "1px solid #f0f0f0",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <Typography.Text strong style={{ fontSize: 16, color: "#0f172a" }}>
            Quản lý Thu phí &amp; Dân cư Chung cư BlueMoon
          </Typography.Text>
          <Space>
            {user && (
              <>
                <Typography.Text strong>{user.ho_ten}</Typography.Text>
                {roleBadge && <Tag color={roleBadge.color}>{roleBadge.text}</Tag>}
                <Button icon={<KeyOutlined />} size="small" onClick={() => setPwdOpen(true)}>
                  Đổi mật khẩu
                </Button>
                <Button
                  icon={<LogoutOutlined />}
                  size="small"
                  danger
                  onClick={async () => {
                    await logout();
                    navigate("/login");
                  }}
                >
                  Đăng xuất
                </Button>
              </>
            )}
          </Space>
        </Header>
        <Content style={{ margin: 24, padding: 24, background: "#fff", borderRadius: 8 }}>
          {children}
        </Content>
      </Layout>

      <Modal
        title="Đổi mật khẩu (UC02)"
        open={pwdOpen}
        onCancel={() => setPwdOpen(false)}
        onOk={() => pwdForm.submit()}
        okText="Xác nhận đổi"
        cancelText="Hủy"
      >
        <Form form={pwdForm} layout="vertical" onFinish={handleChangePassword}>
          <Form.Item
            label="Mật khẩu hiện tại"
            name="old_password"
            rules={[{ required: true, message: "Nhập mật khẩu hiện tại." }]}
          >
            <Input.Password />
          </Form.Item>
          <Form.Item
            label="Mật khẩu mới (>= 8 ký tự, gồm chữ hoa, thường, số)"
            name="new_password"
            rules={[{ required: true, min: 8, message: "Tối thiểu 8 ký tự." }]}
          >
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>
    </Layout>
  );
}
