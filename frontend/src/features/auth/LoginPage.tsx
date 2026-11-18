import { LockOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Form, Input, Typography } from "antd";

import { useSystemConfig } from "../../shared/api/systemConfig";
import "./LoginPage.css";
import { type LoginFormValues, useLoginAction } from "./useLoginAction";

export function LoginPage() {
  const sysCfg = useSystemConfig();
  const { errorMsg, submitting, submitLogin } = useLoginAction();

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
      <Card className="bm-login-card">
        <Typography.Title level={3} className="bm-login-title">
          {sysCfg.building_name}
        </Typography.Title>
        <Typography.Paragraph type="secondary" style={{ textAlign: "center", marginBottom: 20 }}>
          {sysCfg.app_subtitle}
        </Typography.Paragraph>
        {errorMsg && (
          <Alert type="error" message={errorMsg} showIcon style={{ marginBottom: 16 }} />
        )}
        <Form<LoginFormValues>
          layout="vertical"
          onFinish={(v) => void submitLogin(v)}
          className="bm-login-form"
        >
          <Form.Item
            label="Email"
            name="email"
            rules={[{ required: true, message: "Vui lòng nhập email." }]}
          >
            <Input
              prefix={<UserOutlined />}
              placeholder={sysCfg.login_email_placeholder}
            />
          </Form.Item>
          <Form.Item
            label="Mật khẩu"
            name="password"
            rules={[{ required: true, message: "Vui lòng nhập mật khẩu." }]}
          >
            <Input.Password prefix={<LockOutlined />} placeholder="••••••••" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block size="large" loading={submitting}>
            Đăng nhập
          </Button>
        </Form>
      </Card>
    </div>
  );
}
