import { LockOutlined, MailOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Form, Input, Typography } from "antd";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

export function LoginPage() {
  const navigate = useNavigate();
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const onFinish = () => {
    setInfoMsg("Khung đăng nhập SC01 đã sẵn sàng kết nối endpoint POST /api/v1/auth/jwt/login (Sprint 1).");
    setTimeout(() => navigate("/"), 600);
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "#f0f5ff",
      }}
    >
      <Card style={{ width: 400, boxShadow: "0 4px 16px rgba(0,0,0,0.08)" }}>
        <Typography.Title level={3} style={{ textAlign: "center", color: "#1f4e79" }}>
          BlueMoon-FMS
        </Typography.Title>
        <Typography.Paragraph type="secondary" style={{ textAlign: "center" }}>
          Đăng nhập nội bộ (BQT / Tổ trưởng / Kế toán)
        </Typography.Paragraph>
        {infoMsg && <Alert type="info" message={infoMsg} showIcon style={{ marginBottom: 16 }} />}
        <Form layout="vertical" onFinish={onFinish}>
          <Form.Item
            label="Email"
            name="email"
            rules={[
              { required: true, message: "Vui lòng nhập email." },
              { type: "email", message: "Email không đúng định dạng." },
            ]}
          >
            <Input prefix={<MailOutlined />} placeholder="canbo@bluemoon-fms.local" />
          </Form.Item>
          <Form.Item
            label="Mật khẩu"
            name="password"
            rules={[{ required: true, message: "Vui lòng nhập mật khẩu." }]}
          >
            <Input.Password prefix={<LockOutlined />} placeholder="••••••••" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block size="large">
            Đăng nhập
          </Button>
        </Form>
      </Card>
    </div>
  );
}
