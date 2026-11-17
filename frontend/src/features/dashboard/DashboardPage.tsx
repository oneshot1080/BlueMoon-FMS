import { useQuery } from "@tanstack/react-query";
import { Statistic, Tag, Typography } from "antd";

import { apiClient } from "../../app/apiClient";
import { formatVND } from "../../shared/utils/format";

export function DashboardPage() {
  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: async () => {
      const { data } = await apiClient.get<{ status: string; service: string; env: string }>("/health");
      return data;
    },
  });

  return (
    <div>
      <Typography.Title level={1} className="bm-page-title">
        Tổng quan Hệ thống (SC02)
      </Typography.Title>
      <Tag color={healthQuery.isSuccess ? "green" : "orange"} style={{ marginBottom: 20 }}>
        API Backend: {healthQuery.isSuccess ? "Đang hoạt động" : "Chưa kết nối (chế độ khung Sprint 0)"}
      </Tag>
      <div className="bm-kpi-grid">
        <div className="bm-kpi-item">
          <Statistic title="Tổng số hộ khẩu" value={0} />
        </div>
        <div className="bm-kpi-item">
          <Statistic title="Tổng nhân khẩu" value={0} />
        </div>
        <div className="bm-kpi-item">
          <Statistic title="Phải thu đợt hiện tại" value={formatVND(0)} />
        </div>
        <div className="bm-kpi-item">
          <Statistic title="Đã thu đợt hiện tại" value={formatVND(0)} />
        </div>
      </div>
    </div>
  );
}
