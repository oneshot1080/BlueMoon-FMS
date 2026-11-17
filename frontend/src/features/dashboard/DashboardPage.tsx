import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Statistic, Table, Typography } from "antd";
import { useNavigate } from "react-router-dom";

import { apiClient } from "../../app/apiClient";
import { type AuthUser, useAuth } from "../../app/authContext";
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

interface BillingStats {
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

const AGE_BUCKET_LABELS: Record<string, string> = {
  "0-5": "Mầm non (0–5 tuổi)",
  "6-17": "Học sinh (6–17 tuổi)",
  "18-59": "Lao động (18–59 tuổi)",
  "60+": "Cao tuổi (60+ tuổi)",
};

export function DashboardPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const isToTruong = user?.vai_tro === "TO_TRUONG";
  const isKeToan = user?.vai_tro === "KE_TOAN";
  const isAdmin = user?.vai_tro === "ADMIN";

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

  const d = demoQuery.data;
  const b = billingStatsQuery.data;
  const totalUsers = adminUsersQuery.data?.length ?? 0;
  const activeUsers = adminUsersQuery.data?.filter((u) => u.is_active).length ?? 0;
  const totalAuditLogs = adminAuditQuery.data?.total ?? 0;

  return (
    <div>
      <Typography.Title level={1} className="bm-page-title">
        Tổng quan Hệ thống
      </Typography.Title>
      {healthQuery.isError && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 20 }}
          message="Không thể kết nối tới máy chủ. Vui lòng kiểm tra lại kết nối mạng."
        />
      )}

      {isAdmin ? (
        <div className="bm-kpi-grid">
          <div className="bm-kpi-item">
            <Statistic title="Tổng tài khoản nội bộ" value={totalUsers} />
          </div>
          <div className="bm-kpi-item">
            <Statistic title="Tài khoản đang hoạt động" value={activeUsers} />
          </div>
          <div className="bm-kpi-item">
            <Statistic title="Nhật ký hoạt động ghi nhận" value={totalAuditLogs} />
          </div>
          <div className="bm-kpi-item" style={{ display: "flex", alignItems: "center" }}>
            <Button type="primary" onClick={() => navigate("/quan-tri")}>
              Mở trang Quản trị Hệ thống
            </Button>
          </div>
        </div>
      ) : (
        <div className="bm-kpi-grid">
          <div className="bm-kpi-item">
            <Statistic
              title={isKeToan ? "Tổng phải thu (toàn kỳ)" : "Hộ khẩu hiệu lực"}
              value={isKeToan ? formatVND(b?.total_due ?? 0) : d?.active_households ?? 0}
              suffix={!isKeToan && d ? `/ ${d.total_apartments} căn` : undefined}
            />
          </div>
          <div className="bm-kpi-item">
            <Statistic
              title={isKeToan ? "Tổng đã thu" : "Nhân khẩu đang cư trú"}
              value={isKeToan ? formatVND(b?.total_paid ?? 0) : d?.active_total ?? 0}
            />
          </div>
          <div className="bm-kpi-item">
            <Statistic
              title={isKeToan ? "Công nợ còn lại" : "Tạm trú / Tạm vắng hiệu lực"}
              value={
                isKeToan
                  ? formatVND(b?.total_remaining ?? 0)
                  : `${d?.active_temp_residence ?? 0} / ${d?.active_temp_absence ?? 0}`
              }
            />
          </div>
          <div className="bm-kpi-item">
            <Statistic
              title={isKeToan ? "Tỷ lệ thu hoàn thành" : "Hồ sơ sắp hết hạn (≤ 7 ngày)"}
              value={
                isKeToan ? `${b?.collection_rate_pct ?? 0}%` : d?.expiring_soon_temp ?? 0
              }
            />
          </div>
        </div>
      )}

      {isToTruong && d && (
        <div className="bm-stats-grid">
          <div className="bm-stats-section">
            <Typography.Text strong>Theo trạng thái cư trú</Typography.Text>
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

      {isKeToan && b && (
        <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 24, marginTop: 24 }}>
          <div>
            <Typography.Title level={2} style={{ fontSize: 16 }}>
              Tình hình thu phí theo Đợt
            </Typography.Title>
            <Table
              size="small"
              rowKey="dot_thu_id"
              pagination={false}
              dataSource={b.by_period}
              columns={[
                { title: "Đợt thu", dataIndex: "ten_dot" },
                { title: "Phải thu", dataIndex: "phai_thu", render: formatVND },
                { title: "Đã thu", dataIndex: "da_thu", render: formatVND },
                { title: "Còn lại", dataIndex: "con_lai", render: formatVND },
              ]}
            />
          </div>
          <div>
            <Typography.Title level={2} style={{ fontSize: 16 }}>
              Hộ còn nợ nhiều nhất
            </Typography.Title>
            <Table
              size="small"
              rowKey="ho_khau_id"
              pagination={false}
              dataSource={b.top_debtors}
              columns={[
                { title: "Căn hộ", dataIndex: "ma_can_ho" },
                { title: "Còn nợ", dataIndex: "con_lai", render: formatVND },
              ]}
            />
          </div>
        </div>
      )}
    </div>
  );
}
