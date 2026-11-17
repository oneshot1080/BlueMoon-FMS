import { EyeOutlined, HomeOutlined, PlusOutlined, SplitCellsOutlined, SwapOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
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
  message,
} from "antd";
import axios from "axios";
import dayjs from "dayjs";
import { useState } from "react";

import { apiClient } from "../../app/apiClient";
import { useAuth } from "../../app/authContext";
import { formatDateVN } from "../../shared/utils/format";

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

function getErrMsg(err: unknown, fallback: string): string {
  return axios.isAxiosError(err) && err.response?.data?.detail
    ? String(err.response.data.detail)
    : fallback;
}

export function HouseholdsPage() {
  const { user } = useAuth();
  const isToTruong = user?.vai_tro === "TO_TRUONG";
  const qc = useQueryClient();

  const [searchText, setSearchText] = useState("");
  const [page, setPage] = useState(1);
  const [aptModalOpen, setAptModalOpen] = useState(false);
  const [hkModalOpen, setHkModalOpen] = useState(false);
  const [selectedHkId, setSelectedHkId] = useState<number | null>(null);
  const [changeHeadOpen, setChangeHeadOpen] = useState(false);
  const [splitOpen, setSplitOpen] = useState(false);

  const [aptForm] = Form.useForm();
  const [hkForm] = Form.useForm();
  const [headForm] = Form.useForm();
  const [splitForm] = Form.useForm();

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
    onError: (e) => message.error(getErrMsg(e, "Không thể thêm căn hộ.")),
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
    onError: (e) => message.error(getErrMsg(e, "Không thể lập hộ khẩu.")),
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
    onError: (e) => message.error(getErrMsg(e, "Không thể đổi chủ hộ.")),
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
    onError: (e) => message.error(getErrMsg(e, "Không thể tách hộ khẩu.")),
  });

  return (
    <div>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }}>
        <Typography.Title level={1} className="bm-page-title" style={{ margin: 0 }}>
          Danh sách Hộ khẩu &amp; Căn hộ (SC03 – SC04)
        </Typography.Title>
        {isToTruong && (
          <Space>
            <Button icon={<HomeOutlined />} onClick={() => setAptModalOpen(true)}>
              Thêm căn hộ
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setHkModalOpen(true)}>
              Lập hộ khẩu mới
            </Button>
          </Space>
        )}
      </Space>

      <Input.Search
        placeholder="Tìm theo số căn hộ (A-1205), mã hộ (HK-A-1205) hoặc tên chủ hộ..."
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
              <Button size="small" icon={<EyeOutlined />} onClick={() => setSelectedHkId(row.id)}>
                Chi tiết
              </Button>
            ),
          },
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
                        { title: "Trạng thái", dataIndex: "trang_thai" },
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
            <Input placeholder="A-1205" />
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
        title="Lập hộ khẩu mới kèm Chủ hộ (UC04)"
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
    </div>
  );
}
