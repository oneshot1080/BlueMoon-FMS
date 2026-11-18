import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { message } from "antd";
import type dayjs from "dayjs";

import { apiClient } from "../../app/apiClient";
import { getApiErrorMessage } from "../../shared/utils/format";
import type { CanHoItem, HoKhauDetail, HoKhauSummary, ImportReport, NhanKhauSummary } from "./residenceTypes";

interface Params {
  searchText: string;
  page: number;
  resSearch: string;
  resStatus: string | undefined;
  resPage: number;
  isToTruong: boolean;
  activeTab: string;
  selectedHkId: number | null;
  loadEmptyApartments: boolean;
}

export function useHouseholdsData({
  searchText,
  page,
  resSearch,
  resStatus,
  resPage,
  isToTruong,
  activeTab,
  selectedHkId,
  loadEmptyApartments,
}: Params) {
  const qc = useQueryClient();

  const householdsQuery = useQuery({
    queryKey: ["ho-khau", searchText, page],
    queryFn: async () => {
      const { data } = await apiClient.get<{
        items: HoKhauSummary[];
        total: number;
        page: number;
        page_size: number;
      }>("/ho-khau", { params: { q: searchText || undefined, page, page_size: 10 } });
      return data;
    },
  });

  const emptyApartmentsQuery = useQuery({
    queryKey: ["can-ho", "TRONG"],
    queryFn: async () => {
      const { data } = await apiClient.get<CanHoItem[]>("/can-ho", {
        params: { trang_thai: "TRONG" },
      });
      return data;
    },
    enabled: loadEmptyApartments,
  });

  const detailQuery = useQuery({
    queryKey: ["ho-khau-detail", selectedHkId],
    queryFn: async () => {
      const { data } = await apiClient.get<HoKhauDetail>(`/ho-khau/${selectedHkId}`);
      return data;
    },
    enabled: selectedHkId !== null,
  });

  const residentsQuery = useQuery({
    queryKey: ["nhan-khau", resSearch, resStatus, resPage],
    enabled: isToTruong && activeTab === "residents",
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: NhanKhauSummary[]; total: number }>("/nhan-khau", {
        params: {
          q: resSearch || undefined,
          trang_thai: resStatus || undefined,
          page: resPage,
          page_size: 10,
        },
      });
      return data;
    },
  });

  const createAptMut = useMutation({
    mutationFn: (vals: { ma_can_ho: string; tang: number; dien_tich_m2: number }) =>
      apiClient.post("/can-ho", vals),
    onSuccess: () => {
      message.success("Đã thêm căn hộ mới.");
      void qc.invalidateQueries({ queryKey: ["can-ho"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể thêm căn hộ.")),
  });

  const createHkMut = useMutation({
    mutationFn: (vals: {
      can_ho_id: number;
      ngay_lap: dayjs.Dayjs;
      ghi_chu?: string;
      ho_ten: string;
      ngay_sinh: dayjs.Dayjs;
      gioi_tinh: string;
      so_cccd?: string;
      email_lien_he?: string;
    }) =>
      apiClient.post("/ho-khau", {
        can_ho_id: vals.can_ho_id,
        ngay_lap: vals.ngay_lap.format("YYYY-MM-DD"),
        ghi_chu: vals.ghi_chu,
        chu_ho: {
          ho_ten: vals.ho_ten,
          ngay_sinh: vals.ngay_sinh.format("YYYY-MM-DD"),
          gioi_tinh: vals.gioi_tinh,
          so_cccd: vals.so_cccd || null,
          email_lien_he: vals.email_lien_he || null,
        },
      }),
    onSuccess: () => {
      message.success("Đã lập hộ khẩu mới.");
      void qc.invalidateQueries({ queryKey: ["ho-khau"] });
      void qc.invalidateQueries({ queryKey: ["can-ho"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể lập hộ khẩu.")),
  });

  const changeHeadMut = useMutation({
    mutationFn: (vals: { new_chu_ho_id: number; ly_do?: string }) =>
      apiClient.post(`/ho-khau/${selectedHkId}/doi-chu-ho`, vals),
    onSuccess: () => {
      message.success("Đã đổi chủ hộ thành công.");
      void qc.invalidateQueries({ queryKey: ["ho-khau"] });
      void qc.invalidateQueries({ queryKey: ["ho-khau-detail", selectedHkId] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể đổi chủ hộ.")),
  });

  const splitHkMut = useMutation({
    mutationFn: (vals: {
      target_can_ho_id: number;
      member_ids: number[];
      new_chu_ho_id: number;
      ngay_lap: dayjs.Dayjs;
    }) =>
      apiClient.post(`/ho-khau/${selectedHkId}/tach-ho`, {
        ...vals,
        ngay_lap: vals.ngay_lap.format("YYYY-MM-DD"),
      }),
    onSuccess: () => {
      message.success("Đã tách hộ khẩu sang căn hộ mới.");
      void qc.invalidateQueries({ queryKey: ["ho-khau"] });
      void qc.invalidateQueries({ queryKey: ["can-ho"] });
      void qc.invalidateQueries({ queryKey: ["ho-khau-detail", selectedHkId] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể tách hộ khẩu.")),
  });

  const createResMut = useMutation({
    mutationFn: (vals: {
      ho_ten: string;
      ngay_sinh: dayjs.Dayjs;
      gioi_tinh: string;
      so_cccd?: string;
      quan_he_chu_ho?: string;
      email_lien_he?: string;
      trang_thai: string;
    }) =>
      apiClient.post("/nhan-khau", {
        ho_khau_id: selectedHkId,
        ho_ten: vals.ho_ten,
        ngay_sinh: vals.ngay_sinh.format("YYYY-MM-DD"),
        gioi_tinh: vals.gioi_tinh,
        so_cccd: vals.so_cccd || null,
        quan_he_chu_ho: vals.quan_he_chu_ho || "Thành viên",
        email_lien_he: vals.email_lien_he || null,
        trang_thai: vals.trang_thai,
      }),
    onSuccess: () => {
      message.success("Đã thêm nhân khẩu vào hộ.");
      void qc.invalidateQueries({ queryKey: ["ho-khau-detail", selectedHkId] });
      void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
      void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể thêm nhân khẩu.")),
  });

  const updateResMut = useMutation({
    mutationFn: ({
      id,
      ...vals
    }: {
      id: number;
      ho_ten?: string;
      ngay_sinh?: dayjs.Dayjs;
      gioi_tinh?: string;
      so_cccd?: string;
      update_cccd?: boolean;
      quan_he_chu_ho?: string;
      email_lien_he?: string;
      trang_thai?: string;
      ly_do?: string;
    }) =>
      apiClient.patch(`/nhan-khau/${id}`, {
        ho_ten: vals.ho_ten,
        ngay_sinh: vals.ngay_sinh ? vals.ngay_sinh.format("YYYY-MM-DD") : undefined,
        gioi_tinh: vals.gioi_tinh,
        so_cccd: vals.so_cccd || null,
        update_cccd: vals.update_cccd,
        quan_he_chu_ho: vals.quan_he_chu_ho,
        email_lien_he: vals.email_lien_he || null,
        trang_thai: vals.trang_thai,
        ly_do: vals.ly_do || null,
      }),
    onSuccess: () => {
      message.success("Đã cập nhật thông tin nhân khẩu.");
      void qc.invalidateQueries({ queryKey: ["ho-khau-detail", selectedHkId] });
      void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
      void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể cập nhật nhân khẩu.")),
  });

  const importMut = useMutation({
    mutationFn: async ({ file, dryRun }: { file: File; dryRun: boolean }) => {
      const formData = new FormData();
      formData.append("file", file);
      const { data } = await apiClient.post<ImportReport>("/nhan-khau/import", formData, {
        params: { dry_run: dryRun },
        headers: { "Content-Type": "multipart/form-data" },
      });
      return data;
    },
    onSuccess: (report) => {
      if (report.committed) {
        message.success(
          `Đã import thành công ${report.created_residents} nhân khẩu (${report.created_households} hộ khẩu).`
        );
        void qc.invalidateQueries({ queryKey: ["ho-khau"] });
        void qc.invalidateQueries({ queryKey: ["can-ho"] });
        void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
        void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
      }
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể đọc tệp Excel.")),
  });

  return {
    householdsQuery,
    emptyApartmentsQuery,
    detailQuery,
    residentsQuery,
    createAptMut,
    createHkMut,
    changeHeadMut,
    splitHkMut,
    createResMut,
    updateResMut,
    importMut,
  };
}
