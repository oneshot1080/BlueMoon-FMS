import { DeleteOutlined, PlusOutlined } from "@ant-design/icons";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { Button, Form, Input, Modal, Popconfirm, Select, Table, Tag } from "antd";
import { useState } from "react";

import { ROLE_LABELS } from "../../shared/utils/format";
import type { CasbinPolicyItem } from "./useAdminData";

interface Props {
  policiesQuery: UseQueryResult<CasbinPolicyItem[]>;
  addPolicyMut: UseMutationResult<unknown, unknown, CasbinPolicyItem>;
  removePolicyMut: UseMutationResult<unknown, unknown, CasbinPolicyItem>;
}

export function AdminPoliciesTab({ policiesQuery, addPolicyMut, removePolicyMut }: Props) {
  const [policyModalOpen, setPolicyModalOpen] = useState(false);
  const [policyForm] = Form.useForm();

  return (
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
              <Popconfirm title="Xóa quy tắc này?" onConfirm={() => removePolicyMut.mutate(r)}>
                <Button size="small" danger icon={<DeleteOutlined />} />
              </Popconfirm>
            ),
          },
        ]}
      />

      <Modal
        title="Thêm quy tắc phân quyền"
        open={policyModalOpen}
        onCancel={() => setPolicyModalOpen(false)}
        onOk={() => policyForm.submit()}
        confirmLoading={addPolicyMut.isPending}
      >
        <Form
          form={policyForm}
          layout="vertical"
          onFinish={(v) =>
            addPolicyMut.mutate(v, {
              onSuccess: () => {
                setPolicyModalOpen(false);
                policyForm.resetFields();
              },
            })
          }
        >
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
    </>
  );
}
