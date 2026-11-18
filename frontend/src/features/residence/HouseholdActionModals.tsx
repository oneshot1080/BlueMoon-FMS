import type { UseMutationResult } from "@tanstack/react-query";
import { DatePicker, Form, Input, InputNumber, Modal, Select } from "antd";
import dayjs from "dayjs";

import { useSystemConfig } from "../../shared/api/systemConfig";
import type { CanHoItem, HoKhauDetail } from "./residenceTypes";

interface Props {
  aptModalOpen: boolean;
  onCloseAptModal: () => void;
  createAptMut: UseMutationResult<
    unknown,
    unknown,
    { ma_can_ho: string; tang: number; dien_tich_m2: number }
  >;

  hkModalOpen: boolean;
  onCloseHkModal: () => void;
  createHkMut: UseMutationResult<
    unknown,
    unknown,
    {
      can_ho_id: number;
      ngay_lap: dayjs.Dayjs;
      ghi_chu?: string;
      ho_ten: string;
      ngay_sinh: dayjs.Dayjs;
      gioi_tinh: string;
      so_cccd?: string;
      email_lien_he?: string;
    }
  >;

  changeHeadOpen: boolean;
  onCloseChangeHead: () => void;
  changeHeadMut: UseMutationResult<unknown, unknown, { new_chu_ho_id: number; ly_do?: string }>;

  splitOpen: boolean;
  onCloseSplit: () => void;
  splitHkMut: UseMutationResult<
    unknown,
    unknown,
    {
      target_can_ho_id: number;
      member_ids: number[];
      new_chu_ho_id: number;
      ngay_lap: dayjs.Dayjs;
    }
  >;

  emptyApartments: CanHoItem[];
  detail: HoKhauDetail | undefined;
}

export function HouseholdActionModals({
  aptModalOpen,
  onCloseAptModal,
  createAptMut,
  hkModalOpen,
  onCloseHkModal,
  createHkMut,
  changeHeadOpen,
  onCloseChangeHead,
  changeHeadMut,
  splitOpen,
  onCloseSplit,
  splitHkMut,
  emptyApartments,
  detail,
}: Props) {
  const sysCfg = useSystemConfig();
  const [aptForm] = Form.useForm();
  const [hkForm] = Form.useForm();
  const [headForm] = Form.useForm();
  const [splitForm] = Form.useForm();

  return (
    <>
      <Modal
        title="Thêm căn hộ mới"
        open={aptModalOpen}
        onCancel={onCloseAptModal}
        onOk={() => aptForm.submit()}
        confirmLoading={createAptMut.isPending}
      >
        <Form
          form={aptForm}
          layout="vertical"
          onFinish={(v) =>
            createAptMut.mutate(v, {
              onSuccess: () => {
                onCloseAptModal();
                aptForm.resetFields();
              },
            })
          }
        >
          <Form.Item label="Mã căn hộ" name="ma_can_ho" rules={[{ required: true }]}>
            <Input placeholder={sysCfg.sample_apartment_code} />
          </Form.Item>
          <Form.Item label="Tầng" name="tang" rules={[{ required: true }]}>
            <InputNumber min={1} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Diện tích (m²)" name="dien_tich_m2" rules={[{ required: true }]}>
            <InputNumber min={10} step={0.5} style={{ width: "100%" }} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="Lập hộ khẩu mới kèm Chủ hộ"
        open={hkModalOpen}
        onCancel={onCloseHkModal}
        onOk={() => hkForm.submit()}
        confirmLoading={createHkMut.isPending}
      >
        <Form
          form={hkForm}
          layout="vertical"
          initialValues={{ ngay_lap: dayjs(), gioi_tinh: "NAM" }}
          onFinish={(v) =>
            createHkMut.mutate(v, {
              onSuccess: () => {
                onCloseHkModal();
                hkForm.resetFields();
              },
            })
          }
        >
          <Form.Item label="Căn hộ trống" name="can_ho_id" rules={[{ required: true }]}>
            <Select
              placeholder="Chọn căn hộ chưa có hộ khẩu hiệu lực"
              options={emptyApartments.map((a) => ({
                value: a.id,
                label: `${a.ma_can_ho} (${a.dien_tich_m2} m²)`,
              }))}
            />
          </Form.Item>
          <Form.Item label="Ngày lập hộ" name="ngay_lap" rules={[{ required: true }]}>
            <DatePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Họ tên chủ hộ" name="ho_ten" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item label="Ngày sinh chủ hộ" name="ngay_sinh" rules={[{ required: true }]}>
            <DatePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Giới tính" name="gioi_tinh" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "NAM", label: "Nam" },
                { value: "NU", label: "Nữ" },
                { value: "KHAC", label: "Khác" },
              ]}
            />
          </Form.Item>
          <Form.Item label="Số CCCD (12 chữ số)" name="so_cccd">
            <Input maxLength={12} placeholder="001099012345" />
          </Form.Item>
          <Form.Item label="Email liên hệ nhận nhắc nợ" name="email_lien_he">
            <Input type="email" />
          </Form.Item>
          <Form.Item label="Ghi chú" name="ghi_chu">
            <Input />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="Đổi chủ hộ (DOI_CHU_HO)"
        open={changeHeadOpen}
        onCancel={onCloseChangeHead}
        onOk={() => headForm.submit()}
        confirmLoading={changeHeadMut.isPending}
      >
        <Form
          form={headForm}
          layout="vertical"
          onFinish={(v) =>
            changeHeadMut.mutate(v, {
              onSuccess: () => {
                onCloseChangeHead();
                headForm.resetFields();
              },
            })
          }
        >
          <Form.Item label="Chủ hộ mới" name="new_chu_ho_id" rules={[{ required: true }]}>
            <Select
              options={(detail?.nhan_khau ?? []).map((m) => ({
                value: m.id,
                label: `${m.ho_ten} (${m.quan_he_chu_ho ?? ""})`,
              }))}
            />
          </Form.Item>
          <Form.Item label="Lý do" name="ly_do">
            <Input />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="Tách hộ sang căn hộ trống (TACH_HO)"
        open={splitOpen}
        onCancel={onCloseSplit}
        onOk={() => splitForm.submit()}
        confirmLoading={splitHkMut.isPending}
      >
        <Form
          form={splitForm}
          layout="vertical"
          initialValues={{ ngay_lap: dayjs() }}
          onFinish={(v) =>
            splitHkMut.mutate(v, {
              onSuccess: () => {
                onCloseSplit();
                splitForm.resetFields();
              },
            })
          }
        >
          <Form.Item label="Căn hộ đích (đang trống)" name="target_can_ho_id" rules={[{ required: true }]}>
            <Select
              options={emptyApartments.map((a) => ({
                value: a.id,
                label: `${a.ma_can_ho} (${a.dien_tich_m2} m²)`,
              }))}
            />
          </Form.Item>
          <Form.Item label="Nhân khẩu chuyển sang hộ mới" name="member_ids" rules={[{ required: true }]}>
            <Select
              mode="multiple"
              options={(detail?.nhan_khau ?? [])
                .filter((m) => m.id !== detail?.chu_ho_id)
                .map((m) => ({ value: m.id, label: m.ho_ten }))}
            />
          </Form.Item>
          <Form.Item
            label="Chủ hộ mới (thuộc danh sách trên)"
            name="new_chu_ho_id"
            rules={[{ required: true }]}
          >
            <Select
              options={(detail?.nhan_khau ?? [])
                .filter((m) => m.id !== detail?.chu_ho_id)
                .map((m) => ({ value: m.id, label: m.ho_ten }))}
            />
          </Form.Item>
          <Form.Item label="Ngày lập hộ mới" name="ngay_lap" rules={[{ required: true }]}>
            <DatePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}
