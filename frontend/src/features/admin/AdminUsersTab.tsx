import { PlusOutlined } from "@ant-design/icons";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { Button, Form, Input, Modal, Select, Switch, Table } from "antd";
import { useState } from "react";

import type { AuthUser } from "../../app/authContext";
import { ROLE_LABELS } from "../../shared/utils/format";

interface Props {
  usersQuery: UseQueryResult<AuthUser[]>;
  createUserMut: UseMutationResult<
    unknown,
    unknown,
    { email: string; password: string; ho_ten: string; vai_tro: string }
  >;
  updateUserMut: UseMutationResult<
    unknown,
    unknown,
    { id: string; is_active?: boolean; vai_tro?: string }
  >;
}

export function AdminUsersTab({ usersQuery, createUserMut, updateUserMut }: Props) {
  const [userModalOpen, setUserModalOpen] = useState(false);
  const [userForm] = Form.useForm();

  return (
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
                onChange={(newRole) => updateUserMut.mutate({ id: row.id, vai_tro: newRole })}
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
                onChange={(checked) => updateUserMut.mutate({ id: row.id, is_active: checked })}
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
        <Form
          form={userForm}
          layout="vertical"
          onFinish={(v) =>
            createUserMut.mutate(v, {
              onSuccess: () => {
                setUserModalOpen(false);
                userForm.resetFields();
              },
            })
          }
        >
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
          <Form.Item
            label="Mật khẩu (tối thiểu 8 ký tự)"
            name="password"
            rules={[{ required: true, min: 8 }]}
          >
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}
