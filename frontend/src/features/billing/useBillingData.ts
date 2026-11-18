import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { message } from "antd";
import type dayjs from "dayjs";

import { apiClient } from "../../app/apiClient";
import { getApiErrorMessage } from "../../shared/utils/format";
import type { PhieuThuDetail } from "./PrintableReceiptModal";
import type {
  DotThuDetail,
  DotThuItem,
  HoKhauOption,
  HouseholdDebtSummary,
  KhoanThuItem,
  PhieuThuSummary,
  PriceTier,
  ReminderLogItem,
} from "./billingTypes";

export function useBillingCatalogData() {
  const qc = useQueryClient();

  const feesQuery = useQuery({
    queryKey: ["khoan-thu"],
    queryFn: async () => (await apiClient.get<KhoanThuItem[]>("/khoan-thu")).data,
  });

  const periodsQuery = useQuery({
    queryKey: ["dot-thu"],
    queryFn: async () => (await apiClient.get<DotThuItem[]>("/dot-thu")).data,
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

  const saveFeeMut = useMutation({
    mutationFn: async (vals: {
      editingId?: number;
      ten_khoan_thu: string;
      loai: "BAT_BUOC" | "TU_NGUYEN";
      cach_tinh: string;
      loai_dich_vu?: string;
      don_gia_mac_dinh: number;
      don_vi?: string;
      tiers?: PriceTier[];
    }) => {
      if (vals.editingId) {
        const res = await apiClient.patch<KhoanThuItem>(`/khoan-thu/${vals.editingId}`, {
          ten_khoan_thu: vals.ten_khoan_thu,
          don_gia_mac_dinh: vals.don_gia_mac_dinh ?? 0,
          don_vi: vals.don_vi || null,
          tiers: vals.tiers ?? [],
        });
        return res.data;
      }
      const res = await apiClient.post<KhoanThuItem>("/khoan-thu", {
        ten_khoan_thu: vals.ten_khoan_thu,
        loai: vals.loai,
        cach_tinh: vals.cach_tinh,
        don_vi: vals.don_vi || null,
        don_gia_mac_dinh: vals.don_gia_mac_dinh ?? 0,
        loai_dich_vu: vals.cach_tinh === "THEO_CHI_SO" ? vals.loai_dich_vu : null,
        tiers: vals.tiers ?? [],
      });
      return res.data;
    },
    onSuccess: (_data, vars) => {
      message.success(vars.editingId ? "Đã cập nhật khoản thu." : "Đã tạo khoản thu mới.");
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
      void qc.invalidateQueries({ queryKey: ["dot-thu"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể tạo đợt thu.")),
  });

  const lockPeriodMut = useMutation({
    mutationFn: (id: number) => apiClient.post(`/dot-thu/${id}/khoa`),
    onSuccess: (_res, id) => {
      message.success("Đã khóa sổ đợt thu.");
      void qc.invalidateQueries({ queryKey: ["dot-thu"] });
      void qc.invalidateQueries({ queryKey: ["dot-thu-detail", id] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể khóa sổ đợt thu.")),
  });

  return {
    feesQuery,
    periodsQuery,
    householdsQuery,
    saveFeeMut,
    toggleFeeMut,
    createPeriodMut,
    lockPeriodMut,
  };
}

export function usePeriodDetailData(selectedDotId: number | null, reminderDotId: number | null) {
  const qc = useQueryClient();

  const periodDetailQuery = useQuery({
    queryKey: ["dot-thu-detail", selectedDotId],
    enabled: selectedDotId !== null,
    queryFn: async () => (await apiClient.get<DotThuDetail>(`/dot-thu/${selectedDotId}`)).data,
  });

  const remindersQuery = useQuery({
    queryKey: ["nhac-no", reminderDotId],
    enabled: reminderDotId !== null,
    queryFn: async () =>
      (await apiClient.get<ReminderLogItem[]>(`/dot-thu/${reminderDotId}/nhac-no`)).data,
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
      void qc.invalidateQueries({ queryKey: ["nhac-no", reminderDotId] });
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
      if (r.committed) {
        void qc.invalidateQueries({ queryKey: ["dot-thu"] });
      }
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể import tồn đầu kỳ.")),
  });

  return { periodDetailQuery, remindersQuery, triggerRemindMut, openingDebtMut };
}

export function usePaymentsData(
  payHkId: number | undefined,
  payDotId: number | undefined,
  receiptPage: number
) {
  const qc = useQueryClient();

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
      void qc.invalidateQueries({ queryKey: ["phieu-thu"] });
      void qc.invalidateQueries({ queryKey: ["cong-no-hk"] });
      void qc.invalidateQueries({ queryKey: ["dot-thu-detail"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể hủy phiếu thu.")),
  });

  return { householdDebtQuery, receiptsQuery, createReceiptMut, cancelReceiptMut };
}
