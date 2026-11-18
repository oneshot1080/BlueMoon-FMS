import { Tabs, Typography } from "antd";
import { useState } from "react";

import { BillingCyclesTab } from "./BillingCyclesTab";
import { FeesCatalogTab } from "./FeesCatalogTab";
import { type PhieuThuDetail, PrintableReceiptModal } from "./PrintableReceiptModal";
import { ReceiptsPaymentTab } from "./ReceiptsPaymentTab";
import { VehiclesAndMetersTab } from "./VehiclesAndMetersTab";
import { useBillingCatalogData } from "./useBillingData";

export function BillingPage() {
  const [activeTab, setActiveTab] = useState("fees");
  const [payDotId, setPayDotId] = useState<number | undefined>(undefined);
  const [payHkId, setPayHkId] = useState<number | undefined>(undefined);
  const [printReceipt, setPrintReceipt] = useState<PhieuThuDetail | null>(null);

  const {
    feesQuery,
    periodsQuery,
    householdsQuery,
    saveFeeMut,
    toggleFeeMut,
    createPeriodMut,
    lockPeriodMut,
  } = useBillingCatalogData();

  return (
    <div>
      <Typography.Title level={1} className="bm-page-title">
        Quản lý Thu phí, Công nợ &amp; Phiếu thu
      </Typography.Title>

      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        items={[
          {
            key: "fees",
            label: "Khoản thu & Bảng giá",
            children: (
              <FeesCatalogTab
                feesQuery={feesQuery}
                saveFeeMut={saveFeeMut}
                toggleFeeMut={toggleFeeMut}
              />
            ),
          },
          {
            key: "periods",
            label: "Đợt thu & Công nợ",
            children: (
              <BillingCyclesTab
                feesQuery={feesQuery}
                periodsQuery={periodsQuery}
                createPeriodMut={createPeriodMut}
                lockPeriodMut={lockPeriodMut}
                onNavigateToPay={(dotId, hkId) => {
                  setPayDotId(dotId);
                  setPayHkId(hkId);
                  setActiveTab("receipts");
                }}
              />
            ),
          },
          {
            key: "receipts",
            label: "Thu tiền & Phiếu thu",
            children: (
              <ReceiptsPaymentTab
                periodsQuery={periodsQuery}
                householdsQuery={householdsQuery}
                payDotId={payDotId}
                setPayDotId={setPayDotId}
                payHkId={payHkId}
                setPayHkId={setPayHkId}
                onOpenReceipt={setPrintReceipt}
              />
            ),
          },
          {
            key: "vehicles-meters",
            label: "Phương tiện & Chỉ số",
            children: <VehiclesAndMetersTab />,
          },
        ]}
      />

      <PrintableReceiptModal receipt={printReceipt} onClose={() => setPrintReceipt(null)} />
    </div>
  );
}
