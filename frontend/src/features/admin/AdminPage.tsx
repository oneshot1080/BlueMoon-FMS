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
import {
  AUDIT_ACTION_LABELS,
  ROLE_LABELS,
  formatAuditDetails,
  formatAuditTarget,
  formatDateVN,
} from "../../shared/utils/format";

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
      message.success("Đã cập nhật tài khoản.");
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể cập nhật tài khoản.")),
  });

  const addPolicyMut = useMutation({
    mutationFn: (vals: CasbinPolicyItem) => apiClient.post("/admin/casbin-policies", vals),
    onSuccess: () => {
      message.success("Đã thêm quy tắc phân quyền.");
      setPolicyModalOpen(false);
      policyForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["admin-policies"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể thêm quy tắc phân quyền.")),
  });

  const removePolicyMut = useMutation({
    mutationFn: (vals: CasbinPolicyItem) =>
      apiClient.delete("/admin/casbin-policies", { data: vals }),
    onSuccess: () => {
      message.success("Đã xóa quy tắc phân quyền.");
      void qc.invalidateQueries({ queryKey: ["admin-policies"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể xóa quy tắc phân quyền.")),
  });

  return (
    <div>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }}>
        <Typography.Title level={1} className="bm-page-title" style={{ margin: 0 }}>
          Quản trị Hệ thống &amp; Phân quyền
        </Typography.Title>
        <Button icon={<LineChartOutlined />} href="/grafana/" target="_blank">
          Bảng điều khiển hệ thống
        </Button>
      </Space>

      <Tabs
        items={[
          {
            key: "users",
            label: "Tài khoản nội bộ",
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
                      title: "Vai trò",
                      dataIndex: "vai_tro",
                      render: (val: string, row) => (
                        <Select
                          value={val}
                          size="small"
                          style={{ width: 170 }}
                          onChange={(newRole) =>
                            updateUserMut.mutate({ id: row.id, vai_tro: newRole })
                          }
                          options={[
                            { value: "ADMIN", label: ROLE_LABELS.ADMIN.text },
                            { value: "TO_TRUONG", label: ROLE_LABELS.TO_TRUONG.text },
                            { value: "KE_TOAN", label: ROLE_LABELS.KE_TOAN.text },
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
            label: "Phân quyền theo vai trò",
            children: (
              <>
                <Button
                  type="primary"
                  icon={<PlusOutlined />}
                  onClick={() => setPolicyModalOpen(true)}
                  style={{ marginBottom: 12 }}
                >
                  Thêm quy tắc phân quyền
                </Button>
                <Table<CasbinPolicyItem>
                  rowKey={(r) => `${r.sub}-${r.obj}-${r.act}`}
                  loading={policiesQuery.isLoading}
                  dataSource={policiesQuery.data ?? []}
                  columns={[
                    {
                      title: "Vai trò",
                      dataIndex: "sub",
                      render: (v: string) => {
                        const info = ROLE_LABELS[v];
                        return <Tag color={info?.color}>{info?.text ?? v}</Tag>;
                      },
                    },
                    { title: "Đường dẫn API", dataIndex: "obj" },
                    { title: "Phương thức", dataIndex: "act" },
                    {
                      title: "Xóa",
                      render: (_, r) => (
                        <Popconfirm
                          title="Xóa quy tắc này?"
                          onConfirm={() => removePolicyMut.mutate(r)}
                        >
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
            label: "Nhật ký hoạt động",
            children: (
              <Table<AuditLogItem>
                rowKey="id"
                loading={auditQuery.isLoading}
                dataSource={auditQuery.data?.items ?? []}
                columns={[
                  { title: "Thời điểm", dataIndex: "thoi_diem", render: formatDateVN },
                  {
                    title: "Hành động",
                    dataIndex: "hanh_dong",
                    render: (v: string) => {
                      const info = AUDIT_ACTION_LABELS[v];
                      return <Tag color={info?.color}>{info?.label ?? v}</Tag>;
                    },
                  },
                  {
                    title: "Đối tượng",
                    dataIndex: "doi_tuong",
                    render: (v: string) => formatAuditTarget(v),
                  },
                  { title: "Địa chỉ IP", dataIndex: "dia_chi_ip", render: (v) => v ?? "—" },
                  {
                    title: "Chi tiết",
                    dataIndex: "du_lieu_thay_doi",
                    render: (v: Record<string, unknown> | null) => formatAuditDetails(v),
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
                { value: "TO_TRUONG", label: ROLE_LABELS.TO_TRUONG.text },
                { value: "KE_TOAN", label: ROLE_LABELS.KE_TOAN.text },
                { value: "ADMIN", label: ROLE_LABELS.ADMIN.text },
              ]}
            />
          </Form.Item>
          <Form.Item label="Mật khẩu (tối thiểu 8 ký tự)" name="password" rules={[{ required: true, min: 8 }]}>
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="Thêm quy tắc phân quyền"
        open={policyModalOpen}
        onCancel={() => setPolicyModalOpen(false)}
        onOk={() => policyForm.submit()}
        confirmLoading={addPolicyMut.isPending}
      >
        <Form form={policyForm} layout="vertical" onFinish={(v) => addPolicyMut.mutate(v)}>
          <Form.Item label="Vai trò" name="sub" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "TO_TRUONG", label: ROLE_LABELS.TO_TRUONG.text },
                { value: "KE_TOAN", label: ROLE_LABELS.KE_TOAN.text },
                { value: "ADMIN", label: ROLE_LABELS.ADMIN.text },
              ]}
            />
          </Form.Item>
          <Form.Item label="Đường dẫn API" name="obj" rules={[{ required: true }]}>
            <Input placeholder="/api/v1/ho-khau/*" />
          </Form.Item>
          <Form.Item label="Phương thức" name="act" rules={[{ required: true }]}>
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
