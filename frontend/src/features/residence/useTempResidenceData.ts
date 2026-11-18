import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { message } from "antd";
import type dayjs from "dayjs";

import { apiClient } from "../../app/apiClient";
import { getApiErrorMessage } from "../../shared/utils/format";

export interface TamTruItem {
  id: number;
  nhan_khau_id: number | null;
  can_ho_id: number;
  ma_can_ho: string;
  ho_ten_khach: string;
  so_cccd_khach: string | null;
  loai: "TAM_TRU" | "TAM_VANG";
  tu_ngay: string;
  den_ngay: string;
  ly_do: string | null;
  trang_thai: "HIEU_LUC" | "HET_HAN" | "DA_HUY";
}

export interface CanHoOption {
  id: number;
  ma_can_ho: string;
}

export interface ResidentOption {
  id: number;
  ho_ten: string;
  ma_can_ho: string;
  trang_thai: string;
}

export function useTempResidenceData({
  searchText,
  filterLoai,
  filterStatus,
  expiringOnly,
  page,
  createOpen,
  loadActiveResidents,
}: {
  searchText: string;
  filterLoai: string | undefined;
  filterStatus: string | undefined;
  expiringOnly: boolean;
  page: number;
  createOpen: boolean;
  loadActiveResidents: boolean;
}) {
  const qc = useQueryClient();

  const listQuery = useQuery({
    queryKey: ["tam-tru-vang", searchText, filterLoai, filterStatus, expiringOnly, page],
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: TamTruItem[]; total: number }>(
        "/tam-tru-vang",
        {
          params: {
            q: searchText || undefined,
            loai: filterLoai || undefined,
            trang_thai: filterStatus || undefined,
            expiring_days: expiringOnly ? 7 : undefined,
            page,
            page_size: 10,
          },
        }
      );
      return data;
    },
  });

  const apartmentsQuery = useQuery({
    queryKey: ["can-ho-all"],
    enabled: createOpen,
    queryFn: async () => (await apiClient.get<CanHoOption[]>("/can-ho")).data,
  });

  const activeResidentsQuery = useQuery({
    queryKey: ["nhan-khau-active-options"],
    enabled: createOpen && loadActiveResidents,
    queryFn: async () =>
      (
        await apiClient.get<{ items: ResidentOption[] }>("/nhan-khau", {
          params: { trang_thai: "THUONG_TRU", page_size: 100 },
        })
      ).data.items,
  });

  const createMut = useMutation({
    mutationFn: (vals: {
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
    }) =>
      apiClient.post("/tam-tru-vang", {
        loai: vals.loai,
        can_ho_id: vals.loai === "TAM_TRU" ? vals.can_ho_id : undefined,
        nhan_khau_id: vals.loai === "TAM_VANG" ? vals.nhan_khau_id : undefined,
        ho_ten_khach: vals.ho_ten_khach,
        so_cccd_khach: vals.so_cccd_khach || null,
        tu_ngay: vals.range[0].format("YYYY-MM-DD"),
        den_ngay: vals.range[1].format("YYYY-MM-DD"),
        ly_do: vals.ly_do || null,
        create_nhan_khau: Boolean(vals.create_nhan_khau),
        ngay_sinh_khach: vals.ngay_sinh_khach
          ? vals.ngay_sinh_khach.format("YYYY-MM-DD")
          : null,
        gioi_tinh_khach: vals.gioi_tinh_khach || null,
      }),
    onSuccess: () => {
      message.success("Đã đăng ký hồ sơ tạm trú / tạm vắng.");
      void qc.invalidateQueries({ queryKey: ["tam-tru-vang"] });
      void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
      void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể tạo hồ sơ.")),
  });

  const updateMut = useMutation({
    mutationFn: ({
      id,
      ...body
    }: {
      id: number;
      den_ngay?: string;
      ly_do?: string;
      trang_thai?: string;
    }) => apiClient.patch(`/tam-tru-vang/${id}`, body),
    onSuccess: () => {
      message.success("Đã cập nhật hồ sơ.");
      void qc.invalidateQueries({ queryKey: ["tam-tru-vang"] });
      void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
      void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể cập nhật hồ sơ.")),
  });

  return { listQuery, apartmentsQuery, activeResidentsQuery, createMut, updateMut };
}
