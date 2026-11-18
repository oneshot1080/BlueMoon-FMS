import {
  DownloadOutlined,
  EyeOutlined,
  LockOutlined,
  MailOutlined,
  PlusOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import {
  Alert,
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  Upload,
} from "antd";
import type dayjs from "dayjs";
import { useState } from "react";

import { useSystemConfig } from "../../shared/api/systemConfig";
import {
  CALC_METHOD_LABELS,
  REMINDER_STATUS_LABELS,
  downloadAuthenticatedBlob,
  formatDateVN,
  formatVND,
} from "../../shared/utils/format";
import type { DotThuItem, KhoanThuItem } from "./billingTypes";
import { usePeriodDetailData } from "./useBillingData";

interface Props {
  feesQuery: UseQueryResult<KhoanThuItem[]>;
  periodsQuery: UseQueryResult<DotThuItem[]>;
  createPeriodMut: UseMutationResult<
    { data: { dot_thu: DotThuItem; created_debts: number } },
    unknown,
    {
      ten_dot: string;
      ky_thang?: string;
      range: [dayjs.Dayjs, dayjs.Dayjs];
      khoan_thu_ids: number[];
    }
  >;
  lockPeriodMut: UseMutationResult<unknown, unknown, number>;
  onNavigateToPay: (dotThuId: number | undefined, hoKhauId: number) => void;
}

export function BillingCyclesTab({
  feesQuery,
  periodsQuery,
  createPeriodMut,
  lockPeriodMut,
  onNavigateToPay,
}: Props) {
  const sysCfg = useSystemConfig();
  const [dotModalOpen, setDotModalOpen] = useState(false);
  const [selectedDotId, setSelectedDotId] = useState<number | null>(null);
  const [dotForm] = Form.useForm();
  const [reminderDot, setReminderDot] = useState<DotThuItem | null>(null);
  const [openingDebtOpen, setOpeningDebtOpen] = useState(false);
  const [openingDebtFile, setOpeningDebtFile] = useState<File | null>(null);
  const [openingDebtMsg, setOpeningDebtMsg] = useState<string | null>(null);

  const { periodDetailQuery, remindersQuery, triggerRemindMut, openingDebtMut } =
    usePeriodDetailData(selectedDotId, reminderDot?.id ?? null);

  return (
    <>
      <Space wrap style={{ marginBottom: 16 }}>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={() => {
            dotForm.resetFields();
            setDotModalOpen(true);
          }}
        >
          Mở đợt thu mới
        </Button>
        <Button
          icon={<UploadOutlined />}
          onClick={() => {
            setOpeningDebtFile(null);
            setOpeningDebtMsg(null);
            setOpeningDebtOpen(true);
          }}
        >
          Nhập tồn đầu kỳ
        </Button>
        <Button
          icon={<DownloadOutlined />}
          onClick={() =>
            void downloadAuthenticatedBlob("/bao-cao/thu-phi.xlsx", "BaoCao_ThuPhi_BlueMoon.xlsx")
          }
        >
          Xuất Excel
        </Button>
        <Button
          icon={<DownloadOutlined />}
          onClick={() =>
            void downloadAuthenticatedBlob("/bao-cao/thu-phi.pdf", "BaoCao_ThuPhi_BlueMoon.pdf")
          }
        >
          Xuất PDF
        </Button>
      </Space>

      <Table<DotThuItem>
        rowKey="id"
        loading={periodsQuery.isLoading}
        dataSource={periodsQuery.data ?? []}
        pagination={false}
        columns={[
          { title: "Tên đợt thu", dataIndex: "ten_dot" },
          { title: "Kỳ tháng", dataIndex: "ky_thang", render: (v) => v ?? "—" },
          {
            title: "Thời gian thu",
            render: (_, r) => `${formatDateVN(r.ngay_bat_dau)} – ${formatDateVN(r.han_nop)}`,
          },
          {
            title: "Trạng thái",
            dataIndex: "trang_thai",
            render: (v: string) => (
              <Tag color={v === "DANG_THU" ? "green" : "default"}>
                {v === "DANG_THU" ? "Đang thu" : "Đã khóa sổ"}
              </Tag>
            ),
          },
          {
            title: "Thao tác",
            render: (_, row) => (
              <Space>
                <Button size="small" icon={<EyeOutlined />} onClick={() => setSelectedDotId(row.id)}>
                  Chi tiết &amp; Công nợ
                </Button>
                {row.trang_thai === "DANG_THU" && (
                  <>
                    <Button
                      size="small"
                      icon={<MailOutlined />}
                      onClick={() => setReminderDot(row)}
                    >
                      Nhắc nợ
                    </Button>
                    <Popconfirm
                      title="Khóa sổ đợt thu này? Sau khi khóa không thể thu thêm hoặc hủy phiếu."
                      onConfirm={() => lockPeriodMut.mutate(row.id)}
                    >
                      <Button size="small" icon={<LockOutlined />}>
                        Khóa sổ
                      </Button>
                    </Popconfirm>
                  </>
                )}
              </Space>
            ),
          },
        ]}
      />

      <Modal
        title="Mở đợt thu mới"
        open={dotModalOpen}
        onCancel={() => setDotModalOpen(false)}
        onOk={() => dotForm.submit()}
        confirmLoading={createPeriodMut.isPending}
      >
        <Form
          form={dotForm}
          layout="vertical"
          onFinish={(v) =>
            createPeriodMut.mutate(v, {
              onSuccess: () => {
                setDotModalOpen(false);
                dotForm.resetFields();
              },
            })
          }
        >
          <Form.Item label="Tên đợt thu" name="ten_dot" rules={[{ required: true }]}>
            <Input placeholder="Đợt thu tháng 11/2026" />
          </Form.Item>
          <Form.Item label="Kỳ tháng (tùy chọn)" name="ky_thang">
            <Input placeholder={`VD: ${sysCfg.sample_period_hint}`} />
          </Form.Item>
          <Form.Item label="Ngày bắt đầu – Hạn nộp" name="range" rules={[{ required: true }]}>
            <DatePicker.RangePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Chọn khoản thu áp dụng" name="khoan_thu_ids" rules={[{ required: true }]}>
            <Select
              mode="multiple"
              optionFilterProp="label"
              options={(feesQuery.data ?? [])
                .filter((f) => f.is_active)
                .map((f) => ({
                  value: f.id,
                  label: `${f.ten_khoan_thu} (${f.loai === "BAT_BUOC" ? "Bắt buộc" : "Tự nguyện"})`,
                }))}
            />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title={`Chi tiết ${periodDetailQuery.data?.dot_thu.ten_dot ?? ""}`}
        open={selectedDotId !== null}
        width={820}
        onClose={() => setSelectedDotId(null)}
      >
        {periodDetailQuery.data && (
          <>
            <Descriptions size="small" bordered column={2} style={{ marginBottom: 16 }}>
              <Descriptions.Item label="Kỳ tháng">
                {periodDetailQuery.data.dot_thu.ky_thang ?? "—"}
              </Descriptions.Item>
              <Descriptions.Item label="Trạng thái">
                <Tag
                  color={periodDetailQuery.data.dot_thu.trang_thai === "DANG_THU" ? "green" : "default"}
                >
                  {periodDetailQuery.data.dot_thu.trang_thai === "DANG_THU"
                    ? "Đang thu"
                    : "Đã khóa sổ"}
                </Tag>
              </Descriptions.Item>
            </Descriptions>

            <Typography.Title level={3} style={{ fontSize: 15 }}>
              Đơn giá áp dụng trong đợt
            </Typography.Title>
            <Table
              size="small"
              rowKey="khoan_thu_id"
              pagination={false}
              style={{ marginBottom: 20 }}
              dataSource={periodDetailQuery.data.items}
              columns={[
                { title: "Khoản thu", dataIndex: "ten_khoan_thu" },
                {
                  title: "Loại",
                  dataIndex: "loai",
                  render: (v: string) => (v === "BAT_BUOC" ? "Bắt buộc" : "Tự nguyện"),
                },
                {
                  title: "Cách tính",
                  dataIndex: "cach_tinh",
                  render: (v: string) => CALC_METHOD_LABELS[v] ?? v,
                },
                { title: "Đơn giá áp dụng", dataIndex: "don_gia_ap_dung", render: formatVND },
              ]}
            />

            <Typography.Title level={3} style={{ fontSize: 15 }}>
              Danh sách công nợ phát sinh ({periodDetailQuery.data.debts.length})
            </Typography.Title>
            <Table
              size="small"
              rowKey="cong_no_id"
              pagination={{ pageSize: 10 }}
              dataSource={periodDetailQuery.data.debts}
              columns={[
                { title: "Căn hộ", dataIndex: "ma_can_ho" },
                { title: "Khoản thu", dataIndex: "ten_khoan_thu" },
                { title: "Phải nộp", dataIndex: "so_tien_phai_nop", render: formatVND },
                { title: "Đã nộp", dataIndex: "so_tien_da_nop", render: formatVND },
                { title: "Còn lại", dataIndex: "con_lai", render: formatVND },
                {
                  title: "Thao tác",
                  render: (_, row) =>
                    row.con_lai > 0 && periodDetailQuery.data?.dot_thu.trang_thai === "DANG_THU" ? (
                      <Button
                        size="small"
                        onClick={() => {
                          const targetDotId = periodDetailQuery.data?.dot_thu.id;
                          setSelectedDotId(null);
                          onNavigateToPay(targetDotId, row.ho_khau_id);
                        }}
                      >
                        Thu tiền
                      </Button>
                    ) : (
                      "—"
                    ),
                },
              ]}
            />
          </>
        )}
      </Drawer>

      <Modal
        title={`Nhắc nợ Email – ${reminderDot?.ten_dot ?? ""}`}
        open={reminderDot !== null}
        width={680}
        onCancel={() => setReminderDot(null)}
        footer={[
          <Button key="close" onClick={() => setReminderDot(null)}>
            Đóng
          </Button>,
          <Button
            key="send"
            type="primary"
            icon={<MailOutlined />}
            loading={triggerRemindMut.isPending}
            onClick={() => reminderDot && triggerRemindMut.mutate(reminderDot.id)}
          >
            Kích hoạt gửi nhắc nợ
          </Button>,
        ]}
      >
        <Table
          size="small"
          rowKey="id"
          loading={remindersQuery.isLoading}
          dataSource={remindersQuery.data ?? []}
          pagination={{ pageSize: 6 }}
          columns={[
            { title: "Email nhận", dataIndex: "email_nhan" },
            { title: "Số nợ nhắc", dataIndex: "tong_no_nhac", render: formatVND },
            {
              title: "Trạng thái",
              dataIndex: "trang_thai",
              render: (v: string) => {
                const info = REMINDER_STATUS_LABELS[v] ?? { label: v, color: "default" };
                return <Tag color={info.color}>{info.label}</Tag>;
              },
            },
            { title: "Thời điểm", dataIndex: "thoi_diem_gui", render: formatDateVN },
          ]}
        />
      </Modal>

      <Modal
        title="Nhập công nợ tồn đầu kỳ từ Excel"
        open={openingDebtOpen}
        onCancel={() => setOpeningDebtOpen(false)}
        footer={null}
      >
        <Upload
          accept=".xlsx"
          maxCount={1}
          beforeUpload={(f) => {
            setOpeningDebtFile(f);
            setOpeningDebtMsg(null);
            return false;
          }}
        >
          <Button icon={<UploadOutlined />}>Chọn tệp Excel tồn đầu kỳ</Button>
        </Upload>
        <Space style={{ marginTop: 16, marginBottom: 12 }}>
          <Button
            disabled={!openingDebtFile}
            loading={openingDebtMut.isPending}
            onClick={() =>
              openingDebtFile &&
              openingDebtMut.mutate(
                { file: openingDebtFile, dryRun: true },
                {
                  onSuccess: (r) => {
                    if (r.errors.length > 0) {
                      setOpeningDebtMsg(`Lỗi dòng ${r.errors[0].row_number}: ${r.errors[0].message}`);
                    } else {
                      setOpeningDebtMsg(
                        `Kiểm tra hợp lệ ${r.imported_count} hộ tồn đầu kỳ (chưa lưu vào hệ thống).`
                      );
                    }
                  },
                }
              )
            }
          >
            Kiểm tra dữ liệu trước
          </Button>
          <Button
            type="primary"
            disabled={!openingDebtFile}
            loading={openingDebtMut.isPending}
            onClick={() =>
              openingDebtFile &&
              openingDebtMut.mutate(
                { file: openingDebtFile, dryRun: false },
                {
                  onSuccess: (r) => {
                    if (r.errors.length > 0) {
                      setOpeningDebtMsg(`Lỗi dòng ${r.errors[0].row_number}: ${r.errors[0].message}`);
                    } else if (r.committed) {
                      setOpeningDebtMsg(`Đã tạo đợt Công nợ tồn đầu kỳ với ${r.imported_count} hộ.`);
                    }
                  },
                }
              )
            }
          >
            Chốt công nợ đầu kỳ
          </Button>
        </Space>
        {openingDebtMsg && <Alert type="info" showIcon message={openingDebtMsg} />}
      </Modal>
    </>
  );
}
