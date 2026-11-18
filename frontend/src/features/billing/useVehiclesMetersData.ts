import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { message } from "antd";
import type dayjs from "dayjs";

import { apiClient } from "../../app/apiClient";
import { getApiErrorMessage } from "../../shared/utils/format";

export interface VehicleItem {
  id: number;
  ho_khau_id: number;
  ma_ho_khau: string;
  ma_can_ho: string;
  loai_xe: string;
  bien_so: string;
  ngay_bat_dau: string;
  trang_thai: string;
}

export interface MeterItem {
  id: number;
  can_ho_id: number;
  ma_can_ho: string;
  ky_thang: string;
  loai_dich_vu: string;
  chi_so_cu: number;
  chi_so_moi: number;
  tieu_thu: number;
  ghi_chu_goi: string | null;
}

export interface BillingImportReport {
  dry_run: boolean;
  committed: boolean;
  total_rows: number;
  imported_count: number;
  errors: Array<{ row_number: number; field: string; message: string }>;
}

export function useVehiclesMetersData({
  vehQ,
  meterKy,
  vehModalOpen,
  meterModalOpen,
  importKind,
}: {
  vehQ: string;
  meterKy: string;
  vehModalOpen: boolean;
  meterModalOpen: boolean;
  importKind: "vehicles" | "meters" | null;
}) {
  const qc = useQueryClient();

  const vehiclesQuery = useQuery({
    queryKey: ["phuong-tien", vehQ],
    queryFn: async () =>
      (await apiClient.get<VehicleItem[]>("/phuong-tien", { params: { q: vehQ || undefined } }))
        .data,
  });

  const metersQuery = useQuery({
    queryKey: ["chi-so", meterKy],
    queryFn: async () =>
      (
        await apiClient.get<MeterItem[]>("/chi-so", {
          params: { ky_thang: meterKy || undefined },
        })
      ).data,
  });

  const householdsQuery = useQuery({
    queryKey: ["ho-khau-billing-options"],
    enabled: vehModalOpen,
    queryFn: async () =>
      (
        await apiClient.get<{ items: Array<{ id: number; ma_ho_khau: string; ma_can_ho: string }> }>(
          "/ho-khau",
          { params: { trang_thai: "HIEU_LUC", page_size: 100 } }
        )
      ).data.items,
  });

  const apartmentsQuery = useQuery({
    queryKey: ["can-ho-all"],
    enabled: meterModalOpen,
    queryFn: async () =>
      (await apiClient.get<Array<{ id: number; ma_can_ho: string }>>("/can-ho")).data,
  });

  const createVehMut = useMutation({
    mutationFn: (vals: {
      ho_khau_id: number;
      loai_xe: string;
      bien_so: string;
      ngay_bat_dau: dayjs.Dayjs;
    }) =>
      apiClient.post("/phuong-tien", {
        ...vals,
        ngay_bat_dau: vals.ngay_bat_dau.format("YYYY-MM-DD"),
      }),
    onSuccess: () => {
      message.success("Đã đăng ký phương tiện.");
      void qc.invalidateQueries({ queryKey: ["phuong-tien"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể đăng ký xe.")),
  });

  const cancelVehMut = useMutation({
    mutationFn: (id: number) => apiClient.patch(`/phuong-tien/${id}`),
    onSuccess: () => {
      message.success("Đã hủy đăng ký phương tiện.");
      void qc.invalidateQueries({ queryKey: ["phuong-tien"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể hủy xe.")),
  });

  const upsertMeterMut = useMutation({
    mutationFn: (vals: {
      can_ho_id: number;
      ky_thang: string;
      loai_dich_vu: string;
      chi_so_cu: number;
      chi_so_moi: number;
      ghi_chu_goi?: string;
    }) => apiClient.post("/chi-so", vals),
    onSuccess: () => {
      message.success("Đã cập nhật chỉ số dịch vụ.");
      void qc.invalidateQueries({ queryKey: ["chi-so"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể lưu chỉ số.")),
  });

  const importMut = useMutation({
    mutationFn: async ({ file, dryRun }: { file: File; dryRun: boolean }) => {
      const fd = new FormData();
      fd.append("file", file);
      const endpoint = importKind === "vehicles" ? "/phuong-tien/import" : "/chi-so/import";
      const { data } = await apiClient.post<BillingImportReport>(endpoint, fd, {
        params: { dry_run: dryRun },
        headers: { "Content-Type": "multipart/form-data" },
      });
      return data;
    },
    onSuccess: (r) => {
      if (r.committed) {
        message.success(`Đã import thành công ${r.imported_count} dòng.`);
        void qc.invalidateQueries({ queryKey: ["phuong-tien"] });
        void qc.invalidateQueries({ queryKey: ["chi-so"] });
      }
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể import tệp Excel.")),
  });

  return {
    vehiclesQuery,
    metersQuery,
    householdsQuery,
    apartmentsQuery,
    createVehMut,
    cancelVehMut,
    upsertMeterMut,
    importMut,
  };
}
