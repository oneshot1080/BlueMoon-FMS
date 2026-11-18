"""Application service for vehicles and utility meter readings (UC11, UC12)."""

import uuid
from datetime import date

from app.modules.billing.application.fee_catalog import KY_THANG_RE, build_import_report
from app.modules.billing.application.ports import (
    BillingExcelParserPort,
    HouseholdContextQueryPort,
    MeterReadingRepositoryPort,
    VehicleRepositoryPort,
)
from app.modules.billing.domain.entities import ApartmentRef, HouseholdRef, MeterReading, Vehicle
from app.modules.billing.domain.excel_imports import (
    VALID_METER_SERVICES,
    VALID_VEHICLE_TYPES,
    BillingImportError,
)
from app.shared.application.ports import AuditPort, UnitOfWorkPort
from app.shared.domain.exceptions import ConflictError, NotFoundError, ValidationError


class VehicleMeterService:
    """Manage parking vehicle registrations and monthly electric/water/internet meters."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        household_ctx: HouseholdContextQueryPort,
        vehicle_repo: VehicleRepositoryPort,
        meter_repo: MeterReadingRepositoryPort,
        audit: AuditPort,
        excel_parser: BillingExcelParserPort,
    ) -> None:
        self._uow = uow
        self._households = household_ctx
        self._vehicles = vehicle_repo
        self._meters = meter_repo
        self._audit = audit
        self._excel = excel_parser

    def build_meter_template(
        self,
        *,
        include_samples: bool = True,
        sample_apartment_code: str = "A-1205",
        sample_period_hint: str = "2026-11",
    ) -> bytes:
        return self._excel.build_meter_template(
            include_samples=include_samples,
            sample_apartment_code=sample_apartment_code,
            sample_period_hint=sample_period_hint,
        )

    def list_vehicles(
        self,
        *,
        ho_khau_id: int | None = None,
        loai_xe: str | None = None,
        trang_thai: str | None = None,
        q: str | None = None,
    ) -> list[tuple[Vehicle, HouseholdRef, ApartmentRef]]:
        with self._uow:
            return self._vehicles.list_vehicles(
                ho_khau_id=ho_khau_id, loai_xe=loai_xe, trang_thai=trang_thai, q=q
            )

    def create_vehicle(
        self,
        *,
        actor_id: uuid.UUID,
        ho_khau_id: int,
        loai_xe: str,
        bien_so: str,
        ngay_bat_dau: date,
        client_ip: str | None,
    ) -> tuple[Vehicle, HouseholdRef, ApartmentRef]:
        if loai_xe not in VALID_VEHICLE_TYPES:
            raise ValidationError("Loại xe phải là XE_MAY, O_TO hoặc XE_DIEN.")
        clean_plate = bien_so.strip().upper()
        if len(clean_plate) < 4:
            raise ValidationError("Biển số xe không hợp lệ.")

        with self._uow:
            hk_info = self._households.get_household_detail(ho_khau_id)
            if hk_info is None or hk_info[0].trang_thai != "HIEU_LUC":
                raise NotFoundError("Hộ khẩu không tồn tại hoặc đã đóng.")
            hk, apt, _head = hk_info
            if self._vehicles.get_active_vehicle_by_plate(clean_plate) is not None:
                raise ConflictError(f"Biển số '{clean_plate}' đang được đăng ký gửi tại chung cư.")
            v = self._vehicles.create_vehicle(
                ho_khau_id=hk.id,
                loai_xe=loai_xe,
                bien_so=clean_plate,
                ngay_bat_dau=ngay_bat_dau,
                trang_thai="DANG_GUI",
            )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"PHUONG_TIEN:{v.id}",
                du_lieu_thay_doi={"ho_khau_id": hk.id, "loai_xe": loai_xe, "bien_so": clean_plate},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return v, hk, apt

    def cancel_vehicle(
        self, *, actor_id: uuid.UUID, vehicle_id: int, client_ip: str | None
    ) -> Vehicle:
        with self._uow:
            v = self._vehicles.get_vehicle_by_id(vehicle_id)
            if v is None:
                raise NotFoundError("Không tìm thấy phương tiện.")
            v.trang_thai = "DA_HUY"
            v = self._vehicles.save_vehicle(v)
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"PHUONG_TIEN:{v.id}",
                du_lieu_thay_doi={"trang_thai": "DA_HUY", "bien_so": v.bien_so},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return v

    def import_vehicles_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        parsed, row_errors = self._excel.parse_vehicles(file_bytes)
        errors: list[BillingImportError] = list(row_errors)
        resolved: list[tuple[int, str, str, date]] = []

        with self._uow:
            for row in parsed:
                apt = self._households.get_apartment_by_code(row.ma_can_ho)
                if apt is None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "ma_can_ho", f"Không thấy căn hộ {row.ma_can_ho}."
                        )
                    )
                    continue
                hk = self._households.get_active_household_by_apartment(apt.id)
                if hk is None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "ma_can_ho", f"Căn hộ {row.ma_can_ho} chưa có hộ khẩu."
                        )
                    )
                    continue
                if self._vehicles.get_active_vehicle_by_plate(row.bien_so) is not None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "bien_so", f"Biển số {row.bien_so} đã đang gửi."
                        )
                    )
                    continue
                resolved.append((hk.id, row.loai_xe, row.bien_so, row.ngay_bat_dau))

            if dry_run or errors:
                return build_import_report(
                    dry_run=dry_run,
                    committed=False,
                    total_rows=len(parsed) + len(row_errors),
                    imported_count=len(resolved) if not errors else 0,
                    errors=errors,
                )

            for hk_id, loai_xe, bien_so, start_d in resolved:
                self._vehicles.create_vehicle(
                    ho_khau_id=hk_id,
                    loai_xe=loai_xe,
                    bien_so=bien_so,
                    ngay_bat_dau=start_d,
                    trang_thai="DANG_GUI",
                )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="IMPORT",
                doi_tuong="PHUONG_TIEN:EXCEL",
                du_lieu_thay_doi={"imported_count": len(resolved)},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return build_import_report(
                dry_run=False,
                committed=True,
                total_rows=len(parsed),
                imported_count=len(resolved),
                errors=[],
            )

    def list_meter_readings(
        self, *, ky_thang: str | None = None, loai_dich_vu: str | None = None, q: str | None = None
    ) -> list[tuple[MeterReading, ApartmentRef]]:
        with self._uow:
            return self._meters.list_meter_readings(
                ky_thang=ky_thang, loai_dich_vu=loai_dich_vu, q=q
            )

    def upsert_meter_reading(
        self,
        *,
        actor_id: uuid.UUID,
        can_ho_id: int,
        ky_thang: str,
        loai_dich_vu: str,
        chi_so_cu: int,
        chi_so_moi: int,
        ghi_chu_goi: str | None,
        client_ip: str | None,
    ) -> MeterReading:
        if not KY_THANG_RE.match(ky_thang.strip()):
            raise ValidationError("Kỳ tháng phải có dạng YYYY-MM.")
        if loai_dich_vu not in VALID_METER_SERVICES:
            raise ValidationError("Loại dịch vụ phải là DIEN, NUOC hoặc INTERNET.")
        if chi_so_cu < 0 or chi_so_moi < chi_so_cu:
            raise ValidationError("Chỉ số cũ >= 0 và chỉ số mới >= chỉ số cũ.")

        with self._uow:
            row = self._meters.upsert_meter_reading(
                can_ho_id=can_ho_id,
                ky_thang=ky_thang.strip(),
                loai_dich_vu=loai_dich_vu,
                chi_so_cu=chi_so_cu,
                chi_so_moi=chi_so_moi,
                ghi_chu_goi=ghi_chu_goi.strip() if ghi_chu_goi else None,
            )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPSERT",
                doi_tuong=f"CHI_SO_DICH_VU:{row.id}",
                du_lieu_thay_doi={
                    "can_ho_id": can_ho_id,
                    "ky_thang": ky_thang,
                    "loai_dich_vu": loai_dich_vu,
                    "usage": chi_so_moi - chi_so_cu,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return row

    def import_meter_readings_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        parsed, row_errors = self._excel.parse_meter_readings(file_bytes)
        errors: list[BillingImportError] = list(row_errors)
        resolved: list[tuple[int, str, str, int, int, str | None]] = []

        with self._uow:
            for row in parsed:
                apt = self._households.get_apartment_by_code(row.ma_can_ho)
                if apt is None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "ma_can_ho", f"Không thấy căn hộ {row.ma_can_ho}."
                        )
                    )
                    continue
                resolved.append(
                    (
                        apt.id,
                        row.ky_thang,
                        row.loai_dich_vu,
                        row.chi_so_cu,
                        row.chi_so_moi,
                        row.ghi_chu_goi,
                    )
                )

            if dry_run or errors:
                return build_import_report(
                    dry_run=dry_run,
                    committed=False,
                    total_rows=len(parsed) + len(row_errors),
                    imported_count=len(resolved) if not errors else 0,
                    errors=errors,
                )

            for can_ho_id, ky, svc, cu, moi, note in resolved:
                self._meters.upsert_meter_reading(
                    can_ho_id=can_ho_id,
                    ky_thang=ky,
                    loai_dich_vu=svc,
                    chi_so_cu=cu,
                    chi_so_moi=moi,
                    ghi_chu_goi=note,
                )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="IMPORT",
                doi_tuong="CHI_SO_DICH_VU:EXCEL",
                du_lieu_thay_doi={"imported_count": len(resolved)},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return build_import_report(
                dry_run=False,
                committed=True,
                total_rows=len(parsed),
                imported_count=len(resolved),
                errors=[],
            )
