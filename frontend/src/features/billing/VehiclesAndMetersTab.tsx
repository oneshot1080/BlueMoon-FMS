import { useState } from "react";

import { MetersSection } from "./MetersSection";
import { VehiclesMetersModals } from "./VehiclesMetersModals";
import { VehiclesSection } from "./VehiclesSection";
import { useVehiclesMetersData } from "./useVehiclesMetersData";

export function VehiclesAndMetersTab() {
  const [vehQ, setVehQ] = useState("");
  const [vehModalOpen, setVehModalOpen] = useState(false);
  const [meterKy, setMeterKy] = useState("");
  const [meterModalOpen, setMeterModalOpen] = useState(false);
  const [importKind, setImportKind] = useState<"vehicles" | "meters" | null>(null);

  const {
    vehiclesQuery,
    metersQuery,
    householdsQuery,
    apartmentsQuery,
    createVehMut,
    cancelVehMut,
    upsertMeterMut,
    importMut,
  } = useVehiclesMetersData({ vehQ, meterKy, vehModalOpen, meterModalOpen, importKind });

  return (
    <div>
      <VehiclesSection
        vehiclesQuery={vehiclesQuery}
        cancelVehMut={cancelVehMut}
        onSearch={setVehQ}
        onOpenImport={() => setImportKind("vehicles")}
        onOpenCreate={() => setVehModalOpen(true)}
      />

      <MetersSection
        metersQuery={metersQuery}
        onSearchPeriod={setMeterKy}
        onOpenImport={() => setImportKind("meters")}
        onOpenCreate={() => setMeterModalOpen(true)}
      />

      <VehiclesMetersModals
        vehModalOpen={vehModalOpen}
        onCloseVehModal={() => setVehModalOpen(false)}
        households={householdsQuery.data ?? []}
        createVehMut={createVehMut}
        meterModalOpen={meterModalOpen}
        onCloseMeterModal={() => setMeterModalOpen(false)}
        apartments={apartmentsQuery.data ?? []}
        upsertMeterMut={upsertMeterMut}
        importKind={importKind}
        onCloseImport={() => setImportKind(null)}
        importMut={importMut}
      />
    </div>
  );
}
