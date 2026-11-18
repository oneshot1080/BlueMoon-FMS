import { EditOutlined, SplitCellsOutlined, SwapOutlined, UserAddOutlined } from "@ant-design/icons";
import { Button, Descriptions, Drawer, Space, Table, Tabs, Tag } from "antd";

import { RESIDENT_STATUS_LABELS, formatDateVN } from "../../shared/utils/format";
import type { HoKhauDetail, ResidentEditable } from "./residenceTypes";

interface Props {
  detail: HoKhauDetail | undefined;
  open: boolean;
  isToTruong: boolean;
  onClose: () => void;
  onOpenAddResident: () => void;
  onOpenChangeHead: () => void;
  onOpenSplit: () => void;
  onEditResident: (member: ResidentEditable) => void;
}

export function HouseholdDetailDrawer({
  detail,
  open,
  isToTruong,
  onClose,
  onOpenAddResident,
  onOpenChangeHead,
  onOpenSplit,
  onEditResident,
}: Props) {
  return (
    <Drawer
      title={`Chi tiết Hộ khẩu ${detail?.ma_ho_khau ?? ""}`}
      open={open}
      width={760}
      onClose={onClose}
      extra={
        isToTruong &&
        detail?.trang_thai === "HIEU_LUC" && (
          <Space>
            <Button type="primary" icon={<UserAddOutlined />} onClick={onOpenAddResident}>
              Thêm nhân khẩu
            </Button>
            <Button icon={<SwapOutlined />} onClick={onOpenChangeHead}>
              Đổi chủ hộ
            </Button>
            <Button icon={<SplitCellsOutlined />} onClick={onOpenSplit}>
              Tách hộ
            </Button>
          </Space>
        )
      }
    >
      {detail && (
        <>
          <Descriptions bordered size="small" column={2} style={{ marginBottom: 16 }}>
            <Descriptions.Item label="Mã hộ">{detail.ma_ho_khau}</Descriptions.Item>
            <Descriptions.Item label="Căn hộ">
              {detail.can_ho.ma_can_ho} (Tầng {detail.can_ho.tang} – {detail.can_ho.dien_tich_m2} m²)
            </Descriptions.Item>
            <Descriptions.Item label="Ngày lập">{formatDateVN(detail.ngay_lap)}</Descriptions.Item>
            <Descriptions.Item label="Ghi chú">{detail.ghi_chu ?? "—"}</Descriptions.Item>
          </Descriptions>

          <Tabs
            items={[
              {
                key: "members",
                label: `Nhân khẩu (${detail.nhan_khau.length})`,
                children: (
                  <Table
                    size="small"
                    rowKey="id"
                    pagination={false}
                    dataSource={detail.nhan_khau}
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
                              render: (_: unknown, m: ResidentEditable) => (
                                <Button
                                  size="small"
                                  icon={<EditOutlined />}
                                  onClick={() => onEditResident(m)}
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
                label: `Lịch sử biến động (${detail.lich_su.length})`,
                children: (
                  <Table
                    size="small"
                    rowKey="id"
                    pagination={false}
                    dataSource={detail.lich_su}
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
  );
}
