export interface PriceTier {
  id?: number;
  doi_tuong: string | null;
  bac_tu: number;
  bac_den: number | null;
  don_gia: number;
}

export interface KhoanThuItem {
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

export interface DotThuItem {
  id: number;
  ten_dot: string;
  ky_thang: string | null;
  ngay_bat_dau: string;
  han_nop: string;
  trang_thai: "DANG_THU" | "DA_KHOA";
}

export interface DotThuDetail {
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

export interface HoKhauOption {
  id: number;
  ma_ho_khau: string;
  ma_can_ho: string;
  ten_chu_ho: string | null;
}

export interface HouseholdDebtSummary {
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

export interface PhieuThuSummary {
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

export interface ReminderLogItem {
  id: number;
  ho_khau_id: number;
  email_nhan: string;
  tong_no_nhac: number;
  trang_thai: string;
  thoi_diem_gui: string;
}

export const DEBT_STATUS_MAP: Record<string, { label: string; color: string }> = {
  CHUA_NOP: { label: "Chưa nộp", color: "red" },
  NOP_MOT_PHAN: { label: "Nộp một phần", color: "orange" },
  DA_DU: { label: "Đã đủ", color: "green" },
};
