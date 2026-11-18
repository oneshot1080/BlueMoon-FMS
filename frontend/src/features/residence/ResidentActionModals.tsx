import type { UseMutationResult } from "@tanstack/react-query";
import { DatePicker, Form, Input, Modal, Select, Space } from "antd";
import dayjs from "dayjs";
import { useEffect } from "react";

import { RESIDENT_STATUS_LABELS } from "../../shared/utils/format";
import type { ResidentEditable } from "./residenceTypes";

interface Props {
  addResOpen: boolean;
  onCloseAddRes: () => void;
  createResMut: UseMutationResult<
    unknown,
    unknown,
    {
      ho_ten: string;
      ngay_sinh: dayjs.Dayjs;
      gioi_tinh: string;
      so_cccd?: string;
      quan_he_chu_ho?: string;
      email_lien_he?: string;
      trang_thai: string;
    }
  >;

  editResTarget: ResidentEditable | null;
  onCloseEditRes: () => void;
  updateResMut: UseMutationResult<
    unknown,
    unknown,
    {
      id: number;
      ho_ten?: string;
      ngay_sinh?: dayjs.Dayjs;
      gioi_tinh?: string;
      so_cccd?: string;
      update_cccd?: boolean;
      quan_he_chu_ho?: string;
      email_lien_he?: string;
      trang_thai?: string;
      ly_do?: string;
    }
  >;
}

export function ResidentActionModals({
  addResOpen,
  onCloseAddRes,
  createResMut,
  editResTarget,
  onCloseEditRes,
  updateResMut,
}: Props) {
  const [addResForm] = Form.useForm();
  const [editResForm] = Form.useForm();

  useEffect(() => {
    if (editResTarget) {
      editResForm.setFieldsValue({
        ho_ten: editResTarget.ho_ten,
        ngay_sinh: dayjs(editResTarget.ngay_sinh),
        gioi_tinh: editResTarget.gioi_tinh,
        so_cccd: editResTarget.so_cccd ?? "",
        quan_he_chu_ho: editResTarget.quan_he_chu_ho ?? "",
        email_lien_he: editResTarget.email_lien_he ?? "",
        trang_thai: editResTarget.trang_thai,
        ly_do: "",
      });
    }
  }, [editResTarget, editResForm]);

  return (
    <>
      <Modal
        title="Thêm nhân khẩu vào hộ"
        open={addResOpen}
        onCancel={onCloseAddRes}
        onOk={() => addResForm.submit()}
        confirmLoading={createResMut.isPending}
      >
        <Form
          form={addResForm}
          layout="vertical"
          initialValues={{ gioi_tinh: "NAM", trang_thai: "THUONG_TRU", quan_he_chu_ho: "Thành viên" }}
          onFinish={(v) =>
            createResMut.mutate(v, {
              onSuccess: () => {
                onCloseAddRes();
                addResForm.resetFields();
              },
            })
          }
        >
          <Form.Item label="Họ tên" name="ho_ten" rules={[{ required: true, min: 2 }]}>
            <Input />
          </Form.Item>
          <Space style={{ width: "100%" }} size={12}>
            <Form.Item label="Ngày sinh" name="ngay_sinh" rules={[{ required: true }]}>
              <DatePicker format="DD/MM/YYYY" />
            </Form.Item>
            <Form.Item label="Giới tính" name="gioi_tinh" rules={[{ required: true }]}>
              <Select
                style={{ width: 120 }}
                options={[
                  { value: "NAM", label: "Nam" },
                  { value: "NU", label: "Nữ" },
                  { value: "KHAC", label: "Khác" },
                ]}
              />
            </Form.Item>
          </Space>
          <Form.Item label="Quan hệ với chủ hộ" name="quan_he_chu_ho">
            <Input placeholder="Vợ / Chồng / Con / Thành viên" />
          </Form.Item>
          <Form.Item label="Số CCCD (12 chữ số, để trống nếu là trẻ em)" name="so_cccd">
            <Input maxLength={12} placeholder="001099012345" />
          </Form.Item>
          <Form.Item label="Email liên hệ" name="email_lien_he">
            <Input type="email" />
          </Form.Item>
          <Form.Item label="Trạng thái cư trú" name="trang_thai" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "THUONG_TRU", label: "Thường trú" },
                { value: "TAM_TRU", label: "Tạm trú" },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`Cập nhật nhân khẩu (${editResTarget?.ho_ten ?? ""})`}
        open={editResTarget !== null}
        onCancel={onCloseEditRes}
        onOk={() => editResForm.submit()}
        confirmLoading={updateResMut.isPending}
      >
        <Form
          form={editResForm}
          layout="vertical"
          onFinish={(v) =>
            editResTarget &&
            updateResMut.mutate(
              {
                id: editResTarget.id,
                ...v,
                update_cccd: (v.so_cccd ?? "") !== (editResTarget.so_cccd ?? ""),
              },
              {
                onSuccess: () => {
                  onCloseEditRes();
                  editResForm.resetFields();
                },
              }
            )
          }
        >
          <Form.Item label="Họ tên" name="ho_ten" rules={[{ required: true, min: 2 }]}>
            <Input />
          </Form.Item>
          <Space style={{ width: "100%" }} size={12}>
            <Form.Item label="Ngày sinh" name="ngay_sinh" rules={[{ required: true }]}>
              <DatePicker format="DD/MM/YYYY" />
            </Form.Item>
            <Form.Item label="Giới tính" name="gioi_tinh" rules={[{ required: true }]}>
              <Select
                style={{ width: 120 }}
                options={[
                  { value: "NAM", label: "Nam" },
                  { value: "NU", label: "Nữ" },
                  { value: "KHAC", label: "Khác" },
                ]}
              />
            </Form.Item>
          </Space>
          <Form.Item label="Quan hệ với chủ hộ" name="quan_he_chu_ho">
            <Input />
          </Form.Item>
          <Form.Item label="Số CCCD (12 chữ số)" name="so_cccd">
            <Input maxLength={12} />
          </Form.Item>
          <Form.Item label="Trạng thái cư trú" name="trang_thai">
            <Select
              options={Object.entries(RESIDENT_STATUS_LABELS).map(([k, v]) => ({
                value: k,
                label: v.label,
              }))}
            />
          </Form.Item>
          <Form.Item label="Lý do biến động (khi chuyển đi / khai tử)" name="ly_do">
            <Input placeholder="Chuyển sang địa phương khác..." />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}
