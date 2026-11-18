import { SaveOutlined } from "@ant-design/icons";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { Button, Divider, Form, Input, Space, Switch } from "antd";
import { useEffect } from "react";

import type { SystemSettingItem } from "./useAdminData";

interface Props {
  settingsQuery: UseQueryResult<SystemSettingItem[]>;
  saveSettingsMut: UseMutationResult<unknown, unknown, Record<string, unknown>>;
}

export function AdminSettingsTab({ settingsQuery, saveSettingsMut }: Props) {
  const [settingsForm] = Form.useForm();

  useEffect(() => {
    if (!settingsQuery.data) return;
    const mapped: Record<string, unknown> = {};
    for (const item of settingsQuery.data) {
      mapped[item.key] =
        item.key === "include_template_samples" ? item.value === "true" : item.value;
    }
    settingsForm.setFieldsValue(mapped);
  }, [settingsQuery.data, settingsForm]);

  return (
    <Form
      form={settingsForm}
      layout="vertical"
      style={{ maxWidth: 760 }}
      onFinish={(v) => saveSettingsMut.mutate(v)}
    >
      <Divider orientation="left">Thông tin tòa nhà &amp; Báo cáo</Divider>
      <Form.Item label="Tên tòa nhà / chung cư" name="building_name" rules={[{ required: true }]}>
        <Input />
      </Form.Item>
      <Form.Item label="Phụ đề hệ thống" name="app_subtitle" rules={[{ required: true }]}>
        <Input />
      </Form.Item>
      <Form.Item
        label="Tên Ban Quản trị (in phiếu thu & email)"
        name="management_board_name"
        rules={[{ required: true }]}
      >
        <Input />
      </Form.Item>
      <Space style={{ width: "100%" }} size={16}>
        <Form.Item
          label="Tiền tố tên tệp báo cáo"
          name="report_filename_prefix"
          rules={[{ required: true }]}
        >
          <Input style={{ width: 220 }} />
        </Form.Item>
        <Form.Item
          label="Tiền tố tiêu đề email nhắc nợ"
          name="reminder_subject_prefix"
          rules={[{ required: true }]}
        >
          <Input style={{ width: 260 }} />
        </Form.Item>
      </Space>

      <Divider orientation="left">Email nhắc nợ &amp; Vận hành</Divider>
      <Space wrap style={{ width: "100%" }} size={16}>
        <Form.Item label="Máy chủ SMTP" name="smtp_host" rules={[{ required: true }]}>
          <Input style={{ width: 240 }} />
        </Form.Item>
        <Form.Item label="Cổng SMTP" name="smtp_port" rules={[{ required: true }]}>
          <Input style={{ width: 100 }} />
        </Form.Item>
        <Form.Item
          label="Email người gửi"
          name="smtp_from_email"
          rules={[{ required: true, type: "email" }]}
        >
          <Input style={{ width: 240 }} />
        </Form.Item>
        <Form.Item label="Giới hạn email / ngày" name="smtp_daily_quota" rules={[{ required: true }]}>
          <Input style={{ width: 140 }} />
        </Form.Item>
      </Space>
      <Form.Item label="Đường dẫn bảng điều khiển giám sát" name="grafana_url" rules={[{ required: true }]}>
        <Input />
      </Form.Item>

      <Divider orientation="left">Gợi ý nhập liệu &amp; Mẫu Excel</Divider>
      <Space wrap style={{ width: "100%" }} size={16}>
        <Form.Item
          label="Gợi ý Email đăng nhập"
          name="login_email_placeholder"
          rules={[{ required: true }]}
        >
          <Input style={{ width: 220 }} />
        </Form.Item>
        <Form.Item label="Mã căn hộ mẫu" name="sample_apartment_code" rules={[{ required: true }]}>
          <Input style={{ width: 140 }} />
        </Form.Item>
        <Form.Item label="Kỳ tháng mẫu" name="sample_period_hint" rules={[{ required: true }]}>
          <Input style={{ width: 140 }} />
        </Form.Item>
        <Form.Item label="Biển số xe mẫu" name="sample_vehicle_hint" rules={[{ required: true }]}>
          <Input style={{ width: 160 }} />
        </Form.Item>
      </Space>
      <Form.Item label="Tên khoản thu mẫu" name="sample_fee_hint" rules={[{ required: true }]}>
        <Input />
      </Form.Item>
      <Form.Item
        label="Kèm dòng dữ liệu ví dụ khi tải tệp Excel mẫu"
        name="include_template_samples"
        valuePropName="checked"
      >
        <Switch />
      </Form.Item>
      <Button
        type="primary"
        htmlType="submit"
        icon={<SaveOutlined />}
        loading={saveSettingsMut.isPending}
      >
        Lưu cấu hình hệ thống
      </Button>
    </Form>
  );
}
