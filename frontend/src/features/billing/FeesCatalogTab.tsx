import { EditOutlined, PlusOutlined } from "@ant-design/icons";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { Button, Form, Input, InputNumber, Modal, Select, Space, Switch, Table, Tag, Typography } from "antd";
import { useState } from "react";

import { useSystemConfig } from "../../shared/api/systemConfig";
import { CALC_METHOD_LABELS, formatVND } from "../../shared/utils/format";
import type { KhoanThuItem, PriceTier } from "./billingTypes";

interface Props {
  feesQuery: UseQueryResult<KhoanThuItem[]>;
  saveFeeMut: UseMutationResult<
    KhoanThuItem,
    unknown,
    {
      editingId?: number;
      ten_khoan_thu: string;
      loai: "BAT_BUOC" | "TU_NGUYEN";
      cach_tinh: string;
      loai_dich_vu?: string;
      don_gia_mac_dinh: number;
      don_vi?: string;
      tiers?: PriceTier[];
    }
  >;
  toggleFeeMut: UseMutationResult<unknown, unknown, { id: number; is_active: boolean }>;
}

export function FeesCatalogTab({ feesQuery, saveFeeMut, toggleFeeMut }: Props) {
  const sysCfg = useSystemConfig();
  const [feeModalOpen, setFeeModalOpen] = useState(false);
  const [editingFee, setEditingFee] = useState<KhoanThuItem | null>(null);
  const [feeForm] = Form.useForm();
  const watchCachTinh = Form.useWatch("cach_tinh", feeForm) ?? "CO_DINH";
  const watchLoai = Form.useWatch("loai", feeForm) ?? "BAT_BUOC";

  return (
    <>
      <Space style={{ marginBottom: 16 }}>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={() => {
            setEditingFee(null);
            feeForm.resetFields();
            feeForm.setFieldsValue({
              loai: "BAT_BUOC",
              cach_tinh: "CO_DINH",
              don_gia_mac_dinh: 0,
            });
            setFeeModalOpen(true);
          }}
        >
          Tạo khoản thu mới
        </Button>
      </Space>

      <Table<KhoanThuItem>
        rowKey="id"
        loading={feesQuery.isLoading}
        dataSource={feesQuery.data ?? []}
        pagination={false}
        columns={[
          { title: "Tên khoản thu", dataIndex: "ten_khoan_thu" },
          {
            title: "Loại",
            dataIndex: "loai",
            render: (v: string) => (
              <Tag color={v === "BAT_BUOC" ? "blue" : "purple"}>
                {v === "BAT_BUOC" ? "Bắt buộc" : "Tự nguyện"}
              </Tag>
            ),
          },
          {
            title: "Cách tính",
            dataIndex: "cach_tinh",
            render: (v: string) => CALC_METHOD_LABELS[v] ?? v,
          },
          {
            title: "Đơn giá mặc định",
            dataIndex: "don_gia_mac_dinh",
            render: (v: number, row) => `${formatVND(v)}${row.don_vi ? ` (${row.don_vi})` : ""}`,
          },
          {
            title: "Bậc giá",
            render: (_, r) => (r.tiers.length > 0 ? `${r.tiers.length} mức` : "—"),
          },
          {
            title: "Sử dụng",
            dataIndex: "is_active",
            render: (val: boolean, row) => (
              <Switch
                checked={val}
                onChange={(checked) => toggleFeeMut.mutate({ id: row.id, is_active: checked })}
              />
            ),
          },
          {
            title: "Thao tác",
            render: (_, row) => (
              <Button
                size="small"
                icon={<EditOutlined />}
                onClick={() => {
                  setEditingFee(row);
                  feeForm.setFieldsValue(row);
                  setFeeModalOpen(true);
                }}
              >
                Sửa giá
              </Button>
            ),
          },
        ]}
      />

      <Modal
        title={editingFee ? `Cập nhật ${editingFee.ten_khoan_thu}` : "Tạo khoản thu mới"}
        open={feeModalOpen}
        width={640}
        onCancel={() => {
          setFeeModalOpen(false);
          setEditingFee(null);
        }}
        onOk={() => feeForm.submit()}
        confirmLoading={saveFeeMut.isPending}
      >
        <Form
          form={feeForm}
          layout="vertical"
          onFinish={(v) => {
            saveFeeMut.mutate(
              { ...v, editingId: editingFee?.id },
              {
                onSuccess: () => {
                  setFeeModalOpen(false);
                  setEditingFee(null);
                  feeForm.resetFields();
                },
              }
            );
          }}
        >
          <Form.Item label="Tên khoản thu" name="ten_khoan_thu" rules={[{ required: true }]}>
            <Input placeholder={sysCfg.sample_fee_hint} />
          </Form.Item>
          {!editingFee && (
            <Space style={{ width: "100%" }} size={12}>
              <Form.Item label="Loại khoản thu" name="loai" rules={[{ required: true }]}>
                <Select
                  style={{ width: 180 }}
                  onChange={(val) => {
                    if (val === "TU_NGUYEN") {
                      feeForm.setFieldsValue({ cach_tinh: "TU_NGUYEN", don_gia_mac_dinh: 0 });
                    }
                  }}
                  options={[
                    { value: "BAT_BUOC", label: "Bắt buộc" },
                    { value: "TU_NGUYEN", label: "Tự nguyện" },
                  ]}
                />
              </Form.Item>
              <Form.Item label="Cách tính" name="cach_tinh" rules={[{ required: true }]}>
                <Select
                  style={{ width: 200 }}
                  disabled={watchLoai === "TU_NGUYEN"}
                  options={[
                    { value: "CO_DINH", label: "Cố định theo hộ" },
                    { value: "THEO_M2", label: "Theo diện tích (m²)" },
                    { value: "THEO_XE", label: "Theo loại xe" },
                    { value: "THEO_CHI_SO", label: "Theo chỉ số / gói" },
                    { value: "TU_NGUYEN", label: "Tự nguyện" },
                  ]}
                />
              </Form.Item>
              {watchCachTinh === "THEO_CHI_SO" && (
                <Form.Item label="Dịch vụ" name="loai_dich_vu" rules={[{ required: true }]}>
                  <Select
                    style={{ width: 140 }}
                    options={[
                      { value: "DIEN", label: "Điện" },
                      { value: "NUOC", label: "Nước" },
                      { value: "INTERNET", label: "Internet" },
                    ]}
                  />
                </Form.Item>
              )}
            </Space>
          )}
          <Space style={{ width: "100%" }} size={12}>
            <Form.Item label="Đơn giá mặc định (VNĐ)" name="don_gia_mac_dinh">
              <InputNumber min={0} style={{ width: 200 }} />
            </Form.Item>
            <Form.Item label="Đơn vị tính" name="don_vi">
              <Input placeholder="VNĐ/m2, VNĐ/tháng..." />
            </Form.Item>
          </Space>

          <Form.List name="tiers">
            {(fields, { add, remove }) => (
              <>
                <Typography.Text strong>Bảng giá chi tiết / Bậc thang (nếu có):</Typography.Text>
                {fields.map(({ key, name }) => (
                  <Space key={key} style={{ display: "flex", marginTop: 8 }} align="baseline">
                    <Form.Item name={[name, "doi_tuong"]}>
                      <Input placeholder="Đối tượng (XE_MAY...)" style={{ width: 140 }} />
                    </Form.Item>
                    <Form.Item name={[name, "bac_tu"]}>
                      <InputNumber min={0} placeholder="Từ" style={{ width: 80 }} />
                    </Form.Item>
                    <Form.Item name={[name, "bac_den"]}>
                      <InputNumber min={0} placeholder="Đến" style={{ width: 80 }} />
                    </Form.Item>
                    <Form.Item name={[name, "don_gia"]} rules={[{ required: true }]}>
                      <InputNumber min={0} placeholder="Đơn giá" style={{ width: 130 }} />
                    </Form.Item>
                    <Button onClick={() => remove(name)}>Xóa</Button>
                  </Space>
                ))}
                <div style={{ marginTop: 8 }}>
                  <Button type="dashed" onClick={() => add({ bac_tu: 0, don_gia: 0 })}>
                    + Thêm bậc / mức giá
                  </Button>
                </div>
              </>
            )}
          </Form.List>
        </Form>
      </Modal>
    </>
  );
}
