import { LockOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Form, Input, Typography } from "antd";
import axios from "axios";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { apiClient } from "../../app/apiClient";
import { type AuthUser, useAuth } from "../../app/authContext";
import { useSystemConfig } from "../../shared/api/systemConfig";
import "./LoginPage.css";

interface LoginFormValues {
  email: string;
  password: string;
}

export function LoginPage() {
  const navigate = useNavigate();
  const { setSession } = useAuth();
  const sysCfg = useSystemConfig();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const onFinish = async (values: LoginFormValues) => {
    setErrorMsg(null);
    setSubmitting(true);
    try {
      const { data } = await apiClient.post<{ access_token: string; user: AuthUser }>(
        "/auth/jwt/login",
        values
      );
      setSession(data.access_token, data.user);
      navigate("/", { replace: true });
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.data?.detail) {
        setErrorMsg(String(err.response.data.detail));
      } else {
        setErrorMsg("Không thể kết nối tới máy chủ. Vui lòng thử lại.");
      }
    } finally {
      setSubmitting(false);
    }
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
        <Form layout="vertical" onFinish={onFinish} className="bm-login-form">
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
