import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { message } from "antd";
import axios from "axios";

import { apiClient } from "../../app/apiClient";
import type { AuthUser } from "../../app/authContext";

export interface CasbinPolicyItem {
  sub: string;
  obj: string;
  act: string;
}

export interface AuditLogItem {
  id: number;
  tai_khoan_id: string;
  hanh_dong: string;
  doi_tuong: string;
  du_lieu_thay_doi: Record<string, unknown> | null;
  dia_chi_ip: string | null;
  thoi_diem: string;
}

export interface SystemSettingItem {
  key: string;
  value: string;
  description: string | null;
}

function getErrMsg(err: unknown, fallback: string): string {
  return axios.isAxiosError(err) && err.response?.data?.detail
    ? String(err.response.data.detail)
    : fallback;
}

export function useAdminData() {
  const qc = useQueryClient();

  const usersQuery = useQuery({
    queryKey: ["admin-users"],
    queryFn: async () => (await apiClient.get<AuthUser[]>("/admin/users")).data,
  });

  const policiesQuery = useQuery({
    queryKey: ["admin-policies"],
    queryFn: async () => (await apiClient.get<CasbinPolicyItem[]>("/admin/casbin-policies")).data,
  });

  const auditQuery = useQuery({
    queryKey: ["admin-audit"],
    queryFn: async () =>
      (await apiClient.get<{ items: AuditLogItem[]; total: number }>("/admin/audit-logs")).data,
  });

  const settingsQuery = useQuery({
    queryKey: ["admin-settings"],
    queryFn: async () => (await apiClient.get<SystemSettingItem[]>("/admin/settings")).data,
  });

  const createUserMut = useMutation({
    mutationFn: (vals: { email: string; password: string; ho_ten: string; vai_tro: string }) =>
      apiClient.post("/admin/users", vals),
    onSuccess: () => {
      message.success("Đã tạo tài khoản.");
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
      void qc.invalidateQueries({ queryKey: ["admin-audit"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể tạo tài khoản.")),
  });

  const updateUserMut = useMutation({
    mutationFn: ({ id, ...body }: { id: string; is_active?: boolean; vai_tro?: string }) =>
      apiClient.patch(`/admin/users/${id}`, body),
    onSuccess: () => {
      message.success("Đã cập nhật tài khoản.");
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
      void qc.invalidateQueries({ queryKey: ["admin-audit"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể cập nhật tài khoản.")),
  });

  const addPolicyMut = useMutation({
    mutationFn: (vals: CasbinPolicyItem) => apiClient.post("/admin/casbin-policies", vals),
    onSuccess: () => {
      message.success("Đã thêm quy tắc phân quyền.");
      void qc.invalidateQueries({ queryKey: ["admin-policies"] });
      void qc.invalidateQueries({ queryKey: ["admin-audit"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể thêm quy tắc phân quyền.")),
  });

  const removePolicyMut = useMutation({
    mutationFn: (vals: CasbinPolicyItem) =>
      apiClient.delete("/admin/casbin-policies", { data: vals }),
    onSuccess: () => {
      message.success("Đã xóa quy tắc phân quyền.");
      void qc.invalidateQueries({ queryKey: ["admin-policies"] });
      void qc.invalidateQueries({ queryKey: ["admin-audit"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể xóa quy tắc phân quyền.")),
  });

  const saveSettingsMut = useMutation({
    mutationFn: (vals: Record<string, unknown>) => {
      const payload: Record<string, string> = {};
      for (const [k, v] of Object.entries(vals)) {
        if (typeof v === "boolean") {
          payload[k] = v ? "true" : "false";
        } else if (v !== undefined && v !== null) {
          payload[k] = String(v);
        }
      }
      return apiClient.patch("/admin/settings", { settings: payload });
    },
    onSuccess: () => {
      message.success("Đã lưu cấu hình hệ thống.");
      void qc.invalidateQueries({ queryKey: ["admin-settings"] });
      void qc.invalidateQueries({ queryKey: ["system-config"] });
      void qc.invalidateQueries({ queryKey: ["admin-audit"] });
    },
    onError: (e) => message.error(getErrMsg(e, "Không thể lưu cấu hình hệ thống.")),
  });

  return {
    usersQuery,
    policiesQuery,
    auditQuery,
    settingsQuery,
    createUserMut,
    updateUserMut,
    addPolicyMut,
    removePolicyMut,
    saveSettingsMut,
  };
}
