import { CalendarOutlined, PlusOutlined, StopOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  Checkbox,
  DatePicker,
  Form,
  Input,
  Modal,
  Popconfirm,
  Radio,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import dayjs from "dayjs";
import { useState } from "react";

import { apiClient } from "../../app/apiClient";
import { formatDateVN, getApiErrorMessage } from "../../shared/utils/format";

interface TamTruItem {
  id: number;
  nhan_khau_id: number | null;
  can_ho_id: number;
  ma_can_ho: string;
  ho_ten_khach: string;
  so_cccd_khach: string | null;
  loai: "TAM_TRU" | "TAM_VANG";
  tu_ngay: string;
  den_ngay: string;
  ly_do: string | null;
  trang_thai: "HIEU_LUC" | "HET_HAN" | "DA_HUY";
}

interface CanHoOption {
  id: number;
  ma_can_ho: string;
}

interface ResidentOption {
  id: number;
  ho_ten: string;
  ma_can_ho: string;
  trang_thai: string;
}

const TEMP_STATUS_MAP: Record<string, { label: string; color: string }> = {
  HIEU_LUC: { label: "Hiệu lực", color: "green" },
  HET_HAN: { label: "Hết hạn", color: "orange" },
  DA_HUY: { label: "Đã hủy", color: "red" },
};

export function TempResidencePage() {
  const qc = useQueryClient();
  const [searchText, setSearchText] = useState("");
  const [filterLoai, setFilterLoai] = useState<string | undefined>(undefined);
  const [filterStatus, setFilterStatus] = useState<string | undefined>(undefined);
  const [expiringOnly, setExpiringOnly] = useState(false);
  const [page, setPage] = useState(1);

  const [createOpen, setCreateOpen] = useState(false);
  const [extendTarget, setExtendTarget] = useState<TamTruItem | null>(null);
  const [form] = Form.useForm();
  const [extendForm] = Form.useForm();
  const watchLoai = Form.useWatch("loai", form) ?? "TAM_TRU";
  const watchCreateNk = Form.useWatch("create_nhan_khau", form) ?? false;

  const listQuery = useQuery({
    queryKey: ["tam-tru-vang", searchText, filterLoai, filterStatus, expiringOnly, page],
    queryFn: async () => {
      const { data } = await apiClient.get<{ items: TamTruItem[]; total: number }>(
        "/tam-tru-vang",
        {
          params: {
            q: searchText || undefined,
            loai: filterLoai || undefined,
            trang_thai: filterStatus || undefined,
            expiring_days: expiringOnly ? 7 : undefined,
            page,
            page_size: 10,
          },
        }
      );
      return data;
    },
  });

  const apartmentsQuery = useQuery({
    queryKey: ["can-ho-all"],
    enabled: createOpen,
    queryFn: async () => (await apiClient.get<CanHoOption[]>("/can-ho")).data,
  });

  const activeResidentsQuery = useQuery({
    queryKey: ["nhan-khau-active-options"],
    enabled: createOpen && watchLoai === "TAM_VANG",
    queryFn: async () =>
      (
        await apiClient.get<{ items: ResidentOption[] }>("/nhan-khau", {
          params: { trang_thai: "THUONG_TRU", page_size: 100 },
        })
      ).data.items,
  });

  const createMut = useMutation({
    mutationFn: (vals: {
      loai: "TAM_TRU" | "TAM_VANG";
      can_ho_id?: number;
      nhan_khau_id?: number;
      ho_ten_khach?: string;
      so_cccd_khach?: string;
      range: [dayjs.Dayjs, dayjs.Dayjs];
      ly_do?: string;
      create_nhan_khau?: boolean;
      ngay_sinh_khach?: dayjs.Dayjs;
      gioi_tinh_khach?: string;
    }) =>
      apiClient.post("/tam-tru-vang", {
        loai: vals.loai,
        can_ho_id: vals.loai === "TAM_TRU" ? vals.can_ho_id : undefined,
        nhan_khau_id: vals.loai === "TAM_VANG" ? vals.nhan_khau_id : undefined,
        ho_ten_khach: vals.ho_ten_khach,
        so_cccd_khach: vals.so_cccd_khach || null,
        tu_ngay: vals.range[0].format("YYYY-MM-DD"),
        den_ngay: vals.range[1].format("YYYY-MM-DD"),
        ly_do: vals.ly_do || null,
        create_nhan_khau: Boolean(vals.create_nhan_khau),
        ngay_sinh_khach: vals.ngay_sinh_khach
          ? vals.ngay_sinh_khach.format("YYYY-MM-DD")
          : null,
        gioi_tinh_khach: vals.gioi_tinh_khach || null,
      }),
    onSuccess: () => {
      message.success("Đã đăng ký hồ sơ tạm trú / tạm vắng.");
      setCreateOpen(false);
      form.resetFields();
      void qc.invalidateQueries({ queryKey: ["tam-tru-vang"] });
      void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
      void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể tạo hồ sơ.")),
  });

  const updateMut = useMutation({
    mutationFn: ({
      id,
      ...body
    }: {
      id: number;
      den_ngay?: string;
      ly_do?: string;
      trang_thai?: string;
    }) => apiClient.patch(`/tam-tru-vang/${id}`, body),
    onSuccess: () => {
      message.success("Đã cập nhật hồ sơ.");
      setExtendTarget(null);
      extendForm.resetFields();
      void qc.invalidateQueries({ queryKey: ["tam-tru-vang"] });
      void qc.invalidateQueries({ queryKey: ["nhan-khau"] });
      void qc.invalidateQueries({ queryKey: ["resident-demographics"] });
    },
    onError: (e) => message.error(getApiErrorMessage(e, "Không thể cập nhật hồ sơ.")),
  });

  return (
    <div>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }}>
        <Typography.Title level={1} className="bm-page-title" style={{ margin: 0 }}>
          Quản lý Tạm trú &amp; Tạm vắng (SC05)
        </Typography.Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
          Đăng ký mới (UC06)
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
                    onClick={() => {
                      setExtendTarget(row);
                      extendForm.setFieldsValue({
                        den_ngay: dayjs(row.den_ngay),
                        ly_do: row.ly_do ?? "",
                      });
                    }}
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

      {/* Modal Đăng ký Tạm trú / Tạm vắng */}
      <Modal
        title="Đăng ký Tạm trú / Tạm vắng (UC06)"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => form.submit()}
        confirmLoading={createMut.isPending}
      >
        <Form
          form={form}
          layout="vertical"
          initialValues={{ loai: "TAM_TRU", create_nhan_khau: false, gioi_tinh_khach: "NAM" }}
          onFinish={(v) => createMut.mutate(v)}
        >
          <Form.Item label="Loại hồ sơ" name="loai" rules={[{ required: true }]}>
            <Radio.Group
              options={[
                { value: "TAM_TRU", label: "Tạm trú (khách / người thuê)" },
                { value: "TAM_VANG", label: "Tạm vắng (cư dân)" },
              ]}
            />
          </Form.Item>

          {watchLoai === "TAM_VANG" ? (
            <Form.Item
              label="Chọn nhân khẩu tạm vắng"
              name="nhan_khau_id"
              rules={[{ required: true, message: "Vui lòng chọn nhân khẩu." }]}
            >
              <Select
                showSearch
                optionFilterProp="label"
                placeholder="Chọn cư dân thường trú"
                options={(activeResidentsQuery.data ?? []).map((r) => ({
                  value: r.id,
                  label: `${r.ho_ten} (${r.ma_can_ho})`,
                }))}
              />
            </Form.Item>
          ) : (
            <>
              <Form.Item
                label="Căn hộ liên quan"
                name="can_ho_id"
                rules={[{ required: true, message: "Chọn căn hộ." }]}
              >
                <Select
                  showSearch
                  optionFilterProp="label"
                  options={(apartmentsQuery.data ?? []).map((a) => ({
                    value: a.id,
                    label: a.ma_can_ho,
                  }))}
                />
              </Form.Item>
              <Form.Item
                label="Họ tên người tạm trú"
                name="ho_ten_khach"
                rules={[{ required: true, min: 2, message: "Nhập họ tên." }]}
              >
                <Input placeholder="Nguyễn Văn Khách" />
              </Form.Item>
              <Form.Item label="Số CCCD (12 chữ số)" name="so_cccd_khach">
                <Input maxLength={12} placeholder="001095007788" />
              </Form.Item>
              <Form.Item name="create_nhan_khau" valuePropName="checked">
                <Checkbox>
                  Người thuê dài hạn (tạo thêm bản ghi NHAN_KHAU TAM_TRU để thống kê UC15)
                </Checkbox>
              </Form.Item>
              {watchCreateNk && (
                <Space style={{ width: "100%" }} size={12}>
                  <Form.Item
                    label="Ngày sinh"
                    name="ngay_sinh_khach"
                    rules={[{ required: true, message: "Chọn ngày sinh." }]}
                  >
                    <DatePicker format="DD/MM/YYYY" />
                  </Form.Item>
                  <Form.Item
                    label="Giới tính"
                    name="gioi_tinh_khach"
                    rules={[{ required: true }]}
                  >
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
              )}
            </>
          )}

          <Form.Item
            label="Từ ngày – Đến ngày"
            name="range"
            rules={[{ required: true, message: "Chọn khoảng thời gian." }]}
          >
            <DatePicker.RangePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Lý do" name="ly_do">
            <Input placeholder="Thuê căn hộ / Công tác..." />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal Gia hạn */}
      <Modal
        title={`Gia hạn hồ sơ (${extendTarget?.ho_ten_khach ?? ""})`}
        open={extendTarget !== null}
        onCancel={() => setExtendTarget(null)}
        onOk={() => extendForm.submit()}
        confirmLoading={updateMut.isPending}
      >
        <Form
          form={extendForm}
          layout="vertical"
          onFinish={(v) =>
            extendTarget &&
            updateMut.mutate({
              id: extendTarget.id,
              den_ngay: v.den_ngay.format("YYYY-MM-DD"),
              ly_do: v.ly_do || undefined,
            })
          }
        >
          <Form.Item label="Đến ngày mới" name="den_ngay" rules={[{ required: true }]}>
            <DatePicker format="DD/MM/YYYY" style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="Lý do cập nhật" name="ly_do">
            <Input />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
