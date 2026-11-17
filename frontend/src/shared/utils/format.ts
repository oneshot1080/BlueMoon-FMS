import axios from "axios";
import dayjs from "dayjs";

import { apiClient } from "../../app/apiClient";

export function formatVND(amount: number): string {
  return `${new Intl.NumberFormat("vi-VN").format(Math.round(amount))} VNĐ`;
}

export function formatDateVN(value: string | Date | null | undefined): string {
  if (!value) return "—";
  return dayjs(value).format("DD/MM/YYYY");
}

export function getApiErrorMessage(err: unknown, fallback: string): string {
  if (axios.isAxiosError(err) && err.response?.data?.detail) {
    return String(err.response.data.detail);
  }
  return fallback;
}

export async function downloadAuthenticatedBlob(
  url: string,
  filename: string,
  params?: Record<string, string | number | undefined>
): Promise<void> {
  const resp = await apiClient.get(url, { params, responseType: "blob" });
  const blobUrl = window.URL.createObjectURL(new Blob([resp.data]));
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = filename;
  link.click();
  window.URL.revokeObjectURL(blobUrl);
}

export const RESIDENT_STATUS_LABELS: Record<string, { label: string; color: string }> = {
  THUONG_TRU: { label: "Thường trú", color: "green" },
  TAM_TRU: { label: "Tạm trú", color: "blue" },
  TAM_VANG: { label: "Tạm vắng", color: "orange" },
  DA_CHUYEN_DI: { label: "Đã chuyển đi", color: "default" },
  DA_MAT: { label: "Đã mất", color: "red" },
};

export const GENDER_LABELS: Record<string, string> = {
  NAM: "Nam",
  NU: "Nữ",
  KHAC: "Khác",
};

export const ROLE_LABELS: Record<string, { text: string; color: string }> = {
  ADMIN: { text: "Quản trị viên", color: "purple" },
  TO_TRUONG: { text: "Tổ trưởng dân phố", color: "blue" },
  KE_TOAN: { text: "Kế toán BQT", color: "green" },
};

export const CALC_METHOD_LABELS: Record<string, string> = {
  CO_DINH: "Cố định theo hộ",
  THEO_M2: "Theo diện tích (m²)",
  THEO_XE: "Theo phương tiện",
  THEO_CHI_SO: "Theo chỉ số / gói",
  TU_NGUYEN: "Tự nguyện",
};

export const SERVICE_TYPE_LABELS: Record<string, string> = {
  DIEN: "Điện",
  NUOC: "Nước",
  INTERNET: "Internet",
};

export const REMINDER_STATUS_LABELS: Record<string, { label: string; color: string }> = {
  DANG_CHO: { label: "Đang chờ gửi", color: "blue" },
  THANH_CONG: { label: "Đã gửi", color: "green" },
  LOI_GUI: { label: "Lỗi gửi", color: "red" },
  KHONG_CO_EMAIL: { label: "Chưa có email", color: "default" },
};

const AUDIT_ENTITY_LABELS: Record<string, string> = {
  TAI_KHOAN: "Tài khoản",
  CAN_HO: "Căn hộ",
  HO_KHAU: "Hộ khẩu",
  NHAN_KHAU: "Nhân khẩu",
  TAM_TRU_TAM_VANG: "Tạm trú / Tạm vắng",
  KHOAN_THU: "Khoản thu",
  DOT_THU: "Đợt thu",
  PHIEU_THU: "Phiếu thu",
  PHUONG_TIEN: "Phương tiện",
  CHI_SO_DICH_VU: "Chỉ số dịch vụ",
  PHIEN_DANG_NHAP: "Phiên đăng nhập",
  CASBIN_RULE: "Quy tắc phân quyền",
  CAU_HINH_HE_THONG: "Cấu hình hệ thống",
};

export const AUDIT_ACTION_LABELS: Record<string, { label: string; color: string }> = {
  LOGIN: { label: "Đăng nhập", color: "blue" },
  LOGOUT: { label: "Đăng xuất", color: "default" },
  CREATE: { label: "Tạo mới", color: "green" },
  UPDATE: { label: "Cập nhật", color: "orange" },
  CANCEL: { label: "Hủy bỏ", color: "red" },
};

export function formatAuditTarget(target: string): string {
  const [prefix, ref] = target.split(":", 2);
  const label = AUDIT_ENTITY_LABELS[prefix] ?? prefix;
  if (!ref) return label;
  const shortRef = ref.length > 14 ? `${ref.slice(0, 8)}…` : ref;
  return `${label} (${shortRef})`;
}

const AUDIT_KEY_LABELS: Record<string, string> = {
  email: "Email",
  vai_tro: "Vai trò",
  vai_tro_cu: "Vai trò cũ",
  vai_tro_moi: "Vai trò mới",
  ho_ten: "Họ tên",
  ma_can_ho: "Căn hộ",
  ma_ho_khau: "Mã hộ",
  ten_khoan_thu: "Khoản thu",
  ten_dot: "Đợt thu",
  ma_phieu_thu: "Mã phiếu",
  tong_tien_nop: "Tổng thu",
  bien_so: "Biển số",
  loai_xe: "Loại xe",
  trang_thai: "Trạng thái",
  ly_do_huy: "Lý do hủy",
  is_active: "Hoạt động",
  action: "Thao tác",
};

export function formatAuditDetails(details: Record<string, unknown> | null): string {
  if (!details) return "—";
  const parts = Object.entries(details)
    .filter(([, val]) => val !== null && val !== undefined && val !== "")
    .slice(0, 4)
    .map(([key, val]) => {
      const kLabel = AUDIT_KEY_LABELS[key] ?? key;
      const vStr = typeof val === "object" ? JSON.stringify(val) : String(val);
      return `${kLabel}: ${vStr}`;
    });
  return parts.length > 0 ? parts.join(" • ") : "—";
}
