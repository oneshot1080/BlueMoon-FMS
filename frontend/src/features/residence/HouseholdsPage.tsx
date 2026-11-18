import {
  DownloadOutlined,
  EditOutlined,
  EyeOutlined,
  HomeOutlined,
  PlusOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { Button, Input, Select, Space, Table, Tabs, Tag, Typography } from "antd";
import { useState } from "react";

import { useAuth } from "../../app/authContext";
import { useSystemConfig } from "../../shared/api/systemConfig";
import { RESIDENT_STATUS_LABELS, downloadAuthenticatedBlob, formatDateVN } from "../../shared/utils/format";
import { HouseholdActionModals } from "./HouseholdActionModals";
import { HouseholdDetailDrawer } from "./HouseholdDetailDrawer";
import { ResidenceImportModal } from "./ResidenceImportModal";
import { ResidentActionModals } from "./ResidentActionModals";
import type { HoKhauSummary, NhanKhauSummary, ResidentEditable } from "./residenceTypes";
import { useHouseholdsData } from "./useHouseholdsData";

export function HouseholdsPage() {
  const { user } = useAuth();
  const sysCfg = useSystemConfig();
  const isToTruong = user?.vai_tro === "TO_TRUONG";

  const [activeTab, setActiveTab] = useState("households");
  const [searchText, setSearchText] = useState("");
  const [page, setPage] = useState(1);
  const [resSearch, setResSearch] = useState("");
  const [resStatus, setResStatus] = useState<string | undefined>(undefined);
  const [resPage, setResPage] = useState(1);

  const [aptModalOpen, setAptModalOpen] = useState(false);
  const [hkModalOpen, setHkModalOpen] = useState(false);
  const [selectedHkId, setSelectedHkId] = useState<number | null>(null);
  const [changeHeadOpen, setChangeHeadOpen] = useState(false);
  const [splitOpen, setSplitOpen] = useState(false);
  const [addResOpen, setAddResOpen] = useState(false);
  const [editResTarget, setEditResTarget] = useState<ResidentEditable | null>(null);
  const [importOpen, setImportOpen] = useState(false);

  const {
    householdsQuery,
    emptyApartmentsQuery,
    detailQuery,
    residentsQuery,
    createAptMut,
    createHkMut,
    changeHeadMut,
    splitHkMut,
    createResMut,
    updateResMut,
    importMut,
  } = useHouseholdsData({
    searchText,
    page,
    resSearch,
    resStatus,
    resPage,
    isToTruong,
    activeTab,
    selectedHkId,
    loadEmptyApartments: hkModalOpen || splitOpen,
  });

  return (
    <div>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }}>
        <Typography.Title level={1} className="bm-page-title" style={{ margin: 0 }}>
          Quản lý Hộ khẩu &amp; Nhân khẩu
        </Typography.Title>
        {isToTruong && (
          <Space wrap>
            <Button
              icon={<DownloadOutlined />}
              onClick={() =>
                void downloadAuthenticatedBlob("/bao-cao/dan-cu.xlsx", "BaoCao_DanCu_BlueMoon.xlsx")
              }
            >
              Xuất Excel Dân cư
            </Button>
            <Button icon={<UploadOutlined />} onClick={() => setImportOpen(true)}>
              Nhập từ Excel
            </Button>
            <Button icon={<HomeOutlined />} onClick={() => setAptModalOpen(true)}>
              Thêm căn hộ
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setHkModalOpen(true)}>
              Lập hộ khẩu mới
            </Button>
          </Space>
        )}
      </Space>

      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        items={[
          {
            key: "households",
            label: "Hộ khẩu & Căn hộ",
            children: (
              <>
                <Input.Search
                  placeholder={`Tìm theo số căn hộ (${sysCfg.sample_apartment_code}), mã hộ (HK-${sysCfg.sample_apartment_code}) hoặc tên chủ hộ...`}
                  allowClear
                  onSearch={(v) => {
                    setPage(1);
                    setSearchText(v);
                  }}
                  style={{ maxWidth: 480, marginBottom: 16 }}
                />

                <Table<HoKhauSummary>
                  rowKey="id"
                  loading={householdsQuery.isLoading}
                  dataSource={householdsQuery.data?.items ?? []}
                  pagination={{
                    current: page,
                    pageSize: 10,
                    total: householdsQuery.data?.total ?? 0,
                    onChange: (p) => setPage(p),
                  }}
                  columns={[
                    { title: "Mã hộ khẩu", dataIndex: "ma_ho_khau" },
                    { title: "Căn hộ", dataIndex: "ma_can_ho" },
                    { title: "Diện tích (m²)", dataIndex: "dien_tich_m2" },
                    { title: "Chủ hộ", dataIndex: "ten_chu_ho", render: (v) => v ?? "—" },
                    { title: "Ngày lập", dataIndex: "ngay_lap", render: (v) => formatDateVN(v) },
                    {
                      title: "Trạng thái",
                      dataIndex: "trang_thai",
                      render: (v: string) => (
                        <Tag color={v === "HIEU_LUC" ? "green" : "default"}>
                          {v === "HIEU_LUC" ? "Hiệu lực" : "Đã đóng"}
                        </Tag>
                      ),
                    },
                    {
                      title: "Thao tác",
                      render: (_, row) => (
                        <Button
                          size="small"
                          icon={<EyeOutlined />}
                          onClick={() => setSelectedHkId(row.id)}
                        >
                          Chi tiết
                        </Button>
                      ),
                    },
                  ]}
                />
              </>
            ),
          },
          ...(isToTruong
            ? [
                {
                  key: "residents",
                  label: "Tra cứu Nhân khẩu",
                  children: (
                    <>
                      <Space wrap style={{ marginBottom: 16 }}>
                        <Input.Search
                          placeholder="Tìm theo họ tên, 4 số cuối CCCD, căn hộ hoặc mã hộ..."
                          allowClear
                          onSearch={(v) => {
                            setResPage(1);
                            setResSearch(v);
                          }}
                          style={{ width: 380 }}
                        />
                        <Select
                          allowClear
                          placeholder="Trạng thái cư trú"
                          style={{ width: 180 }}
                          value={resStatus}
                          onChange={(v) => {
                            setResPage(1);
                            setResStatus(v);
                          }}
                          options={Object.entries(RESIDENT_STATUS_LABELS).map(([k, v]) => ({
                            value: k,
                            label: v.label,
                          }))}
                        />
                      </Space>
                      <Table<NhanKhauSummary>
                        rowKey="id"
                        loading={residentsQuery.isLoading}
                        dataSource={residentsQuery.data?.items ?? []}
                        pagination={{
                          current: resPage,
                          pageSize: 10,
                          total: residentsQuery.data?.total ?? 0,
                          onChange: (p) => setResPage(p),
                        }}
                        columns={[
                          { title: "Căn hộ", dataIndex: "ma_can_ho" },
                          { title: "Mã hộ", dataIndex: "ma_ho_khau" },
                          { title: "Họ tên", dataIndex: "ho_ten" },
                          { title: "Quan hệ", dataIndex: "quan_he_chu_ho", render: (v) => v ?? "—" },
                          { title: "Ngày sinh", dataIndex: "ngay_sinh", render: formatDateVN },
                          { title: "CCCD", dataIndex: "so_cccd", render: (v) => v ?? "—" },
                          {
                            title: "Trạng thái",
                            dataIndex: "trang_thai",
                            render: (v: string) => {
                              const info = RESIDENT_STATUS_LABELS[v] ?? {
                                label: v,
                                color: "default",
                              };
                              return <Tag color={info.color}>{info.label}</Tag>;
                            },
                          },
                          {
                            title: "Thao tác",
                            render: (_, r) => (
                              <Button
                                size="small"
                                icon={<EditOutlined />}
                                onClick={() => setEditResTarget(r)}
                              >
                                Sửa / Biến động
                              </Button>
                            ),
                          },
                        ]}
                      />
                    </>
                  ),
                },
              ]
            : []),
        ]}
      />

      <HouseholdDetailDrawer
        detail={detailQuery.data}
        open={selectedHkId !== null}
        isToTruong={isToTruong}
        onClose={() => setSelectedHkId(null)}
        onOpenAddResident={() => setAddResOpen(true)}
        onOpenChangeHead={() => setChangeHeadOpen(true)}
        onOpenSplit={() => setSplitOpen(true)}
        onEditResident={(member) => setEditResTarget(member)}
      />

      <HouseholdActionModals
        aptModalOpen={aptModalOpen}
        onCloseAptModal={() => setAptModalOpen(false)}
        createAptMut={createAptMut}
        hkModalOpen={hkModalOpen}
        onCloseHkModal={() => setHkModalOpen(false)}
        createHkMut={createHkMut}
        changeHeadOpen={changeHeadOpen}
        onCloseChangeHead={() => setChangeHeadOpen(false)}
        changeHeadMut={changeHeadMut}
        splitOpen={splitOpen}
        onCloseSplit={() => setSplitOpen(false)}
        splitHkMut={splitHkMut}
        emptyApartments={emptyApartmentsQuery.data ?? []}
        detail={detailQuery.data}
      />

      <ResidentActionModals
        addResOpen={addResOpen}
        onCloseAddRes={() => setAddResOpen(false)}
        createResMut={createResMut}
        editResTarget={editResTarget}
        onCloseEditRes={() => setEditResTarget(null)}
        updateResMut={updateResMut}
      />

      <ResidenceImportModal
        open={importOpen}
        onClose={() => setImportOpen(false)}
        importMut={importMut}
      />
    </div>
  );
}
