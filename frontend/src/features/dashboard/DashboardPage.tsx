import { useQuery } from "@tanstack/react-query";
import { Card, Col, Row, Statistic, Tag, Typography } from "antd";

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
      <Typography.Title level={4}>Tổng quan Hệ thống (SC02)</Typography.Title>
      <Tag color={healthQuery.isSuccess ? "green" : "orange"} style={{ marginBottom: 16 }}>
        API Backend: {healthQuery.isSuccess ? "Đang hoạt động" : "Chưa kết nối (chế độ khung Sprint 0)"}
      </Tag>
      <Row gutter={16}>
        <Col span={6}>
          <Card>
            <Statistic title="Tổng số hộ khẩu" value={0} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="Tổng nhân khẩu" value={0} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="Phải thu đợt hiện tại" value={formatVND(0)} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="Đã thu đợt hiện tại" value={formatVND(0)} />
          </Card>
        </Col>
      </Row>
    </div>
  );
}
