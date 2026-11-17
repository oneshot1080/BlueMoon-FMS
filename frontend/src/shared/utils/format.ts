import axios from "axios";
import dayjs from "dayjs";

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
