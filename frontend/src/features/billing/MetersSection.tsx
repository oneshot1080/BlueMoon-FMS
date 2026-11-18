import { DownloadOutlined, ThunderboltOutlined, UploadOutlined } from "@ant-design/icons";
import type { UseQueryResult } from "@tanstack/react-query";
import { Button, Input, Space, Table, Typography } from "antd";

import { useSystemConfig } from "../../shared/api/systemConfig";
import { SERVICE_TYPE_LABELS, downloadAuthenticatedBlob } from "../../shared/utils/format";
import type { MeterItem } from "./useVehiclesMetersData";

interface Props {
  metersQuery: UseQueryResult<MeterItem[]>;
  onSearchPeriod: (ky: string) => void;
  onOpenImport: () => void;
  onOpenCreate: () => void;
}

export function MetersSection({ metersQuery, onSearchPeriod, onOpenImport, onOpenCreate }: Props) {
  const sysCfg = useSystemConfig();

  return (
    <>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 12 }}>
        <Typography.Title level={2} style={{ margin: 0, fontSize: 17 }}>
          Chỉ số Điện, Nước &amp; Gói Internet
        </Typography.Title>
        <Space>
          <Button
            icon={<DownloadOutlined />}
            onClick={() =>
              void downloadAuthenticatedBlob("/chi-so/template", "Mau_ChiSo_DienNuocInternet.xlsx")
            }
          >
            Tải file mẫu
          </Button>
          <Button icon={<UploadOutlined />} onClick={onOpenImport}>
            Nhập từ Excel
          </Button>
          <Button type="primary" icon={<ThunderboltOutlined />} onClick={onOpenCreate}>
            Nhập chỉ số lẻ
          </Button>
        </Space>
      </Space>

      <Input.Search
        placeholder={`Lọc kỳ tháng (VD: ${sysCfg.sample_period_hint})...`}
        allowClear
        onSearch={onSearchPeriod}
        style={{ maxWidth: 260, marginBottom: 12 }}
      />

      <Table<MeterItem>
        size="small"
        rowKey="id"
        loading={metersQuery.isLoading}
        dataSource={metersQuery.data ?? []}
        pagination={{ pageSize: 8 }}
        columns={[
          { title: "Căn hộ", dataIndex: "ma_can_ho" },
          { title: "Kỳ tháng", dataIndex: "ky_thang" },
          {
            title: "Dịch vụ",
            dataIndex: "loai_dich_vu",
            render: (v: string) => SERVICE_TYPE_LABELS[v] ?? v,
          },
          { title: "Chỉ số cũ", dataIndex: "chi_so_cu" },
          { title: "Chỉ số mới", dataIndex: "chi_so_moi" },
          { title: "Tiêu thụ", dataIndex: "tieu_thu" },
          { title: "Gói cước / Ghi chú", dataIndex: "ghi_chu_goi", render: (v) => v ?? "—" },
        ]}
      />
    </>
  );
}
