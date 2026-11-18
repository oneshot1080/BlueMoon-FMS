import type { UseMutationResult } from "@tanstack/react-query";
import { Checkbox, DatePicker, Form, type FormInstance, Input, Modal, Radio, Select, Space } from "antd";
import dayjs from "dayjs";
import { useEffect } from "react";

import type { CanHoOption, ResidentOption, TamTruItem } from "./useTempResidenceData";

interface Props {
  createOpen: boolean;
  onCloseCreate: () => void;
  form: FormInstance;
  watchLoai: string;
  watchCreateNk: boolean;
  apartments: CanHoOption[];
  activeResidents: ResidentOption[];
  createMut: UseMutationResult<
    unknown,
    unknown,
    {
      loai: "TAM_TRU" | "TAM_VANG";
      can_ho_id?: number;
      nhan_khau_id?: number;
      ho_ten_khach?: string;
      so_cccd_khach?: string;
      range: [dayjs.Dayjs, dayjs.Dayjs];
      ly_do?: string;
      create_nhan_khau?: boolean;
      ngay_sinh_khach?: dayjs.Dayjs;
      gioi_tinh_khach?: string;
    }
  >;

  extendTarget: TamTruItem | null;
  onCloseExtend: () => void;
  updateMut: UseMutationResult<
    unknown,
    unknown,
    { id: number; den_ngay?: string; ly_do?: string; trang_thai?: string }
  >;
}

export function TempResidenceModals({
  createOpen,
  onCloseCreate,
  form,
  watchLoai,
  watchCreateNk,
  apartments,
  activeResidents,
  createMut,
  extendTarget,
  onCloseExtend,
  updateMut,
}: Props) {
  const [extendForm] = Form.useForm();

  useEffect(() => {
    if (extendTarget) {
      extendForm.setFieldsValue({
        den_ngay: dayjs(extendTarget.den_ngay),
        ly_do: extendTarget.ly_do ?? "",
      });
    }
  }, [extendTarget, extendForm]);

  return (
    <>
      <Modal
        title="Đăng ký Tạm trú / Tạm vắng"
        open={createOpen}
        onCancel={onCloseCreate}
        onOk={() => form.submit()}
        confirmLoading={createMut.isPending}
      >
        <Form
          form={form}
          layout="vertical"
          initialValues={{ loai: "TAM_TRU", create_nhan_khau: false, gioi_tinh_khach: "NAM" }}
          onFinish={(v) =>
            createMut.mutate(v, {
              onSuccess: () => {
                onCloseCreate();
                form.resetFields();
              },
            })
          }
        >
          <Form.Item label="Loại hồ sơ" name="loai" rules={[{ required: true }]}>
            <Radio.Group
              options={[
                { value: "TAM_TRU", label: "Tạm trú (khách / người thuê)" },
                { value: "TAM_VANG", label: "Tạm vắng (cư dân)" },
              ]}
            />
          </Form.Item>

          {watchLoai === "TAM_VANG" ? (
            <Form.Item
              label="Chọn nhân khẩu tạm vắng"
              name="nhan_khau_id"
              rules={[{ required: true, message: "Vui lòng chọn nhân khẩu." }]}
            >
              <Select
                showSearch
                optionFilterProp="label"
                placeholder="Chọn cư dân thường trú"
                options={activeResidents.map((r) => ({
                  value: r.id,
                  label: `${r.ho_ten} (${r.ma_can_ho})`,
                }))}
              />
            </Form.Item>
          ) : (
            <>
              <Form.Item
                label="Căn hộ liên quan"
                name="can_ho_id"
                rules={[{ required: true, message: "Chọn căn hộ." }]}
              >
                <Select
                  showSearch
                  optionFilterProp="label"
                  options={apartments.map((a) => ({ value: a.id, label: a.ma_can_ho }))}
                />
              </Form.Item>
              <Form.Item
                label="Họ tên người tạm trú"
                name="ho_ten_khach"
                rules={[{ required: true, min: 2, message: "Nhập họ tên." }]}
              >
                <Input placeholder="Nguyễn Văn Khách" />
              </Form.Item>
              <Form.Item label="Số CCCD (12 chữ số)" name="so_cccd_khach">
                <Input maxLength={12} placeholder="001095007788" />
              </Form.Item>
              <Form.Item name="create_nhan_khau" valuePropName="checked">
                <Checkbox>
                  Người thuê dài hạn (tính vào danh sách nhân khẩu cư trú)
                </Checkbox>
              </Form.Item>
              {watchCreateNk && (
                <Space style={{ width: "100%" }} size={12}>
                  <Form.Item
                    label="Ngày sinh"
                    name="ngay_sinh_khach"
                    rules={[{ required: true, message: "Chọn ngày sinh." }]}
                  >
                    <DatePicker format="DD/MM/YYYY" />
                  </Form.Item>
                  <Form.Item
                    label="Giới tính"
                    name="gioi_tinh_khach"
                    rules={[{ required: true }]}
                  >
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
              )}
            </>
          )}

          <Form.Item
            label="Từ ngày – Đến ngày"
            name="range"
            rules={[{ required: true, message: "Chọn khoảng thời gian." }]}
          >
            <DatePicker.RangePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Lý do" name="ly_do">
            <Input placeholder="Thuê căn hộ / Công tác..." />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`Gia hạn hồ sơ (${extendTarget?.ho_ten_khach ?? ""})`}
        open={extendTarget !== null}
        onCancel={onCloseExtend}
        onOk={() => extendForm.submit()}
        confirmLoading={updateMut.isPending}
      >
        <Form
          form={extendForm}
          layout="vertical"
          onFinish={(v) =>
            extendTarget &&
            updateMut.mutate(
              {
                id: extendTarget.id,
                den_ngay: v.den_ngay.format("YYYY-MM-DD"),
                ly_do: v.ly_do || undefined,
              },
              {
                onSuccess: () => {
                  onCloseExtend();
                  extendForm.resetFields();
                },
              }
            )
          }
        >
          <Form.Item label="Đến ngày mới" name="den_ngay" rules={[{ required: true }]}>
            <DatePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Lý do cập nhật" name="ly_do">
            <Input />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}
