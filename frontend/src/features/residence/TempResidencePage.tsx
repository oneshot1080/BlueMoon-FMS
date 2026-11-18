import { CalendarOutlined, PlusOutlined, StopOutlined } from "@ant-design/icons";
import { Button, Form, Input, Popconfirm, Select, Space, Switch, Table, Tag, Typography } from "antd";
import { useState } from "react";

import { formatDateVN } from "../../shared/utils/format";
import { TempResidenceModals } from "./TempResidenceModals";
import { type TamTruItem, useTempResidenceData } from "./useTempResidenceData";

const TEMP_STATUS_MAP: Record<string, { label: string; color: string }> = {
  HIEU_LUC: { label: "Hiệu lực", color: "green" },
  HET_HAN: { label: "Hết hạn", color: "orange" },
  DA_HUY: { label: "Đã hủy", color: "red" },
};

export function TempResidencePage() {
  const [searchText, setSearchText] = useState("");
  const [filterLoai, setFilterLoai] = useState<string | undefined>(undefined);
  const [filterStatus, setFilterStatus] = useState<string | undefined>(undefined);
  const [expiringOnly, setExpiringOnly] = useState(false);
  const [page, setPage] = useState(1);

  const [createOpen, setCreateOpen] = useState(false);
  const [extendTarget, setExtendTarget] = useState<TamTruItem | null>(null);
  const [form] = Form.useForm();
  const watchLoai = Form.useWatch("loai", form) ?? "TAM_TRU";
  const watchCreateNk = Form.useWatch("create_nhan_khau", form) ?? false;

  const { listQuery, apartmentsQuery, activeResidentsQuery, createMut, updateMut } =
    useTempResidenceData({
      searchText,
      filterLoai,
      filterStatus,
      expiringOnly,
      page,
      createOpen,
      loadActiveResidents: watchLoai === "TAM_VANG",
    });

  return (
    <div>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }}>
        <Typography.Title level={1} className="bm-page-title" style={{ margin: 0 }}>
          Quản lý Tạm trú &amp; Tạm vắng
        </Typography.Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
          Đăng ký mới
        </Button>
      </Space>

      <Space wrap style={{ marginBottom: 16 }}>
        <Input.Search
          placeholder="Tìm theo tên khách, căn hộ hoặc 4 số cuối CCCD..."
          allowClear
          onSearch={(v) => {
            setPage(1);
            setSearchText(v);
          }}
          style={{ width: 320 }}
        />
        <Select
          allowClear
          placeholder="Loại hồ sơ"
          style={{ width: 150 }}
          value={filterLoai}
          onChange={(v) => {
            setPage(1);
            setFilterLoai(v);
          }}
          options={[
            { value: "TAM_TRU", label: "Tạm trú" },
            { value: "TAM_VANG", label: "Tạm vắng" },
          ]}
        />
        <Select
          allowClear
          placeholder="Trạng thái"
          style={{ width: 150 }}
          value={filterStatus}
          onChange={(v) => {
            setPage(1);
            setFilterStatus(v);
          }}
          options={[
            { value: "HIEU_LUC", label: "Hiệu lực" },
            { value: "HET_HAN", label: "Hết hạn" },
            { value: "DA_HUY", label: "Đã hủy" },
          ]}
        />
        <Space>
          <Switch
            checked={expiringOnly}
            onChange={(v) => {
              setPage(1);
              setExpiringOnly(v);
            }}
          />
          <Typography.Text>Sắp hết hạn (≤ 7 ngày)</Typography.Text>
        </Space>
      </Space>

      <Table<TamTruItem>
        rowKey="id"
        loading={listQuery.isLoading}
        dataSource={listQuery.data?.items ?? []}
        pagination={{
          current: page,
          pageSize: 10,
          total: listQuery.data?.total ?? 0,
          onChange: (p) => setPage(p),
        }}
        columns={[
          {
            title: "Loại",
            dataIndex: "loai",
            render: (v: string) => (
              <Tag color={v === "TAM_TRU" ? "blue" : "orange"}>
                {v === "TAM_TRU" ? "Tạm trú" : "Tạm vắng"}
              </Tag>
            ),
          },
          { title: "Căn hộ", dataIndex: "ma_can_ho" },
          { title: "Họ tên", dataIndex: "ho_ten_khach" },
          { title: "CCCD", dataIndex: "so_cccd_khach", render: (v) => v ?? "—" },
          {
            title: "Thời hạn",
            render: (_, row) => `${formatDateVN(row.tu_ngay)} – ${formatDateVN(row.den_ngay)}`,
          },
          { title: "Lý do", dataIndex: "ly_do", render: (v) => v ?? "—" },
          {
            title: "Trạng thái",
            dataIndex: "trang_thai",
            render: (v: string) => {
              const info = TEMP_STATUS_MAP[v] ?? { label: v, color: "default" };
              return <Tag color={info.color}>{info.label}</Tag>;
            },
          },
          {
            title: "Thao tác",
            render: (_, row) =>
              row.trang_thai === "HIEU_LUC" ? (
                <Space>
                  <Button
                    size="small"
                    icon={<CalendarOutlined />}
                    onClick={() => setExtendTarget(row)}
                  >
                    Gia hạn
                  </Button>
                  <Popconfirm
                    title="Kết thúc hồ sơ tạm trú / tạm vắng này?"
                    onConfirm={() => updateMut.mutate({ id: row.id, trang_thai: "HET_HAN" })}
                  >
                    <Button size="small" icon={<StopOutlined />}>
                      Kết thúc
                    </Button>
                  </Popconfirm>
                </Space>
              ) : (
                "—"
              ),
          },
        ]}
      />

      <TempResidenceModals
        createOpen={createOpen}
        onCloseCreate={() => setCreateOpen(false)}
        form={form}
        watchLoai={watchLoai}
        watchCreateNk={watchCreateNk}
        apartments={apartmentsQuery.data ?? []}
        activeResidents={activeResidentsQuery.data ?? []}
        createMut={createMut}
        extendTarget={extendTarget}
        onCloseExtend={() => setExtendTarget(null)}
        updateMut={updateMut}
      />
    </div>
  );
}
