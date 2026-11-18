import { useQuery } from "@tanstack/react-query";

import { apiClient } from "../../app/apiClient";
import type { AuthUser } from "../../app/authContext";

export interface ResidentDemographics {
  active_total: number;
  by_status: Record<string, number>;
  by_gender: Record<string, number>;
  by_age_group: Record<string, number>;
  total_apartments: number;
  occupied_apartments: number;
  active_households: number;
  active_temp_residence: number;
  active_temp_absence: number;
  expiring_soon_temp: number;
}

export interface BillingStats {
  total_due: number;
  total_paid: number;
  total_remaining: number;
  collection_rate_pct: number;
  by_period: Array<{
    dot_thu_id: number;
    ten_dot: string;
    trang_thai: string;
    phai_thu: number;
    da_thu: number;
    con_lai: number;
  }>;
  top_debtors: Array<{
    ho_khau_id: number;
    ma_ho_khau: string;
    ma_can_ho: string;
    con_lai: number;
  }>;
}

export function useDashboardData({
  isAdmin,
  isToTruong,
  isKeToan,
}: {
  isAdmin: boolean;
  isToTruong: boolean;
  isKeToan: boolean;
}) {
  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: async () => {
      const { data } = await apiClient.get<{ status: string; service: string; env: string }>(
        "/health"
      );
      return data;
    },
  });

  const demoQuery = useQuery({
    queryKey: ["resident-demographics"],
    enabled: isToTruong,
    queryFn: async () => (await apiClient.get<ResidentDemographics>("/thong-ke/dan-cu")).data,
  });

  const billingStatsQuery = useQuery({
    queryKey: ["billing-stats"],
    enabled: isKeToan,
    queryFn: async () => (await apiClient.get<BillingStats>("/thong-ke/thu-phi")).data,
  });

  const adminUsersQuery = useQuery({
    queryKey: ["dashboard-admin-users"],
    enabled: isAdmin,
    queryFn: async () => (await apiClient.get<AuthUser[]>("/admin/users")).data,
  });

  const adminAuditQuery = useQuery({
    queryKey: ["dashboard-admin-audit"],
    enabled: isAdmin,
    queryFn: async () =>
      (await apiClient.get<{ items: unknown[]; total: number }>("/admin/audit-logs")).data,
  });

  return { healthQuery, demoQuery, billingStatsQuery, adminUsersQuery, adminAuditQuery };
}
