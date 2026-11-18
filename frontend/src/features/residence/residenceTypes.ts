export interface CanHoItem {
  id: number;
  ma_can_ho: string;
  tang: number;
  dien_tich_m2: number;
  trang_thai: string;
}

export interface HoKhauSummary {
  id: number;
  ma_ho_khau: string;
  can_ho_id: number;
  ma_can_ho: string;
  dien_tich_m2: number;
  chu_ho_id: number | null;
  ten_chu_ho: string | null;
  ngay_lap: string;
  trang_thai: string;
  ghi_chu: string | null;
}

export interface ResidentEditable {
  id: number;
  ho_ten: string;
  ngay_sinh: string;
  gioi_tinh: string;
  so_cccd: string | null;
  quan_he_chu_ho: string | null;
  email_lien_he: string | null;
  trang_thai: string;
}

export interface HoKhauDetail {
  id: number;
  ma_ho_khau: string;
  can_ho: CanHoItem;
  chu_ho_id: number | null;
  ngay_lap: string;
  trang_thai: string;
  ghi_chu: string | null;
  nhan_khau: ResidentEditable[];
  lich_su: Array<{
    id: number;
    loai_bien_dong: string;
    noi_dung: string;
    thoi_diem: string;
  }>;
}

export interface NhanKhauSummary extends ResidentEditable {
  ho_khau_id: number;
  ma_ho_khau: string;
  ma_can_ho: string;
  is_chu_ho: boolean;
}

export interface ImportReport {
  dry_run: boolean;
  committed: boolean;
  total_rows: number;
  valid_rows: number;
  created_apartments: number;
  created_households: number;
  created_residents: number;
  errors: Array<{ row_number: number; field: string; message: string }>;
}

export const TEMPLATE_FILES: Record<string, string> = {
  residence: "01_CanHo_HoKhau_NhanKhau.xlsx",
  vehicle: "02_PhuongTien.xlsx",
  opening_debt: "03_CongNo_TonDauKy.xlsx",
};
