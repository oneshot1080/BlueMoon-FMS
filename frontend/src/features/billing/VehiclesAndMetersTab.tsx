import {
  CarOutlined,
  DownloadOutlined,
  PlusOutlined,
  StopOutlined,
  ThunderboltOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Button,
  DatePicker,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import dayjs from "dayjs";
import { useState } from "react";

import { apiClient } from "../../app/apiClient";
import { useSystemConfig } from "../../shared/api/systemConfig";
import {
  SERVICE_TYPE_LABELS,
  downloadAuthenticatedBlob,
  formatDateVN,
  getApiErrorMessage,
} from "../../shared/utils/format";

interface VehicleItem {
  id: number;
  ho_khau_id: number;
  ma_ho_khau: string;
  ma_can_ho: string;
  loai_xe: string;
  bien_so: string;
  ngay_bat_dau: string;
  trang_thai: string;
}

interface MeterItem {
  id: number;
  can_ho_id: number;
  ma_can_ho: string;
  ky_thang: string;
  loai_dich_vu: string;
  chi_so_cu: number;
  chi_so_moi: number;
  tieu_thu: number;
  ghi_chu_goi: string | null;
}

interface ImportReport {
  dry_run: boolean;
  committed: boolean;
  total_rows: number;
  imported_count: number;
  errors: Array<{ row_number: number; field: string; message: string }>;
}

const VEHICLE_LABELS: Record<string, string> = {
  XE_MAY: "Xe máy",
  O_TO: "Ô tô",
  XE_DIEN: "Xe điện",
};

export function VehiclesAndMetersTab() {
  const qc = useQueryClient();
  const sysCfg = useSystemConfig();
  const [vehQ, setVehQ] = useState("");
  const [vehModalOpen, setVehModalOpen] = useState(false);
  const [vehForm] = Form.useForm();

  const [meterKy, setMeterKy] = useState("");
  const [meterModalOpen, setMeterModalOpen] = useState(false);
  const [meterForm] = Form.useForm();
  const watchMeterService = Form.useWatch("loai_dich_vu", meterForm) ?? "DIEN";

  const [importKind, setImportKind] = useState<"vehicles" | "meters" | null>(null);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importReport, setImportReport] = useState<ImportReport | null>(null);

  const vehiclesQuery = useQuery({
    queryKey: ["phuong-tien", vehQ],
    queryFn: async () =>
      (await apiClient.get<VehicleItem[]>("/phuong-tien", { params: { q: vehQ || undefined } }))
        .data,
  });

  const metersQuery = useQuery({
    queryKey: ["chi-so", meterKy],
    queryFn: async () =>
      (
        await apiClient.get<MeterItem[]>("/chi-so", {
          params: { ky_thang: meterKy || undefined },
        })
      ).data,
  });

  const householdsQuery = useQuery({
    queryKey: ["ho-khau-billing-options"],
    enabled: vehModalOpen,
    queryFn: async () =>
      (
        await apiClient.get<{ items: Array<{ id: number; ma_ho_khau: string; ma_can_ho: string }> }>(
          "/ho-khau",
          { params: { trang_thai: "HIEU_LUC", page_size: 100 } }
        )
      ).data.items,
  });

  const apartmentsQuery = useQuery({
    queryKey: ["can-ho-all"],
    enabled: meterModalOpen,
    queryFn: async () =>
      (await apiClient.get<Array<{ id: number; ma_can_ho: string }>>("/can-ho")).data,
  });

  const createVehMut = useMutation({
    mutationFn: (vals: {
      ho_khau_id: number;
      loai_xe: string;
      bien_so: string;
      ngay_bat_dau: dayjs.Dayjs;
    }) =>
      apiClient.post("/phuong-tien", {
        ...vals,
        ngay_bat_dau: vals.ngay_bat_dau.format("YYYY-MM-DD"),
      }),
    onSuccess: () => {
      message.success("Đã đăng ký phương tiện.");
      setVehModalOpen(false);
      vehForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["phuong-tien"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể đăng ký xe.")),
  });

  const cancelVehMut = useMutation({
    mutationFn: (id: number) => apiClient.patch(`/phuong-tien/${id}`),
    onSuccess: () => {
      message.success("Đã hủy đăng ký phương tiện.");
      void qc.invalidateQueries({ queryKey: ["phuong-tien"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể hủy xe.")),
  });

  const upsertMeterMut = useMutation({
    mutationFn: (vals: {
      can_ho_id: number;
      ky_thang: string;
      loai_dich_vu: string;
      chi_so_cu: number;
      chi_so_moi: number;
      ghi_chu_goi?: string;
    }) => apiClient.post("/chi-so", vals),
    onSuccess: () => {
      message.success("Đã cập nhật chỉ số dịch vụ.");
      setMeterModalOpen(false);
      meterForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["chi-so"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể lưu chỉ số.")),
  });

  const importMut = useMutation({
    mutationFn: async ({ file, dryRun }: { file: File; dryRun: boolean }) => {
      const fd = new FormData();
      fd.append("file", file);
      const endpoint = importKind === "vehicles" ? "/phuong-tien/import" : "/chi-so/import";
      const { data } = await apiClient.post<ImportReport>(endpoint, fd, {
        params: { dry_run: dryRun },
        headers: { "Content-Type": "multipart/form-data" },
      });
      return data;
    },
    onSuccess: (r) => {
      setImportReport(r);
      if (r.committed) {
        message.success(`Đã import thành công ${r.imported_count} dòng.`);
        void qc.invalidateQueries({ queryKey: ["phuong-tien"] });
        void qc.invalidateQueries({ queryKey: ["chi-so"] });
      }
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể import tệp Excel.")),
  });

  return (
    <div>
      {/* Section 1: Phương tiện (UC11) */}
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 12 }}>
        <Typography.Title level={2} style={{ margin: 0, fontSize: 17 }}>
          Quản lý Phương tiện gửi xe
        </Typography.Title>
        <Space>
          <Button
            icon={<UploadOutlined />}
            onClick={() => {
              setImportKind("vehicles");
              setImportFile(null);
              setImportReport(null);
            }}
          >
            Nhập từ Excel
          </Button>
          <Button type="primary" icon={<CarOutlined />} onClick={() => setVehModalOpen(true)}>
            Đăng ký xe mới
          </Button>
        </Space>
      </Space>

      <Input.Search
        placeholder="Tìm biển số xe hoặc căn hộ..."
        allowClear
        onSearch={setVehQ}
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

      {/* Section 2: Chỉ số Điện / Nước / Internet (UC12) */}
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
          <Button
            icon={<UploadOutlined />}
            onClick={() => {
              setImportKind("meters");
              setImportFile(null);
              setImportReport(null);
            }}
          >
            Nhập từ Excel
          </Button>
          <Button
            type="primary"
            icon={<ThunderboltOutlined />}
            onClick={() => setMeterModalOpen(true)}
          >
            Nhập chỉ số lẻ
          </Button>
        </Space>
      </Space>

      <Input.Search
        placeholder={`Lọc kỳ tháng (VD: ${sysCfg.sample_period_hint})...`}
        allowClear
        onSearch={setMeterKy}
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

      {/* Modal Đăng ký xe */}
      <Modal
        title="Đăng ký phương tiện mới"
        open={vehModalOpen}
        onCancel={() => setVehModalOpen(false)}
        onOk={() => vehForm.submit()}
        confirmLoading={createVehMut.isPending}
      >
        <Form
          form={vehForm}
          layout="vertical"
          initialValues={{ loai_xe: "XE_MAY", ngay_bat_dau: dayjs() }}
          onFinish={(v) => createVehMut.mutate(v)}
        >
          <Form.Item label="Hộ khẩu" name="ho_khau_id" rules={[{ required: true }]}>
            <Select
              showSearch
              optionFilterProp="label"
              options={(householdsQuery.data ?? []).map((h) => ({
                value: h.id,
                label: `${h.ma_can_ho} – ${h.ma_ho_khau}`,
              }))}
            />
          </Form.Item>
          <Form.Item label="Loại xe" name="loai_xe" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "XE_MAY", label: "Xe máy" },
                { value: "O_TO", label: "Ô tô" },
                { value: "XE_DIEN", label: "Xe điện" },
              ]}
            />
          </Form.Item>
          <Form.Item label="Biển số" name="bien_so" rules={[{ required: true, min: 4 }]}>
            <Input placeholder={sysCfg.sample_vehicle_hint} />
          </Form.Item>
          <Form.Item label="Ngày bắt đầu gửi" name="ngay_bat_dau" rules={[{ required: true }]}>
            <DatePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal Nhập chỉ số lẻ */}
      <Modal
        title="Nhập / Cập nhật chỉ số dịch vụ"
        open={meterModalOpen}
        onCancel={() => setMeterModalOpen(false)}
        onOk={() => meterForm.submit()}
        confirmLoading={upsertMeterMut.isPending}
      >
        <Form
          form={meterForm}
          layout="vertical"
          initialValues={{
            ky_thang: dayjs().format("YYYY-MM"),
            loai_dich_vu: "DIEN",
            chi_so_cu: 0,
            chi_so_moi: 0,
          }}
          onFinish={(v) => upsertMeterMut.mutate(v)}
        >
          <Form.Item label="Căn hộ" name="can_ho_id" rules={[{ required: true }]}>
            <Select
              showSearch
              optionFilterProp="label"
              options={(apartmentsQuery.data ?? []).map((a) => ({
                value: a.id,
                label: a.ma_can_ho,
              }))}
            />
          </Form.Item>
          <Space style={{ width: "100%" }} size={12}>
            <Form.Item label="Kỳ tháng" name="ky_thang" rules={[{ required: true }]}>
              <Input placeholder={`VD: ${sysCfg.sample_period_hint}`} />
            </Form.Item>
            <Form.Item label="Dịch vụ" name="loai_dich_vu" rules={[{ required: true }]}>
              <Select
                style={{ width: 150 }}
                options={[
                  { value: "DIEN", label: "Điện" },
                  { value: "NUOC", label: "Nước" },
                  { value: "INTERNET", label: "Internet" },
                ]}
              />
            </Form.Item>
          </Space>
          {watchMeterService === "INTERNET" ? (
            <Form.Item label="Tên gói Internet" name="ghi_chu_goi">
              <Input placeholder="VD: Gói tốc độ cao 100Mbps" />
            </Form.Item>
          ) : (
            <Space style={{ width: "100%" }} size={12}>
              <Form.Item label="Chỉ số cũ" name="chi_so_cu" rules={[{ required: true }]}>
                <InputNumber min={0} />
              </Form.Item>
              <Form.Item label="Chỉ số mới" name="chi_so_moi" rules={[{ required: true }]}>
                <InputNumber min={0} />
              </Form.Item>
            </Space>
          )}
        </Form>
      </Modal>

      {/* Modal Nhập Excel Xe / Chỉ số */}
      <Modal
        title={importKind === "vehicles" ? "Nhập phương tiện từ Excel" : "Nhập chỉ số từ Excel"}
        open={importKind !== null}
        onCancel={() => setImportKind(null)}
        footer={null}
      >
        <Upload
          accept=".xlsx"
          maxCount={1}
          beforeUpload={(f) => {
            setImportFile(f);
            setImportReport(null);
            return false;
          }}
          onRemove={() => {
            setImportFile(null);
            setImportReport(null);
          }}
        >
          <Button icon={<PlusOutlined />}>Chọn tệp .xlsx</Button>
        </Upload>

        <Space style={{ marginTop: 16, marginBottom: 16 }}>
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
                  ? `Đã nhập thành công ${importReport.imported_count} dòng.`
                  : importReport.errors.length === 0
                    ? `Hợp lệ ${importReport.imported_count}/${importReport.total_rows} dòng (chưa lưu vào hệ thống).`
                    : `Phát hiện ${importReport.errors.length} lỗi.`
              }
            />
            {importReport.errors.length > 0 && (
              <Table
                size="small"
                rowKey={(r) => `${r.row_number}-${r.field}`}
                pagination={{ pageSize: 5 }}
                dataSource={importReport.errors}
                columns={[
                  { title: "Dòng", dataIndex: "row_number", width: 70 },
                  { title: "Cột", dataIndex: "field", width: 120 },
                  { title: "Lỗi", dataIndex: "message" },
                ]}
              />
            )}
          </>
        )}
      </Modal>
    </div>
  );
}
