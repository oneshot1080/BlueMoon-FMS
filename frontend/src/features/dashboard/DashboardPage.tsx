import { useQuery } from "@tanstack/react-query";
import { Statistic, Tag, Typography } from "antd";

import { apiClient } from "../../app/apiClient";
import { useAuth } from "../../app/authContext";
import { GENDER_LABELS, RESIDENT_STATUS_LABELS, formatVND } from "../../shared/utils/format";

interface ResidentDemographics {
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

const AGE_BUCKET_LABELS: Record<string, string> = {
  "0-5": "Mầm non (0–5 tuổi)",
  "6-17": "Học sinh (6–17 tuổi)",
  "18-59": "Lao động (18–59 tuổi)",
  "60+": "Cao tuổi (60+ tuổi)",
};

export function DashboardPage() {
  const { user } = useAuth();
  const isToTruong = user?.vai_tro === "TO_TRUONG";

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

  const d = demoQuery.data;

  return (
    <div>
      <Typography.Title level={1} className="bm-page-title">
        Tổng quan Hệ thống (SC02)
      </Typography.Title>
      <Tag color={healthQuery.isSuccess ? "green" : "orange"} style={{ marginBottom: 20 }}>
        API Backend: {healthQuery.isSuccess ? "Đang hoạt động" : "Chưa kết nối"}
      </Tag>

      <div className="bm-kpi-grid">
        <div className="bm-kpi-item">
          <Statistic
            title={isToTruong ? "Hộ khẩu hiệu lực" : "Tổng số hộ khẩu"}
            value={d?.active_households ?? 0}
            suffix={d ? `/ ${d.total_apartments} căn` : undefined}
          />
        </div>
        <div className="bm-kpi-item">
          <Statistic
            title="Nhân khẩu đang cư trú"
            value={d?.active_total ?? 0}
          />
        </div>
        <div className="bm-kpi-item">
          <Statistic
            title={isToTruong ? "Tạm trú / Tạm vắng hiệu lực" : "Phải thu đợt hiện tại"}
            value={
              isToTruong
                ? `${d?.active_temp_residence ?? 0} / ${d?.active_temp_absence ?? 0}`
                : formatVND(0)
            }
          />
        </div>
        <div className="bm-kpi-item">
          <Statistic
            title={isToTruong ? "Hồ sơ sắp hết hạn (≤ 7 ngày)" : "Đã thu đợt hiện tại"}
            value={isToTruong ? d?.expiring_soon_temp ?? 0 : formatVND(0)}
          />
        </div>
      </div>

      {isToTruong && d && (
        <div className="bm-stats-grid">
          <div className="bm-stats-section">
            <Typography.Text strong>Theo trạng thái cư trú (UC15)</Typography.Text>
            {Object.entries(d.by_status).map(([key, count]) => (
              <div className="bm-stats-row" key={key}>
                <span>{RESIDENT_STATUS_LABELS[key]?.label ?? key}</span>
                <strong>{count}</strong>
              </div>
            ))}
          </div>

          <div className="bm-stats-section">
            <Typography.Text strong>Theo giới tính (đang cư trú)</Typography.Text>
            {Object.entries(d.by_gender).map(([key, count]) => (
              <div className="bm-stats-row" key={key}>
                <span>{GENDER_LABELS[key] ?? key}</span>
                <strong>{count}</strong>
              </div>
            ))}
          </div>

          <div className="bm-stats-section">
            <Typography.Text strong>Theo nhóm độ tuổi (đang cư trú)</Typography.Text>
            {Object.entries(d.by_age_group).map(([key, count]) => (
              <div className="bm-stats-row" key={key}>
                <span>{AGE_BUCKET_LABELS[key] ?? key}</span>
                <strong>{count}</strong>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
