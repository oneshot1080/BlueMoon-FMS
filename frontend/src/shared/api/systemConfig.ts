import { useQuery } from "@tanstack/react-query";

import { apiClient } from "../../app/apiClient";

export interface PublicSystemConfig {
  building_name: string;
  app_subtitle: string;
  management_board_name: string;
  login_email_placeholder: string;
  sample_apartment_code: string;
  sample_period_hint: string;
  sample_fee_hint: string;
  sample_vehicle_hint: string;
}

export const DEFAULT_SYSTEM_CONFIG: PublicSystemConfig = {
  building_name: "Chung cư BlueMoon",
  app_subtitle: "Hệ thống Quản lý Thu phí & Dân cư",
  management_board_name: "Ban Quản trị Tòa nhà Chung cư BlueMoon",
  login_email_placeholder: "email@example.com",
  sample_apartment_code: "A-1205",
  sample_period_hint: "2026-11",
  sample_fee_hint: "Phí quản lý chung cư",
  sample_vehicle_hint: "29E2-123.45",
};

export function useSystemConfig(): PublicSystemConfig {
  const { data } = useQuery({
    queryKey: ["system-config"],
    staleTime: 60_000,
    queryFn: async () => (await apiClient.get<PublicSystemConfig>("/system/config")).data,
  });
  return data ?? DEFAULT_SYSTEM_CONFIG;
}
