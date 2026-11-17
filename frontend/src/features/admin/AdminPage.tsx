import { DeleteOutlined, LineChartOutlined, PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import axios from "axios";
import { useState } from "react";

import { apiClient } from "../../app/apiClient";
import { type AuthUser } from "../../app/authContext";
import { formatDateVN } from "../../shared/utils/format";

interface CasbinPolicyItem {
  sub: string;
  obj: string;
  act: string;
}

interface AuditLogItem {
  id: number;
  tai_khoan_id: string;
  hanh_dong: string;
  doi_tuong: string;
  du_lieu_thay_doi: Record<string, unknown> | null;
  dia_chi_ip: string | null;
  thoi_diem: string;
}

function getErrMsg(err: unknown, fallback: string): string {
  return axios.isAxiosError(err) && err.response?.data?.detail
    ? String(err.response.data.detail)
    : fallback;
}

export function AdminPage() {
  const qc = useQueryClient();
  const [userModalOpen, setUserModalOpen] = useState(false);
  const [policyModalOpen, setPolicyModalOpen] = useState(false);
  const [userForm] = Form.useForm();
  const [policyForm] = Form.useForm();

  const usersQuery = useQuery({
    queryKey: ["admin-users"],
    queryFn: async () => (await apiClient.get<AuthUser[]>("/admin/users")).data,
  });

  const policiesQuery = useQuery({
    queryKey: ["admin-policies"],
    queryFn: async () => (await apiClient.get<CasbinPolicyItem[]>("/admin/casbin-policies")).data,
  });

  const auditQuery = useQuery({
    queryKey: ["admin-audit"],
    queryFn: async () =>
      (await apiClient.get<{ items: AuditLogItem[]; total: number }>("/admin/audit-logs")).data,
  });

  const createUserMut = useMutation({
    mutationFn: (vals: { email: string; password: string; ho_ten: string; vai_tro: string }) =>
      apiClient.post("/admin/users", vals),
    onSuccess: () => {
      message.success("Đã tạo tài khoản.");
      setUserModalOpen(false);
      userForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể tạo tài khoản.")),
  });

  const updateUserMut = useMutation({
    mutationFn: ({ id, ...body }: { id: string; is_active?: boolean; vai_tro?: string }) =>
      apiClient.patch(`/admin/users/${id}`, body),
    onSuccess: () => {
      message.success("Đã cập nhật tài khoản & đồng bộ Casbin.");
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể cập nhật tài khoản.")),
  });

  const addPolicyMut = useMutation({
    mutationFn: (vals: CasbinPolicyItem) => apiClient.post("/admin/casbin-policies", vals),
    onSuccess: () => {
      message.success("Đã thêm chính sách PyCasbin.");
      setPolicyModalOpen(false);
      policyForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["admin-policies"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể thêm chính sách.")),
  });

  const removePolicyMut = useMutation({
    mutationFn: (vals: CasbinPolicyItem) =>
      apiClient.delete("/admin/casbin-policies", { data: vals }),
    onSuccess: () => {
      message.success("Đã xóa chính sách PyCasbin.");
      void qc.invalidateQueries({ queryKey: ["admin-policies"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể xóa chính sách.")),
  });

  return (
    <div>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }}>
        <Typography.Title level={1} className="bm-page-title" style={{ margin: 0 }}>
          Quản trị Hệ thống, PyCasbin &amp; Audit Log (SC12)
        </Typography.Title>
        <Button icon={<LineChartOutlined />} href="/grafana/" target="_blank">
          Mở bảng điều khiển Grafana
        </Button>
      </Space>

      <Tabs
        items={[
          {
            key: "users",
            label: "Tài khoản nội bộ (UC03)",
            children: (
              <>
                <Button
                  type="primary"
                  icon={<PlusOutlined />}
                  onClick={() => setUserModalOpen(true)}
                  style={{ marginBottom: 12 }}
                >
                  Thêm tài khoản
                </Button>
                <Table<AuthUser>
                  rowKey="id"
                  loading={usersQuery.isLoading}
                  dataSource={usersQuery.data ?? []}
                  columns={[
                    { title: "Email", dataIndex: "email" },
                    { title: "Họ tên", dataIndex: "ho_ten" },
                    {
                      title: "Vai trò (Casbin)",
                      dataIndex: "vai_tro",
                      render: (val: string, row) => (
                        <Select
                          value={val}
                          size="small"
                          style={{ width: 140 }}
                          onChange={(newRole) =>
                            updateUserMut.mutate({ id: row.id, vai_tro: newRole })
                          }
                          options={[
                            { value: "ADMIN", label: "ADMIN" },
                            { value: "TO_TRUONG", label: "TO_TRUONG" },
                            { value: "KE_TOAN", label: "KE_TOAN" },
                          ]}
                        />
                      ),
                    },
                    {
                      title: "Hoạt động",
                      dataIndex: "is_active",
                      render: (active: boolean, row) => (
                        <Switch
                          checked={active}
                          onChange={(checked) =>
                            updateUserMut.mutate({ id: row.id, is_active: checked })
                          }
                        />
                      ),
                    },
                  ]}
                />
              </>
            ),
          },
          {
            key: "policies",
            label: "Chính sách PyCasbin (CASBIN_RULE)",
            children: (
              <>
                <Button
                  type="primary"
                  icon={<PlusOutlined />}
                  onClick={() => setPolicyModalOpen(true)}
                  style={{ marginBottom: 12 }}
                >
                  Thêm rule quyền
                </Button>
                <Table<CasbinPolicyItem>
                  rowKey={(r) => `${r.sub}-${r.obj}-${r.act}`}
                  loading={policiesQuery.isLoading}
                  dataSource={policiesQuery.data ?? []}
                  columns={[
                    { title: "Vai trò (sub)", dataIndex: "sub", render: (v) => <Tag>{v}</Tag> },
                    { title: "Đường dẫn API (obj)", dataIndex: "obj" },
                    { title: "Phương thức (act)", dataIndex: "act" },
                    {
                      title: "Xóa",
                      render: (_, r) => (
                        <Popconfirm title="Xóa rule này?" onConfirm={() => removePolicyMut.mutate(r)}>
                          <Button size="small" danger icon={<DeleteOutlined />} />
                        </Popconfirm>
                      ),
                    },
                  ]}
                />
              </>
            ),
          },
          {
            key: "audit",
            label: "Nhật ký truy cập (UC18)",
            children: (
              <Table<AuditLogItem>
                rowKey="id"
                loading={auditQuery.isLoading}
                dataSource={auditQuery.data?.items ?? []}
                columns={[
                  { title: "Thời điểm", dataIndex: "thoi_diem", render: formatDateVN },
                  { title: "Hành động", dataIndex: "hanh_dong", render: (v) => <Tag>{v}</Tag> },
                  { title: "Đối tượng", dataIndex: "doi_tuong" },
                  { title: "IP", dataIndex: "dia_chi_ip", render: (v) => v ?? "—" },
                  {
                    title: "Chi tiết (đã che PII)",
                    dataIndex: "du_lieu_thay_doi",
                    render: (v) => (v ? JSON.stringify(v) : "—"),
                  },
                ]}
              />
            ),
          },
        ]}
      />

      <Modal
        title="Tạo tài khoản mới"
        open={userModalOpen}
        onCancel={() => setUserModalOpen(false)}
        onOk={() => userForm.submit()}
        confirmLoading={createUserMut.isPending}
      >
        <Form form={userForm} layout="vertical" onFinish={(v) => createUserMut.mutate(v)}>
          <Form.Item label="Email" name="email" rules={[{ required: true, type: "email" }]}>
            <Input />
          </Form.Item>
          <Form.Item label="Họ và tên" name="ho_ten" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item label="Vai trò" name="vai_tro" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "TO_TRUONG", label: "Tổ trưởng dân phố (TO_TRUONG)" },
                { value: "KE_TOAN", label: "Kế toán BQT (KE_TOAN)" },
                { value: "ADMIN", label: "Quản trị viên (ADMIN)" },
              ]}
            />
          </Form.Item>
          <Form.Item label="Mật khẩu (>= 8 ký tự)" name="password" rules={[{ required: true, min: 8 }]}>
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="Thêm chính sách PyCasbin"
        open={policyModalOpen}
        onCancel={() => setPolicyModalOpen(false)}
        onOk={() => policyForm.submit()}
        confirmLoading={addPolicyMut.isPending}
      >
        <Form form={policyForm} layout="vertical" onFinish={(v) => addPolicyMut.mutate(v)}>
          <Form.Item label="Vai trò (sub)" name="sub" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "TO_TRUONG", label: "TO_TRUONG" },
                { value: "KE_TOAN", label: "KE_TOAN" },
                { value: "ADMIN", label: "ADMIN" },
              ]}
            />
          </Form.Item>
          <Form.Item label="Đường dẫn API (obj)" name="obj" rules={[{ required: true }]}>
            <Input placeholder="/api/v1/ho-khau/*" />
          </Form.Item>
          <Form.Item label="Phương thức (act)" name="act" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "GET", label: "GET" },
                { value: "POST", label: "POST" },
                { value: "PATCH", label: "PATCH" },
                { value: "DELETE", label: "DELETE" },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
