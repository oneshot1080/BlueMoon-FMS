import { CarOutlined, StopOutlined, UploadOutlined } from "@ant-design/icons";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { Button, Input, Popconfirm, Space, Table, Tag, Typography } from "antd";

import { formatDateVN } from "../../shared/utils/format";
import type { VehicleItem } from "./useVehiclesMetersData";

const VEHICLE_LABELS: Record<string, string> = {
  XE_MAY: "Xe máy",
  O_TO: "Ô tô",
  XE_DIEN: "Xe điện",
};

interface Props {
  vehiclesQuery: UseQueryResult<VehicleItem[]>;
  cancelVehMut: UseMutationResult<unknown, unknown, number>;
  onSearch: (q: string) => void;
  onOpenImport: () => void;
  onOpenCreate: () => void;
}

export function VehiclesSection({
  vehiclesQuery,
  cancelVehMut,
  onSearch,
  onOpenImport,
  onOpenCreate,
}: Props) {
  return (
    <>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 12 }}>
        <Typography.Title level={2} style={{ margin: 0, fontSize: 17 }}>
          Quản lý Phương tiện gửi xe
        </Typography.Title>
        <Space>
          <Button icon={<UploadOutlined />} onClick={onOpenImport}>
            Nhập từ Excel
          </Button>
          <Button type="primary" icon={<CarOutlined />} onClick={onOpenCreate}>
            Đăng ký xe mới
          </Button>
        </Space>
      </Space>

      <Input.Search
        placeholder="Tìm biển số xe hoặc căn hộ..."
        allowClear
        onSearch={onSearch}
        style={{ maxWidth: 320, marginBottom: 12 }}
      />

      <Table<VehicleItem>
        size="small"
        rowKey="id"
        loading={vehiclesQuery.isLoading}
        dataSource={vehiclesQuery.data ?? []}
        pagination={{ pageSize: 6 }}
        style={{ marginBottom: 28 }}
        columns={[
          { title: "Căn hộ", dataIndex: "ma_can_ho" },
          { title: "Mã hộ", dataIndex: "ma_ho_khau" },
          {
            title: "Loại xe",
            dataIndex: "loai_xe",
            render: (v: string) => VEHICLE_LABELS[v] ?? v,
          },
          { title: "Biển số", dataIndex: "bien_so" },
          { title: "Ngày bắt đầu", dataIndex: "ngay_bat_dau", render: formatDateVN },
          {
            title: "Trạng thái",
            dataIndex: "trang_thai",
            render: (v: string) => (
              <Tag color={v === "DANG_GUI" ? "green" : "default"}>
                {v === "DANG_GUI" ? "Đang gửi" : "Đã hủy"}
              </Tag>
            ),
          },
          {
            title: "Thao tác",
            render: (_, r) =>
              r.trang_thai === "DANG_GUI" ? (
                <Popconfirm
                  title={`Ngưng gửi xe ${r.bien_so}?`}
                  onConfirm={() => cancelVehMut.mutate(r.id)}
                >
                  <Button size="small" icon={<StopOutlined />}>
                    Ngưng gửi
                  </Button>
                </Popconfirm>
              ) : (
                "—"
              ),
          },
        ]}
      />
    </>
  );
}
