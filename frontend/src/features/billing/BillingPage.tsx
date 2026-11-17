import {
  CloseCircleOutlined,
  DollarOutlined,
  DownloadOutlined,
  EditOutlined,
  EyeOutlined,
  LockOutlined,
  MailOutlined,
  PlusOutlined,
  PrinterOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import dayjs from "dayjs";
import { useState } from "react";

import { apiClient } from "../../app/apiClient";
import { useSystemConfig } from "../../shared/api/systemConfig";
import {
  CALC_METHOD_LABELS,
  REMINDER_STATUS_LABELS,
  downloadAuthenticatedBlob,
  formatDateVN,
  formatVND,
  getApiErrorMessage,
} from "../../shared/utils/format";
import { type PhieuThuDetail, PrintableReceiptModal } from "./PrintableReceiptModal";
import { VehiclesAndMetersTab } from "./VehiclesAndMetersTab";

interface PriceTier {
  id?: number;
  doi_tuong: string | null;
  bac_tu: number;
  bac_den: number | null;
  don_gia: number;
}

interface KhoanThuItem {
  id: number;
  ten_khoan_thu: string;
  loai: "BAT_BUOC" | "TU_NGUYEN";
  cach_tinh: string;
  loai_dich_vu: string | null;
  don_gia_mac_dinh: number;
  don_vi: string | null;
  is_active: boolean;
  tiers: PriceTier[];
}

interface DotThuItem {
  id: number;
  ten_dot: string;
  ky_thang: string | null;
  ngay_bat_dau: string;
  han_nop: string;
  trang_thai: "DANG_THU" | "DA_KHOA";
}

interface DotThuDetail {
  dot_thu: DotThuItem;
  items: Array<{
    khoan_thu_id: number;
    ten_khoan_thu: string;
    loai: string;
    cach_tinh: string;
    don_gia_ap_dung: number;
  }>;
  debts: Array<{
    cong_no_id: number;
    ho_khau_id: number;
    ma_ho_khau: string;
    ma_can_ho: string;
    khoan_thu_id: number;
    ten_khoan_thu: string;
    so_tien_phai_nop: number;
    so_tien_da_nop: number;
    con_lai: number;
    trang_thai: string;
  }>;
}

interface HoKhauOption {
  id: number;
  ma_ho_khau: string;
  ma_can_ho: string;
  ten_chu_ho: string | null;
}

interface HouseholdDebtSummary {
  ho_khau_id: number;
  ma_ho_khau: string;
  ma_can_ho: string;
  ten_chu_ho: string | null;
  target_dot_thu_id: number | null;
  total_remaining: number;
  current_debts: Array<{
    cong_no_id: number;
    dot_thu_id: number;
    ten_dot: string;
    ten_khoan_thu: string;
    so_tien_phai_nop: number;
    so_tien_da_nop: number;
    con_lai: number;
    trang_thai: string;
  }>;
  previous_debts: Array<{
    cong_no_id: number;
    dot_thu_id: number;
    ten_dot: string;
    ten_khoan_thu: string;
    so_tien_phai_nop: number;
    so_tien_da_nop: number;
    con_lai: number;
    trang_thai: string;
  }>;
  voluntary_items: Array<{
    khoan_thu_id: number;
    ten_khoan_thu: string;
    don_vi: string | null;
  }>;
}

interface PhieuThuSummary {
  id: number;
  ma_phieu_thu: string;
  dot_thu_id: number;
  ten_dot: string;
  ho_khau_id: number;
  ma_ho_khau: string;
  ma_can_ho: string;
  tong_tien_nop: number;
  hinh_thuc_nop: string;
  ngay_nop: string;
  trang_thai: string;
  ly_do_huy: string | null;
}

const DEBT_STATUS_MAP: Record<string, { label: string; color: string }> = {
  CHUA_NOP: { label: "Chưa nộp", color: "red" },
  NOP_MOT_PHAN: { label: "Nộp một phần", color: "orange" },
  DA_DU: { label: "Đã đủ", color: "green" },
};

export function BillingPage() {
  const qc = useQueryClient();
  const sysCfg = useSystemConfig();
  const [activeTab, setActiveTab] = useState("fees");

  // SC06 state
  const [feeModalOpen, setFeeModalOpen] = useState(false);
  const [editingFee, setEditingFee] = useState<KhoanThuItem | null>(null);
  const [feeForm] = Form.useForm();
  const watchCachTinh = Form.useWatch("cach_tinh", feeForm) ?? "CO_DINH";
  const watchLoai = Form.useWatch("loai", feeForm) ?? "BAT_BUOC";

  // SC07 state
  const [dotModalOpen, setDotModalOpen] = useState(false);
  const [selectedDotId, setSelectedDotId] = useState<number | null>(null);
  const [dotForm] = Form.useForm();
  const [reminderDot, setReminderDot] = useState<DotThuItem | null>(null);
  const [openingDebtOpen, setOpeningDebtOpen] = useState(false);
  const [openingDebtFile, setOpeningDebtFile] = useState<File | null>(null);
  const [openingDebtMsg, setOpeningDebtMsg] = useState<string | null>(null);

  // SC08 state
  const [payDotId, setPayDotId] = useState<number | undefined>(undefined);
  const [payHkId, setPayHkId] = useState<number | undefined>(undefined);
  const [payForm] = Form.useForm();
  const [printReceipt, setPrintReceipt] = useState<PhieuThuDetail | null>(null);
  const [cancelTarget, setCancelTarget] = useState<PhieuThuSummary | null>(null);
  const [cancelForm] = Form.useForm();
  const [receiptPage, setReceiptPage] = useState(1);

  const feesQuery = useQuery({
    queryKey: ["khoan-thu"],
    queryFn: async () => (await apiClient.get<KhoanThuItem[]>("/khoan-thu")).data,
  });

  const periodsQuery = useQuery({
    queryKey: ["dot-thu"],
    queryFn: async () => (await apiClient.get<DotThuItem[]>("/dot-thu")).data,
  });

  const periodDetailQuery = useQuery({
    queryKey: ["dot-thu-detail", selectedDotId],
    enabled: selectedDotId !== null,
    queryFn: async () => (await apiClient.get<DotThuDetail>(`/dot-thu/${selectedDotId}`)).data,
  });

  const householdsQuery = useQuery({
    queryKey: ["ho-khau-billing-options"],
    queryFn: async () =>
      (
        await apiClient.get<{ items: HoKhauOption[] }>("/ho-khau", {
          params: { trang_thai: "HIEU_LUC", page_size: 100 },
        })
      ).data.items,
  });

  const householdDebtQuery = useQuery({
    queryKey: ["cong-no-hk", payHkId, payDotId],
    enabled: payHkId !== undefined,
    queryFn: async () =>
      (
        await apiClient.get<HouseholdDebtSummary>(`/cong-no/ho-khau/${payHkId}`, {
          params: { dot_thu_id: payDotId },
        })
      ).data,
  });

  const receiptsQuery = useQuery({
    queryKey: ["phieu-thu", receiptPage],
    queryFn: async () =>
      (
        await apiClient.get<{ items: PhieuThuSummary[]; total: number }>("/phieu-thu", {
          params: { page: receiptPage, page_size: 10 },
        })
      ).data,
  });

  const remindersQuery = useQuery({
    queryKey: ["nhac-no", reminderDot?.id],
    enabled: reminderDot !== null,
    queryFn: async () =>
      (
        await apiClient.get<
          Array<{
            id: number;
            ho_khau_id: number;
            email_nhan: string;
            tong_no_nhac: number;
            trang_thai: string;
            thoi_diem_gui: string;
          }>
        >(`/dot-thu/${reminderDot?.id}/nhac-no`)
      ).data,
  });

  const triggerRemindMut = useMutation({
    mutationFn: (dotId: number) =>
      apiClient.post<{ queued: number; skipped_no_email: number; remaining_quota: number }>(
        `/dot-thu/${dotId}/nhac-no`
      ),
    onSuccess: (res) => {
      message.success(
        `Đã xếp hàng ${res.data.queued} email nhắc nợ (bỏ qua ${res.data.skipped_no_email} hộ thiếu email).`
      );
      void qc.invalidateQueries({ queryKey: ["nhac-no", reminderDot?.id] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể gửi nhắc nợ.")),
  });

  const openingDebtMut = useMutation({
    mutationFn: async ({ file, dryRun }: { file: File; dryRun: boolean }) => {
      const fd = new FormData();
      fd.append("file", file);
      const { data } = await apiClient.post<{
        committed: boolean;
        imported_count: number;
        errors: Array<{ row_number: number; message: string }>;
      }>("/dot-thu/import-ton-dau-ky", fd, {
        params: { dry_run: dryRun },
        headers: { "Content-Type": "multipart/form-data" },
      });
      return data;
    },
    onSuccess: (r) => {
      if (r.errors.length > 0) {
        setOpeningDebtMsg(`Lỗi dòng ${r.errors[0].row_number}: ${r.errors[0].message}`);
      } else if (r.committed) {
        setOpeningDebtMsg(`Đã tạo đợt Công nợ tồn đầu kỳ với ${r.imported_count} hộ.`);
        void qc.invalidateQueries({ queryKey: ["dot-thu"] });
      } else {
        setOpeningDebtMsg(`Kiểm tra hợp lệ ${r.imported_count} hộ tồn đầu kỳ (chưa lưu vào hệ thống).`);
      }
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể import tồn đầu kỳ.")),
  });

  const saveFeeMut = useMutation({
    mutationFn: async (vals: {
      ten_khoan_thu: string;
      loai: "BAT_BUOC" | "TU_NGUYEN";
      cach_tinh: string;
      loai_dich_vu?: string;
      don_gia_mac_dinh: number;
      don_vi?: string;
      tiers?: PriceTier[];
    }) => {
      if (editingFee) {
        const res = await apiClient.patch<KhoanThuItem>(`/khoan-thu/${editingFee.id}`, {
          ten_khoan_thu: vals.ten_khoan_thu,
          don_gia_mac_dinh: vals.don_gia_mac_dinh ?? 0,
          don_vi: vals.don_vi || null,
          tiers: vals.tiers ?? [],
        });
        return res.data;
      }
      const res = await apiClient.post<KhoanThuItem>("/khoan-thu", {
        ...vals,
        don_vi: vals.don_vi || null,
        don_gia_mac_dinh: vals.don_gia_mac_dinh ?? 0,
        loai_dich_vu: vals.cach_tinh === "THEO_CHI_SO" ? vals.loai_dich_vu : null,
        tiers: vals.tiers ?? [],
      });
      return res.data;
    },
    onSuccess: () => {
      message.success(editingFee ? "Đã cập nhật khoản thu." : "Đã tạo khoản thu mới.");
      setFeeModalOpen(false);
      setEditingFee(null);
      feeForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["khoan-thu"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể lưu khoản thu.")),
  });

  const toggleFeeMut = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      apiClient.patch(`/khoan-thu/${id}`, { is_active }),
    onSuccess: () => {
      message.success("Đã cập nhật trạng thái khoản thu.");
      void qc.invalidateQueries({ queryKey: ["khoan-thu"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể đổi trạng thái.")),
  });

  const createPeriodMut = useMutation({
    mutationFn: (vals: {
      ten_dot: string;
      ky_thang?: string;
      range: [dayjs.Dayjs, dayjs.Dayjs];
      khoan_thu_ids: number[];
    }) =>
      apiClient.post<{ dot_thu: DotThuItem; created_debts: number }>("/dot-thu", {
        ten_dot: vals.ten_dot,
        ky_thang: vals.ky_thang || null,
        ngay_bat_dau: vals.range[0].format("YYYY-MM-DD"),
        han_nop: vals.range[1].format("YYYY-MM-DD"),
        khoan_thu_ids: vals.khoan_thu_ids,
      }),
    onSuccess: (res) => {
      message.success(`Đã mở đợt thu mới và sinh ${res.data.created_debts} dòng công nợ.`);
      setDotModalOpen(false);
      dotForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["dot-thu"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể tạo đợt thu.")),
  });

  const lockPeriodMut = useMutation({
    mutationFn: (id: number) => apiClient.post(`/dot-thu/${id}/khoa`),
    onSuccess: () => {
      message.success("Đã khóa sổ đợt thu.");
      void qc.invalidateQueries({ queryKey: ["dot-thu"] });
      void qc.invalidateQueries({ queryKey: ["dot-thu-detail", selectedDotId] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể khóa sổ đợt thu.")),
  });

  const createReceiptMut = useMutation({
    mutationFn: (vals: {
      so_tien_nop_bat_buoc: number;
      hinh_thuc_nop: string;
      voluntary_amounts?: Record<string, number>;
    }) => {
      const voluntaryItems = Object.entries(vals.voluntary_amounts ?? {})
        .filter(([, amt]) => Number(amt) > 0)
        .map(([ktId, amt]) => ({ khoan_thu_id: Number(ktId), so_tien: Number(amt) }));

      return apiClient.post<PhieuThuDetail>(
        "/phieu-thu",
        {
          dot_thu_id: payDotId,
          ho_khau_id: payHkId,
          so_tien_nop_bat_buoc: vals.so_tien_nop_bat_buoc ?? 0,
          hinh_thuc_nop: vals.hinh_thuc_nop,
          voluntary_items: voluntaryItems,
        },
        { headers: { "Idempotency-Key": crypto.randomUUID() } }
      );
    },
    onSuccess: (res) => {
      message.success(`Đã lập phiếu thu ${res.data.ma_phieu_thu}.`);
      setPrintReceipt(res.data);
      payForm.resetFields(["so_tien_nop_bat_buoc", "voluntary_amounts"]);
      void qc.invalidateQueries({ queryKey: ["cong-no-hk"] });
      void qc.invalidateQueries({ queryKey: ["phieu-thu"] });
      void qc.invalidateQueries({ queryKey: ["dot-thu-detail"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể lập phiếu thu.")),
  });

  const cancelReceiptMut = useMutation({
    mutationFn: ({ id, ly_do_huy }: { id: number; ly_do_huy: string }) =>
      apiClient.post(`/phieu-thu/${id}/huy`, { ly_do_huy }),
    onSuccess: () => {
      message.success("Đã hủy phiếu thu và hoàn trả công nợ.");
      setCancelTarget(null);
      cancelForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["phieu-thu"] });
      void qc.invalidateQueries({ queryKey: ["cong-no-hk"] });
      void qc.invalidateQueries({ queryKey: ["dot-thu-detail"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể hủy phiếu thu.")),
  });

  const openPrintById = async (id: number) => {
    try {
      const { data } = await apiClient.get<PhieuThuDetail>(`/phieu-thu/${id}`);
      setPrintReceipt(data);
    } catch (e) {
      message.error(getApiErrorMessage(e, "Không thể tải chi tiết phiếu thu."));
    }
  };

  return (
    <div>
      <Typography.Title level={1} className="bm-page-title">
        Quản lý Thu phí, Công nợ &amp; Phiếu thu
      </Typography.Title>

      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        items={[
          {
            key: "fees",
            label: "Khoản thu & Bảng giá",
            children: (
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
                      render: (v: number, row) =>
                        `${formatVND(v)}${row.don_vi ? ` (${row.don_vi})` : ""}`,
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
                          onChange={(checked) =>
                            toggleFeeMut.mutate({ id: row.id, is_active: checked })
                          }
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
              </>
            ),
          },
          {
            key: "periods",
            label: "Đợt thu & Công nợ",
            children: (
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
                      void downloadAuthenticatedBlob(
                        "/bao-cao/thu-phi.xlsx",
                        "BaoCao_ThuPhi_BlueMoon.xlsx"
                      )
                    }
                  >
                    Xuất Excel
                  </Button>
                  <Button
                    icon={<DownloadOutlined />}
                    onClick={() =>
                      void downloadAuthenticatedBlob(
                        "/bao-cao/thu-phi.pdf",
                        "BaoCao_ThuPhi_BlueMoon.pdf"
                      )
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
                      render: (_, r) =>
                        `${formatDateVN(r.ngay_bat_dau)} – ${formatDateVN(r.han_nop)}`,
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
                          <Button
                            size="small"
                            icon={<EyeOutlined />}
                            onClick={() => setSelectedDotId(row.id)}
                          >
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
              </>
            ),
          },
          {
            key: "receipts",
            label: "Thu tiền & Phiếu thu",
            children: (
              <>
                <div
                  style={{
                    border: "1px solid #e2e8f0",
                    borderRadius: 8,
                    padding: 20,
                    marginBottom: 24,
                    background: "#f8fafc",
                  }}
                >
                  <Typography.Title level={2} style={{ marginTop: 0, fontSize: 17 }}>
                    Ghi nhận nộp tiền
                  </Typography.Title>

                  <Space wrap style={{ marginBottom: 16 }}>
                    <Select
                      placeholder="1. Chọn đợt thu đang mở"
                      style={{ width: 260 }}
                      value={payDotId}
                      onChange={setPayDotId}
                      options={(periodsQuery.data ?? [])
                        .filter((p) => p.trang_thai === "DANG_THU")
                        .map((p) => ({ value: p.id, label: p.ten_dot }))}
                    />
                    <Select
                      showSearch
                      optionFilterProp="label"
                      placeholder="2. Chọn căn hộ / hộ khẩu"
                      style={{ width: 320 }}
                      value={payHkId}
                      onChange={setPayHkId}
                      options={(householdsQuery.data ?? []).map((h) => ({
                        value: h.id,
                        label: `${h.ma_can_ho} – ${h.ma_ho_khau} (${h.ten_chu_ho ?? "Chưa rõ"})`,
                      }))}
                    />
                  </Space>

                  {householdDebtQuery.data && (
                    <>
                      <Alert
                        type={householdDebtQuery.data.total_remaining > 0 ? "info" : "success"}
                        showIcon
                        style={{ marginBottom: 16 }}
                        message={`Tổng công nợ bắt buộc còn lại của ${householdDebtQuery.data.ma_can_ho}: ${formatVND(
                          householdDebtQuery.data.total_remaining
                        )} (gồm ${householdDebtQuery.data.previous_debts.length} khoản nợ cũ)`}
                      />

                      <Table
                        size="small"
                        rowKey="cong_no_id"
                        pagination={false}
                        style={{ marginBottom: 16 }}
                        dataSource={[
                          ...householdDebtQuery.data.previous_debts,
                          ...householdDebtQuery.data.current_debts,
                        ]}
                        columns={[
                          { title: "Đợt thu", dataIndex: "ten_dot" },
                          { title: "Khoản thu", dataIndex: "ten_khoan_thu" },
                          {
                            title: "Phải nộp",
                            dataIndex: "so_tien_phai_nop",
                            render: formatVND,
                          },
                          { title: "Đã nộp", dataIndex: "so_tien_da_nop", render: formatVND },
                          { title: "Còn lại", dataIndex: "con_lai", render: formatVND },
                          {
                            title: "Trạng thái",
                            dataIndex: "trang_thai",
                            render: (v: string) => {
                              const info = DEBT_STATUS_MAP[v] ?? { label: v, color: "default" };
                              return <Tag color={info.color}>{info.label}</Tag>;
                            },
                          },
                        ]}
                      />

                      <Form
                        form={payForm}
                        layout="inline"
                        initialValues={{ hinh_thuc_nop: "TIEN_MAT", so_tien_nop_bat_buoc: 0 }}
                        onFinish={(v) => createReceiptMut.mutate(v)}
                      >
                        <Form.Item label="Số tiền thu (VNĐ)" name="so_tien_nop_bat_buoc">
                          <InputNumber
                            min={0}
                            max={householdDebtQuery.data.total_remaining}
                            style={{ width: 180 }}
                          />
                        </Form.Item>
                        {householdDebtQuery.data.total_remaining > 0 && (
                          <Form.Item>
                            <Button
                              onClick={() =>
                                payForm.setFieldValue(
                                  "so_tien_nop_bat_buoc",
                                  householdDebtQuery.data.total_remaining
                                )
                              }
                            >
                              Thu đủ
                            </Button>
                          </Form.Item>
                        )}
                        <Form.Item label="Hình thức" name="hinh_thuc_nop">
                          <Select
                            style={{ width: 150 }}
                            options={[
                              { value: "TIEN_MAT", label: "Tiền mặt" },
                              { value: "CHUYEN_KHOAN", label: "Chuyển khoản" },
                            ]}
                          />
                        </Form.Item>
                        {householdDebtQuery.data.voluntary_items.map((vol) => (
                          <Form.Item
                            key={vol.khoan_thu_id}
                            label={vol.ten_khoan_thu}
                            name={["voluntary_amounts", String(vol.khoan_thu_id)]}
                          >
                            <InputNumber min={0} placeholder="0 VNĐ" style={{ width: 150 }} />
                          </Form.Item>
                        ))}
                        <Form.Item>
                          <Button
                            type="primary"
                            htmlType="submit"
                            icon={<DollarOutlined />}
                            disabled={!payDotId || !payHkId}
                            loading={createReceiptMut.isPending}
                          >
                            Thu tiền &amp; Lập phiếu
                          </Button>
                        </Form.Item>
                      </Form>
                    </>
                  )}
                </div>

                <Typography.Title level={2} style={{ fontSize: 17 }}>
                  Lịch sử Phiếu thu
                </Typography.Title>
                <Table<PhieuThuSummary>
                  rowKey="id"
                  loading={receiptsQuery.isLoading}
                  dataSource={receiptsQuery.data?.items ?? []}
                  pagination={{
                    current: receiptPage,
                    pageSize: 10,
                    total: receiptsQuery.data?.total ?? 0,
                    onChange: setReceiptPage,
                  }}
                  columns={[
                    { title: "Mã phiếu", dataIndex: "ma_phieu_thu" },
                    { title: "Căn hộ", dataIndex: "ma_can_ho" },
                    { title: "Đợt thu", dataIndex: "ten_dot" },
                    { title: "Tổng thu", dataIndex: "tong_tien_nop", render: formatVND },
                    {
                      title: "Hình thức",
                      dataIndex: "hinh_thuc_nop",
                      render: (v: string) => (v === "CHUYEN_KHOAN" ? "Chuyển khoản" : "Tiền mặt"),
                    },
                    { title: "Ngày nộp", dataIndex: "ngay_nop", render: formatDateVN },
                    {
                      title: "Trạng thái",
                      dataIndex: "trang_thai",
                      render: (v: string) => (
                        <Tag color={v === "HIEU_LUC" ? "green" : "red"}>
                          {v === "HIEU_LUC" ? "Hiệu lực" : "Đã hủy"}
                        </Tag>
                      ),
                    },
                    {
                      title: "Thao tác",
                      render: (_, row) => (
                        <Space>
                          <Button
                            size="small"
                            icon={<PrinterOutlined />}
                            onClick={() => void openPrintById(row.id)}
                          >
                            Xem / In
                          </Button>
                          {row.trang_thai === "HIEU_LUC" && (
                            <Button
                              size="small"
                              danger
                              icon={<CloseCircleOutlined />}
                              onClick={() => setCancelTarget(row)}
                            >
                              Hủy phiếu
                            </Button>
                          )}
                        </Space>
                      ),
                    },
                  ]}
                />
              </>
            ),
          },
          {
            key: "vehicles-meters",
            label: "Phương tiện & Chỉ số",
            children: <VehiclesAndMetersTab />,
          },
        ]}
      />

      {/* Modal Tạo / Sửa Khoản thu */}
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
        <Form form={feeForm} layout="vertical" onFinish={(v) => saveFeeMut.mutate(v)}>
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

      {/* Modal Mở đợt thu mới */}
      <Modal
        title="Mở đợt thu mới"
        open={dotModalOpen}
        onCancel={() => setDotModalOpen(false)}
        onOk={() => dotForm.submit()}
        confirmLoading={createPeriodMut.isPending}
      >
        <Form form={dotForm} layout="vertical" onFinish={(v) => createPeriodMut.mutate(v)}>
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

      {/* Drawer Chi tiết đợt thu & Snapshot (SC07) */}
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
                    row.con_lai > 0 &&
                    periodDetailQuery.data?.dot_thu.trang_thai === "DANG_THU" ? (
                      <Button
                        size="small"
                        onClick={() => {
                          setPayDotId(periodDetailQuery.data?.dot_thu.id);
                          setPayHkId(row.ho_khau_id);
                          setSelectedDotId(null);
                          setActiveTab("receipts");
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

      {/* Modal Hủy phiếu thu */}
      <Modal
        title={`Hủy phiếu thu ${cancelTarget?.ma_phieu_thu ?? ""}`}
        open={cancelTarget !== null}
        onCancel={() => setCancelTarget(null)}
        onOk={() => cancelForm.submit()}
        confirmLoading={cancelReceiptMut.isPending}
      >
        <Form
          form={cancelForm}
          layout="vertical"
          onFinish={(v) =>
            cancelTarget && cancelReceiptMut.mutate({ id: cancelTarget.id, ly_do_huy: v.ly_do_huy })
          }
        >
          <Form.Item
            label="Lý do hủy phiếu (bắt buộc)"
            name="ly_do_huy"
            rules={[{ required: true, min: 3, message: "Nhập lý do tối thiểu 3 ký tự." }]}
          >
            <Input.TextArea rows={3} placeholder="Nhập nhầm số tiền / sai căn hộ..." />
          </Form.Item>
        </Form>
      </Modal>

      <PrintableReceiptModal receipt={printReceipt} onClose={() => setPrintReceipt(null)} />

      {/* Modal Nhắc nợ Email */}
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

      {/* Modal Nhập Tồn đầu kỳ */}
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
              openingDebtFile && openingDebtMut.mutate({ file: openingDebtFile, dryRun: true })
            }
          >
            Kiểm tra dữ liệu trước
          </Button>
          <Button
            type="primary"
            disabled={!openingDebtFile}
            loading={openingDebtMut.isPending}
            onClick={() =>
              openingDebtFile && openingDebtMut.mutate({ file: openingDebtFile, dryRun: false })
            }
          >
            Chốt công nợ đầu kỳ
          </Button>
        </Space>
        {openingDebtMsg && <Alert type="info" showIcon message={openingDebtMsg} />}
      </Modal>
    </div>
  );
}
