import {
  DownloadOutlined,
  EditOutlined,
  EyeOutlined,
  HomeOutlined,
  PlusOutlined,
  SplitCellsOutlined,
  SwapOutlined,
  UploadOutlined,
  UserAddOutlined,
} from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Tabs,
  Typography,
  Upload,
  message,
} from "antd";
import dayjs from "dayjs";
import { useState } from "react";

import { apiClient } from "../../app/apiClient";
import { useAuth } from "../../app/authContext";
import { useSystemConfig } from "../../shared/api/systemConfig";
import {
  RESIDENT_STATUS_LABELS,
  downloadAuthenticatedBlob,
  formatDateVN,
  getApiErrorMessage,
} from "../../shared/utils/format";

interface CanHoItem {
  id: number;
  ma_can_ho: string;
  tang: number;
  dien_tich_m2: number;
  trang_thai: string;
}

interface HoKhauSummary {
  id: number;
  ma_ho_khau: string;
  can_ho_id: number;
  ma_can_ho: string;
  dien_tich_m2: number;
  chu_ho_id: number | null;
  ten_chu_ho: string | null;
  ngay_lap: string;
  trang_thai: string;
  ghi_chu: string | null;
}

interface HoKhauDetail {
  id: number;
  ma_ho_khau: string;
  can_ho: CanHoItem;
  chu_ho_id: number | null;
  ngay_lap: string;
  trang_thai: string;
  ghi_chu: string | null;
  nhan_khau: Array<{
    id: number;
    ho_ten: string;
    ngay_sinh: string;
    gioi_tinh: string;
    so_cccd: string | null;
    quan_he_chu_ho: string | null;
    email_lien_he: string | null;
    trang_thai: string;
  }>;
  lich_su: Array<{
    id: number;
    loai_bien_dong: string;
    noi_dung: string;
    thoi_diem: string;
  }>;
}

interface NhanKhauSummary {
  id: number;
  ho_khau_id: number;
  ma_ho_khau: string;
  ma_can_ho: string;
  ho_ten: string;
  ngay_sinh: string;
  gioi_tinh: string;
  so_cccd: string | null;
  quan_he_chu_ho: string | null;
  email_lien_he: string | null;
  trang_thai: string;
  is_chu_ho: boolean;
}

interface ImportReport {
  dry_run: boolean;
  committed: boolean;
  total_rows: number;
  valid_rows: number;
  created_apartments: number;
  created_households: number;
  created_residents: number;
  errors: Array<{ row_number: number; field: string; message: string }>;
}

const TEMPLATE_FILES: Record<string, string> = {
  residence: "01_CanHo_HoKhau_NhanKhau.xlsx",
  vehicle: "02_PhuongTien.xlsx",
  opening_debt: "03_CongNo_TonDauKy.xlsx",
};

export function HouseholdsPage() {
  const { user } = useAuth();
  const sysCfg = useSystemConfig();
  const isToTruong = user?.vai_tro === "TO_TRUONG";
  const qc = useQueryClient();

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
  const [editResTarget, setEditResTarget] = useState<{
    id: number;
    ho_ten: string;
    ngay_sinh: string;
    gioi_tinh: string;
    so_cccd: string | null;
    quan_he_chu_ho: string | null;
    email_lien_he: string | null;
    trang_thai: string;
  } | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importReport, setImportReport] = useState<ImportReport | null>(null);

  const [aptForm] = Form.useForm();
  const [hkForm] = Form.useForm();
  const [headForm] = Form.useForm();
  const [splitForm] = Form.useForm();
  const [addResForm] = Form.useForm();
  const [editResForm] = Form.useForm();

  const householdsQuery = useQuery({
    queryKey: ["ho-khau", searchText, page],
    queryFn: async () => {
      const { data } = await apiClient.get<{
        items: HoKhauSummary[];
        total: number;
        page: number;
        page_size: number;
      }>("/ho-khau", { params: { q: searchText || undefined, page, page_size: 10 } });
      return data;
    },
  });

  const emptyApartmentsQuery = useQuery({
    queryKey: ["can-ho", "TRONG"],
    queryFn: async () => {
      const { data } = await apiClient.get<CanHoItem[]>("/can-ho", {
        params: { trang_thai: "TRONG" },
      });
      return data;
    },
    enabled: hkModalOpen || splitOpen,
  });

  const detailQuery = useQuery({
    queryKey: ["ho-khau-detail", selectedHkId],
    queryFn: async () => {
      const { data } = await apiClient.get<HoKhauDetail>(`/ho-khau/${selectedHkId}`);
      return data;
    },
    enabled: selectedHkId !== null,
  });

  const createAptMut = useMutation({
    mutationFn: (vals: { ma_can_ho: string; tang: number; dien_tich_m2: number }) =>
      apiClient.post("/can-ho", vals),
    onSuccess: () => {
      message.success("Đã thêm căn hộ mới.");
      setAptModalOpen(false);
      aptForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["can-ho"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể thêm căn hộ.")),
  });

  const createHkMut = useMutation({
    mutationFn: (vals: {
      can_ho_id: number;
      ngay_lap: dayjs.Dayjs;
      ghi_chu?: string;
      ho_ten: string;
      ngay_sinh: dayjs.Dayjs;
      gioi_tinh: string;
      so_cccd?: string;
      email_lien_he?: string;
    }) =>
      apiClient.post("/ho-khau", {
        can_ho_id: vals.can_ho_id,
        ngay_lap: vals.ngay_lap.format("YYYY-MM-DD"),
        ghi_chu: vals.ghi_chu,
        chu_ho: {
          ho_ten: vals.ho_ten,
          ngay_sinh: vals.ngay_sinh.format("YYYY-MM-DD"),
          gioi_tinh: vals.gioi_tinh,
          so_cccd: vals.so_cccd || null,
          email_lien_he: vals.email_lien_he || null,
        },
      }),
    onSuccess: () => {
      message.success("Đã lập hộ khẩu mới.");
      setHkModalOpen(false);
      hkForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["ho-khau"] });
      void qc.invalidateQueries({ queryKey: ["can-ho"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể lập hộ khẩu.")),
  });

  const changeHeadMut = useMutation({
    mutationFn: (vals: { new_chu_ho_id: number; ly_do?: string }) =>
      apiClient.post(`/ho-khau/${selectedHkId}/doi-chu-ho`, vals),
    onSuccess: () => {
      message.success("Đã đổi chủ hộ thành công.");
      setChangeHeadOpen(false);
      headForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["ho-khau"] });
      void qc.invalidateQueries({ queryKey: ["ho-khau-detail", selectedHkId] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể đổi chủ hộ.")),
  });

  const splitHkMut = useMutation({
    mutationFn: (vals: {
      target_can_ho_id: number;
      member_ids: number[];
      new_chu_ho_id: number;
      ngay_lap: dayjs.Dayjs;
    }) =>
      apiClient.post(`/ho-khau/${selectedHkId}/tach-ho`, {
        ...vals,
        ngay_lap: vals.ngay_lap.format("YYYY-MM-DD"),
      }),
    onSuccess: () => {
      message.success("Đã tách hộ khẩu sang căn hộ mới.");
      setSplitOpen(false);
      splitForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["ho-khau"] });
      void qc.invalidateQueries({ queryKey: ["can-ho"] });
      void qc.invalidateQueries({ queryKey: ["ho-khau-detail", selectedHkId] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể tách hộ khẩu.")),
  });

  const residentsQuery = useQuery({
    queryKey: ["nhan-khau", resSearch, resStatus, resPage],
    enabled: isToTruong && activeTab === "residents",
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: NhanKhauSummary[]; total: number }>(
        "/nhan-khau",
        {
          params: {
            q: resSearch || undefined,
            trang_thai: resStatus || undefined,
            page: resPage,
            page_size: 10,
          },
        }
      );
      return data;
    },
  });

  const createResMut = useMutation({
    mutationFn: (vals: {
      ho_ten: string;
      ngay_sinh: dayjs.Dayjs;
      gioi_tinh: string;
      so_cccd?: string;
      quan_he_chu_ho?: string;
      email_lien_he?: string;
      trang_thai: string;
    }) =>
      apiClient.post("/nhan-khau", {
        ho_khau_id: selectedHkId,
        ho_ten: vals.ho_ten,
        ngay_sinh: vals.ngay_sinh.format("YYYY-MM-DD"),
        gioi_tinh: vals.gioi_tinh,
        so_cccd: vals.so_cccd || null,
        quan_he_chu_ho: vals.quan_he_chu_ho || "Thành viên",
        email_lien_he: vals.email_lien_he || null,
        trang_thai: vals.trang_thai,
      }),
    onSuccess: () => {
      message.success("Đã thêm nhân khẩu vào hộ.");
      setAddResOpen(false);
      addResForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["ho-khau-detail", selectedHkId] });
      void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
      void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể thêm nhân khẩu.")),
  });

  const updateResMut = useMutation({
    mutationFn: ({
      id,
      ...vals
    }: {
      id: number;
      ho_ten?: string;
      ngay_sinh?: dayjs.Dayjs;
      gioi_tinh?: string;
      so_cccd?: string;
      update_cccd?: boolean;
      quan_he_chu_ho?: string;
      email_lien_he?: string;
      trang_thai?: string;
      ly_do?: string;
    }) =>
      apiClient.patch(`/nhan-khau/${id}`, {
        ho_ten: vals.ho_ten,
        ngay_sinh: vals.ngay_sinh ? vals.ngay_sinh.format("YYYY-MM-DD") : undefined,
        gioi_tinh: vals.gioi_tinh,
        so_cccd: vals.so_cccd || null,
        update_cccd: vals.update_cccd,
        quan_he_chu_ho: vals.quan_he_chu_ho,
        email_lien_he: vals.email_lien_he || null,
        trang_thai: vals.trang_thai,
        ly_do: vals.ly_do || null,
      }),
    onSuccess: () => {
      message.success("Đã cập nhật thông tin nhân khẩu.");
      setEditResTarget(null);
      editResForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["ho-khau-detail", selectedHkId] });
      void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
      void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể cập nhật nhân khẩu.")),
  });

  const importMut = useMutation({
    mutationFn: async ({ file, dryRun }: { file: File; dryRun: boolean }) => {
      const formData = new FormData();
      formData.append("file", file);
      const { data } = await apiClient.post<ImportReport>("/nhan-khau/import", formData, {
        params: { dry_run: dryRun },
        headers: { "Content-Type": "multipart/form-data" },
      });
      return data;
    },
    onSuccess: (report) => {
      setImportReport(report);
      if (report.committed) {
        message.success(
          `Đã import thành công ${report.created_residents} nhân khẩu (${report.created_households} hộ khẩu).`
        );
        void qc.invalidateQueries({ queryKey: ["ho-khau"] });
        void qc.invalidateQueries({ queryKey: ["can-ho"] });
        void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
        void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
      }
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể đọc tệp Excel.")),
  });

  const handleDownloadTemplate = async (kind: string) => {
    try {
      const resp = await apiClient.get("/nhan-khau/import/template", {
        params: { kind },
        responseType: "blob",
      });
      const url = window.URL.createObjectURL(new Blob([resp.data]));
      const a = document.createElement("a");
      a.href = url;
      a.download = TEMPLATE_FILES[kind] ?? "template.xlsx";
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      message.error(getApiErrorMessage(e, "Không thể tải tệp mẫu."));
    }
  };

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
            <Button
              icon={<UploadOutlined />}
              onClick={() => {
                setImportReport(null);
                setImportFile(null);
                setImportOpen(true);
              }}
            >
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
                                onClick={() => {
                                  setEditResTarget(r);
                                  editResForm.setFieldsValue({
                                    ho_ten: r.ho_ten,
                                    ngay_sinh: dayjs(r.ngay_sinh),
                                    gioi_tinh: r.gioi_tinh,
                                    so_cccd: r.so_cccd ?? "",
                                    quan_he_chu_ho: r.quan_he_chu_ho ?? "",
                                    email_lien_he: r.email_lien_he ?? "",
                                    trang_thai: r.trang_thai,
                                    ly_do: "",
                                  });
                                }}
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

      {/* Drawer Chi tiết Hộ khẩu (SC04) */}
      <Drawer
        title={`Chi tiết Hộ khẩu ${detailQuery.data?.ma_ho_khau ?? ""}`}
        open={selectedHkId !== null}
        width={760}
        onClose={() => setSelectedHkId(null)}
        extra={
          isToTruong &&
          detailQuery.data?.trang_thai === "HIEU_LUC" && (
            <Space>
              <Button type="primary" icon={<UserAddOutlined />} onClick={() => setAddResOpen(true)}>
                Thêm nhân khẩu
              </Button>
              <Button icon={<SwapOutlined />} onClick={() => setChangeHeadOpen(true)}>
                Đổi chủ hộ
              </Button>
              <Button icon={<SplitCellsOutlined />} onClick={() => setSplitOpen(true)}>
                Tách hộ
              </Button>
            </Space>
          )
        }
      >
        {detailQuery.data && (
          <>
            <Descriptions bordered size="small" column={2} style={{ marginBottom: 16 }}>
              <Descriptions.Item label="Mã hộ">{detailQuery.data.ma_ho_khau}</Descriptions.Item>
              <Descriptions.Item label="Căn hộ">
                {detailQuery.data.can_ho.ma_can_ho} (Tầng {detailQuery.data.can_ho.tang} –{" "}
                {detailQuery.data.can_ho.dien_tich_m2} m²)
              </Descriptions.Item>
              <Descriptions.Item label="Ngày lập">
                {formatDateVN(detailQuery.data.ngay_lap)}
              </Descriptions.Item>
              <Descriptions.Item label="Ghi chú">{detailQuery.data.ghi_chu ?? "—"}</Descriptions.Item>
            </Descriptions>

            <Tabs
              items={[
                {
                  key: "members",
                  label: `Nhân khẩu (${detailQuery.data.nhan_khau.length})`,
                  children: (
                    <Table
                      size="small"
                      rowKey="id"
                      pagination={false}
                      dataSource={detailQuery.data.nhan_khau}
                      columns={[
                        { title: "Họ tên", dataIndex: "ho_ten" },
                        { title: "Quan hệ", dataIndex: "quan_he_chu_ho" },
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
                        ...(isToTruong
                          ? [
                              {
                                title: "Thao tác",
                                render: (_: unknown, m: HoKhauDetail["nhan_khau"][number]) => (
                                  <Button
                                    size="small"
                                    icon={<EditOutlined />}
                                    onClick={() => {
                                      setEditResTarget(m);
                                      editResForm.setFieldsValue({
                                        ho_ten: m.ho_ten,
                                        ngay_sinh: dayjs(m.ngay_sinh),
                                        gioi_tinh: m.gioi_tinh,
                                        so_cccd: m.so_cccd ?? "",
                                        quan_he_chu_ho: m.quan_he_chu_ho ?? "",
                                        email_lien_he: m.email_lien_he ?? "",
                                        trang_thai: m.trang_thai,
                                        ly_do: "",
                                      });
                                    }}
                                  >
                                    Sửa
                                  </Button>
                                ),
                              },
                            ]
                          : []),
                      ]}
                    />
                  ),
                },
                {
                  key: "history",
                  label: `Lịch sử biến động (${detailQuery.data.lich_su.length})`,
                  children: (
                    <Table
                      size="small"
                      rowKey="id"
                      pagination={false}
                      dataSource={detailQuery.data.lich_su}
                      columns={[
                        { title: "Thời điểm", dataIndex: "thoi_diem", render: formatDateVN },
                        { title: "Loại", dataIndex: "loai_bien_dong" },
                        { title: "Nội dung", dataIndex: "noi_dung" },
                      ]}
                    />
                  ),
                },
              ]}
            />
          </>
        )}
      </Drawer>

      {/* Modal Thêm căn hộ */}
      <Modal
        title="Thêm căn hộ mới"
        open={aptModalOpen}
        onCancel={() => setAptModalOpen(false)}
        onOk={() => aptForm.submit()}
        confirmLoading={createAptMut.isPending}
      >
        <Form form={aptForm} layout="vertical" onFinish={(v) => createAptMut.mutate(v)}>
          <Form.Item label="Mã căn hộ" name="ma_can_ho" rules={[{ required: true }]}>
            <Input placeholder={sysCfg.sample_apartment_code} />
          </Form.Item>
          <Form.Item label="Tầng" name="tang" rules={[{ required: true }]}>
            <InputNumber min={1} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Diện tích (m²)" name="dien_tich_m2" rules={[{ required: true }]}>
            <InputNumber min={10} step={0.5} style={{ width: "100%" }} />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal Lập hộ khẩu mới */}
      <Modal
        title="Lập hộ khẩu mới kèm Chủ hộ"
        open={hkModalOpen}
        onCancel={() => setHkModalOpen(false)}
        onOk={() => hkForm.submit()}
        confirmLoading={createHkMut.isPending}
      >
        <Form
          form={hkForm}
          layout="vertical"
          initialValues={{ ngay_lap: dayjs(), gioi_tinh: "NAM" }}
          onFinish={(v) => createHkMut.mutate(v)}
        >
          <Form.Item label="Căn hộ trống" name="can_ho_id" rules={[{ required: true }]}>
            <Select
              placeholder="Chọn căn hộ chưa có hộ khẩu hiệu lực"
              options={(emptyApartmentsQuery.data ?? []).map((a) => ({
                value: a.id,
                label: `${a.ma_can_ho} (${a.dien_tich_m2} m²)`,
              }))}
            />
          </Form.Item>
          <Form.Item label="Ngày lập hộ" name="ngay_lap" rules={[{ required: true }]}>
            <DatePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Họ tên chủ hộ" name="ho_ten" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item label="Ngày sinh chủ hộ" name="ngay_sinh" rules={[{ required: true }]}>
            <DatePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Giới tính" name="gioi_tinh" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "NAM", label: "Nam" },
                { value: "NU", label: "Nữ" },
                { value: "KHAC", label: "Khác" },
              ]}
            />
          </Form.Item>
          <Form.Item label="Số CCCD (12 chữ số)" name="so_cccd">
            <Input maxLength={12} placeholder="001099012345" />
          </Form.Item>
          <Form.Item label="Email liên hệ nhận nhắc nợ" name="email_lien_he">
            <Input type="email" />
          </Form.Item>
          <Form.Item label="Ghi chú" name="ghi_chu">
            <Input />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal Đổi chủ hộ */}
      <Modal
        title="Đổi chủ hộ (DOI_CHU_HO)"
        open={changeHeadOpen}
        onCancel={() => setChangeHeadOpen(false)}
        onOk={() => headForm.submit()}
        confirmLoading={changeHeadMut.isPending}
      >
        <Form form={headForm} layout="vertical" onFinish={(v) => changeHeadMut.mutate(v)}>
          <Form.Item label="Chủ hộ mới" name="new_chu_ho_id" rules={[{ required: true }]}>
            <Select
              options={(detailQuery.data?.nhan_khau ?? []).map((m) => ({
                value: m.id,
                label: `${m.ho_ten} (${m.quan_he_chu_ho ?? ""})`,
              }))}
            />
          </Form.Item>
          <Form.Item label="Lý do" name="ly_do">
            <Input />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal Tách hộ */}
      <Modal
        title="Tách hộ sang căn hộ trống (TACH_HO)"
        open={splitOpen}
        onCancel={() => setSplitOpen(false)}
        onOk={() => splitForm.submit()}
        confirmLoading={splitHkMut.isPending}
      >
        <Form
          form={splitForm}
          layout="vertical"
          initialValues={{ ngay_lap: dayjs() }}
          onFinish={(v) => splitHkMut.mutate(v)}
        >
          <Form.Item label="Căn hộ đích (đang trống)" name="target_can_ho_id" rules={[{ required: true }]}>
            <Select
              options={(emptyApartmentsQuery.data ?? []).map((a) => ({
                value: a.id,
                label: `${a.ma_can_ho} (${a.dien_tich_m2} m²)`,
              }))}
            />
          </Form.Item>
          <Form.Item label="Nhân khẩu chuyển sang hộ mới" name="member_ids" rules={[{ required: true }]}>
            <Select
              mode="multiple"
              options={(detailQuery.data?.nhan_khau ?? [])
                .filter((m) => m.id !== detailQuery.data?.chu_ho_id)
                .map((m) => ({ value: m.id, label: m.ho_ten }))}
            />
          </Form.Item>
          <Form.Item label="Chủ hộ mới (thuộc danh sách trên)" name="new_chu_ho_id" rules={[{ required: true }]}>
            <Select
              options={(detailQuery.data?.nhan_khau ?? [])
                .filter((m) => m.id !== detailQuery.data?.chu_ho_id)
                .map((m) => ({ value: m.id, label: m.ho_ten }))}
            />
          </Form.Item>
          <Form.Item label="Ngày lập hộ mới" name="ngay_lap" rules={[{ required: true }]}>
            <DatePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal Thêm nhân khẩu (UC05) */}
      <Modal
        title="Thêm nhân khẩu vào hộ"
        open={addResOpen}
        onCancel={() => setAddResOpen(false)}
        onOk={() => addResForm.submit()}
        confirmLoading={createResMut.isPending}
      >
        <Form
          form={addResForm}
          layout="vertical"
          initialValues={{ gioi_tinh: "NAM", trang_thai: "THUONG_TRU", quan_he_chu_ho: "Thành viên" }}
          onFinish={(v) => createResMut.mutate(v)}
        >
          <Form.Item label="Họ tên" name="ho_ten" rules={[{ required: true, min: 2 }]}>
            <Input />
          </Form.Item>
          <Space style={{ width: "100%" }} size={12}>
            <Form.Item label="Ngày sinh" name="ngay_sinh" rules={[{ required: true }]}>
              <DatePicker format="DD/MM/YYYY" />
            </Form.Item>
            <Form.Item label="Giới tính" name="gioi_tinh" rules={[{ required: true }]}>
              <Select
                style={{ width: 120 }}
                options={[
                  { value: "NAM", label: "Nam" },
                  { value: "NU", label: "Nữ" },
                  { value: "KHAC", label: "Khác" },
                ]}
              />
            </Form.Item>
          </Space>
          <Form.Item label="Quan hệ với chủ hộ" name="quan_he_chu_ho">
            <Input placeholder="Vợ / Chồng / Con / Thành viên" />
          </Form.Item>
          <Form.Item label="Số CCCD (12 chữ số, để trống nếu là trẻ em)" name="so_cccd">
            <Input maxLength={12} placeholder="001099012345" />
          </Form.Item>
          <Form.Item label="Email liên hệ" name="email_lien_he">
            <Input type="email" />
          </Form.Item>
          <Form.Item label="Trạng thái cư trú" name="trang_thai" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "THUONG_TRU", label: "Thường trú" },
                { value: "TAM_TRU", label: "Tạm trú" },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal Sửa / Chuyển trạng thái nhân khẩu (BR05) */}
      <Modal
        title={`Cập nhật nhân khẩu (${editResTarget?.ho_ten ?? ""})`}
        open={editResTarget !== null}
        onCancel={() => setEditResTarget(null)}
        onOk={() => editResForm.submit()}
        confirmLoading={updateResMut.isPending}
      >
        <Form
          form={editResForm}
          layout="vertical"
          onFinish={(v) =>
            editResTarget &&
            updateResMut.mutate({
              id: editResTarget.id,
              ...v,
              update_cccd: (v.so_cccd ?? "") !== (editResTarget.so_cccd ?? ""),
            })
          }
        >
          <Form.Item label="Họ tên" name="ho_ten" rules={[{ required: true, min: 2 }]}>
            <Input />
          </Form.Item>
          <Space style={{ width: "100%" }} size={12}>
            <Form.Item label="Ngày sinh" name="ngay_sinh" rules={[{ required: true }]}>
              <DatePicker format="DD/MM/YYYY" />
            </Form.Item>
            <Form.Item label="Giới tính" name="gioi_tinh" rules={[{ required: true }]}>
              <Select
                style={{ width: 120 }}
                options={[
                  { value: "NAM", label: "Nam" },
                  { value: "NU", label: "Nữ" },
                  { value: "KHAC", label: "Khác" },
                ]}
              />
            </Form.Item>
          </Space>
          <Form.Item label="Quan hệ với chủ hộ" name="quan_he_chu_ho">
            <Input />
          </Form.Item>
          <Form.Item label="Số CCCD (12 chữ số)" name="so_cccd">
            <Input maxLength={12} />
          </Form.Item>
          <Form.Item label="Trạng thái cư trú" name="trang_thai">
            <Select
              options={Object.entries(RESIDENT_STATUS_LABELS).map(([k, v]) => ({
                value: k,
                label: v.label,
              }))}
            />
          </Form.Item>
          <Form.Item label="Lý do biến động (khi chuyển đi / khai tử)" name="ly_do">
            <Input placeholder="Chuyển sang địa phương khác..." />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal Import Excel & Tải bộ 3 mẫu Data Migration (UC05, UC20) */}
      <Modal
        title="Nhập dữ liệu dân cư từ Excel"
        open={importOpen}
        width={720}
        onCancel={() => setImportOpen(false)}
        footer={null}
      >
        <Typography.Paragraph>
          Tải bộ tệp Excel mẫu chuẩn (đã định dạng sẵn ngày sinh và 12 chữ số CCCD):
        </Typography.Paragraph>
        <Space wrap style={{ marginBottom: 16 }}>
          <Button
            icon={<DownloadOutlined />}
            onClick={() => void handleDownloadTemplate("residence")}
          >
            01. Căn hộ – Hộ khẩu – Nhân khẩu
          </Button>
          <Button icon={<DownloadOutlined />} onClick={() => void handleDownloadTemplate("vehicle")}>
            02. Phương tiện
          </Button>
          <Button
            icon={<DownloadOutlined />}
            onClick={() => void handleDownloadTemplate("opening_debt")}
          >
            03. Công nợ tồn đầu kỳ
          </Button>
        </Space>

        <div style={{ marginBottom: 16 }}>
          <Upload
            accept=".xlsx"
            maxCount={1}
            beforeUpload={(file) => {
              setImportFile(file);
              setImportReport(null);
              return false;
            }}
            onRemove={() => {
              setImportFile(null);
              setImportReport(null);
            }}
          >
            <Button icon={<UploadOutlined />}>Chọn tệp .xlsx để kiểm tra / nhập</Button>
          </Upload>
        </div>

        <Space style={{ marginBottom: 16 }}>
          <Button
            disabled={!importFile}
            loading={importMut.isPending}
            onClick={() => importFile && importMut.mutate({ file: importFile, dryRun: true })}
          >
            Kiểm tra dữ liệu trước
          </Button>
          <Button
            type="primary"
            disabled={!importFile}
            loading={importMut.isPending}
            onClick={() => importFile && importMut.mutate({ file: importFile, dryRun: false })}
          >
            Xác nhận nhập dữ liệu
          </Button>
        </Space>

        {importReport && (
          <>
            <Alert
              type={importReport.errors.length === 0 ? "success" : "error"}
              showIcon
              style={{ marginBottom: 12 }}
              message={
                importReport.committed
                  ? `Đã ghi chính thức: ${importReport.created_apartments} căn hộ, ${importReport.created_households} hộ khẩu, ${importReport.created_residents} nhân khẩu.`
                  : importReport.errors.length === 0
                    ? `Kiểm tra hợp lệ (${importReport.valid_rows}/${importReport.total_rows} dòng). Dự kiến tạo ${importReport.created_apartments} căn hộ, ${importReport.created_households} hộ khẩu, ${importReport.created_residents} nhân khẩu.`
                    : `Phát hiện ${importReport.errors.length} lỗi trong ${importReport.total_rows} dòng. Không có dữ liệu nào bị ghi dở.`
              }
            />
            {importReport.errors.length > 0 && (
              <Table
                size="small"
                rowKey={(r) => `${r.row_number}-${r.field}`}
                pagination={{ pageSize: 5 }}
                dataSource={importReport.errors}
                columns={[
                  { title: "Dòng", dataIndex: "row_number", width: 80 },
                  { title: "Cột", dataIndex: "field", width: 140 },
                  { title: "Chi tiết lỗi", dataIndex: "message" },
                ]}
              />
            )}
          </>
        )}
      </Modal>
    </div>
  );
}
