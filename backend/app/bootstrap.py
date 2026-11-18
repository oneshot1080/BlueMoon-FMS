from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import Settings
from app.modules.audit.adapters.outbound.pg_audit import PostgresAuditAdapter, query_audit_logs
from app.modules.billing.adapters.outbound.excel_adapter import OpenpyxlBillingParser
from app.modules.billing.adapters.outbound.pg_repos import (
    PostgresCongNoRepository,
    PostgresDotThuRepository,
    PostgresHouseholdContextQuery,
    PostgresKhoanThuRepository,
    PostgresMeterReadingRepository,
    PostgresPhieuThuRepository,
    PostgresVehicleRepository,
)
from app.modules.billing.application.billing_cycles import BillingCycleService
from app.modules.billing.application.fee_catalog import FeeCatalogService
from app.modules.billing.application.opening_debt_import import OpeningDebtImportService
from app.modules.billing.application.payment_receipts import PaymentReceiptService
from app.modules.billing.application.use_cases import BillingUseCases
from app.modules.billing.application.vehicles_meters import VehicleMeterService
from app.modules.identity.adapters.outbound.casbin_service import CasbinPolicyEngine
from app.modules.identity.adapters.outbound.pg_repos import (
    PostgresSessionRepository,
    PostgresUserRepository,
)
from app.modules.identity.adapters.outbound.security_adapters import (
    Argon2PasswordHasher,
    PyJwtTokenService,
)
from app.modules.identity.application.use_cases import IdentityPolicyConfig, IdentityUseCases
from app.modules.reporting.adapters.outbound.document_exporters import OpenpyxlReportLabExporter
from app.modules.reporting.adapters.outbound.pg_repos import (
    PostgresReminderOutboxRepository,
    PostgresReportingQuery,
)
from app.modules.reporting.adapters.outbound.smtp_adapter import SmtpMailAdapter
from app.modules.reporting.application.ports import EmailSenderPort
from app.modules.reporting.application.use_cases import (
    ReportingConfig,
    ReportingUseCases,
    process_outbox_jobs,
)
from app.modules.residence.adapters.outbound.excel_adapter import OpenpyxlResidenceParser
from app.modules.residence.adapters.outbound.pg_repos import (
    PostgresCanHoRepository,
    PostgresHoKhauRepository,
    PostgresNhanKhauRepository,
    PostgresTamTruTamVangRepository,
)
from app.modules.residence.application.use_cases import ResidenceUseCases
from app.shared.adapters.crypto.aes_hmac import AesHmacCccdCrypto
from app.shared.adapters.persistence.database import create_db_engine, create_db_session_factory
from app.shared.adapters.persistence.system_settings import update_system_settings
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork
from app.shared.adapters.secrets.docker_secret import DockerSecretProvider


@dataclass
class AppContainer:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    secrets: DockerSecretProvider
    cccd_crypto: AesHmacCccdCrypto
    password_hasher: Argon2PasswordHasher
    token_service: PyJwtTokenService
    policy_engine: CasbinPolicyEngine

    def create_uow(self) -> SQLAlchemyUnitOfWork:
        return SQLAlchemyUnitOfWork(self.session_factory)

    def build_identity_use_cases(self) -> IdentityUseCases:
        uow = self.create_uow()
        return IdentityUseCases(
            uow=uow,
            users=PostgresUserRepository(uow),
            sessions=PostgresSessionRepository(uow),
            audit=PostgresAuditAdapter(uow),
            hasher=self.password_hasher,
            tokens=self.token_service,
            policy=self.policy_engine,
            security_config=IdentityPolicyConfig(
                max_failed_attempts=self.settings.login_max_failed_attempts,
                lockout_minutes=self.settings.login_lockout_minutes,
                session_hours=self.settings.session_absolute_hours,
                idle_timeout_minutes=self.settings.session_idle_timeout_minutes,
            ),
        )

    def build_residence_use_cases(self) -> ResidenceUseCases:
        uow = self.create_uow()
        return ResidenceUseCases(
            uow=uow,
            can_ho_repo=PostgresCanHoRepository(uow),
            ho_khau_repo=PostgresHoKhauRepository(uow),
            nhan_khau_repo=PostgresNhanKhauRepository(uow),
            tam_tru_repo=PostgresTamTruTamVangRepository(uow),
            crypto=self.cccd_crypto,
            audit=PostgresAuditAdapter(uow),
            excel_parser=OpenpyxlResidenceParser(),
        )

    def build_billing_use_cases(self) -> BillingUseCases:
        uow = self.create_uow()
        khoan_thu_repo = PostgresKhoanThuRepository(uow)
        dot_thu_repo = PostgresDotThuRepository(uow)
        cong_no_repo = PostgresCongNoRepository(uow)
        phieu_thu_repo = PostgresPhieuThuRepository(uow)
        household_ctx = PostgresHouseholdContextQuery(uow)
        vehicle_repo = PostgresVehicleRepository(uow)
        meter_repo = PostgresMeterReadingRepository(uow)
        audit = PostgresAuditAdapter(uow)
        excel_parser = OpenpyxlBillingParser()
        return BillingUseCases(
            fees=FeeCatalogService(uow=uow, khoan_thu_repo=khoan_thu_repo, audit=audit),
            cycles=BillingCycleService(
                uow=uow,
                khoan_thu_repo=khoan_thu_repo,
                dot_thu_repo=dot_thu_repo,
                cong_no_repo=cong_no_repo,
                household_ctx=household_ctx,
                vehicle_repo=vehicle_repo,
                meter_repo=meter_repo,
                audit=audit,
            ),
            payments=PaymentReceiptService(
                uow=uow,
                khoan_thu_repo=khoan_thu_repo,
                dot_thu_repo=dot_thu_repo,
                cong_no_repo=cong_no_repo,
                phieu_thu_repo=phieu_thu_repo,
                household_ctx=household_ctx,
                audit=audit,
            ),
            vehicles_meters=VehicleMeterService(
                uow=uow,
                household_ctx=household_ctx,
                vehicle_repo=vehicle_repo,
                meter_repo=meter_repo,
                audit=audit,
                excel_parser=excel_parser,
            ),
            opening_debts=OpeningDebtImportService(
                uow=uow,
                khoan_thu_repo=khoan_thu_repo,
                dot_thu_repo=dot_thu_repo,
                cong_no_repo=cong_no_repo,
                household_ctx=household_ctx,
                audit=audit,
                excel_parser=excel_parser,
            ),
        )

    def build_reporting_use_cases(self, runtime_cfg: dict[str, str]) -> ReportingUseCases:
        uow = self.create_uow()
        query = PostgresReportingQuery(uow)
        return ReportingUseCases(
            uow=uow,
            stats_query=query,
            reminder_query=query,
            outbox=PostgresReminderOutboxRepository(uow),
            audit=PostgresAuditAdapter(uow),
            exporter=OpenpyxlReportLabExporter(),
            config=ReportingConfig(
                daily_quota=int(
                    runtime_cfg.get("smtp_daily_quota", self.settings.smtp_daily_quota)
                ),
                rate_limit_per_sec=self.settings.smtp_rate_limit_per_sec,
                building_name=runtime_cfg.get("building_name", self.settings.building_name),
                management_board_name=runtime_cfg.get(
                    "management_board_name", self.settings.management_board_name
                ),
                reminder_subject_prefix=runtime_cfg.get(
                    "reminder_subject_prefix", self.settings.reminder_subject_prefix
                ),
            ),
        )

    def list_audit_logs(
        self,
        *,
        hanh_dong: str | None = None,
        doi_tuong: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list, int]:
        uow = self.create_uow()
        with uow:
            assert uow.session is not None
            return query_audit_logs(
                uow.session,
                hanh_dong=hanh_dong,
                doi_tuong=doi_tuong,
                page=page,
                page_size=page_size,
            )

    def build_email_sender(self, runtime_cfg: dict[str, str]) -> EmailSenderPort:
        try:
            smtp_pw = self.secrets.get_secret("smtp_password")
        except Exception:
            smtp_pw = None
        return SmtpMailAdapter(
            host=runtime_cfg.get("smtp_host", self.settings.smtp_host),
            port=int(runtime_cfg.get("smtp_port", self.settings.smtp_port)),
            from_email=runtime_cfg.get("smtp_from_email", self.settings.smtp_from_email),
            password=smtp_pw,
        )

    def update_system_settings_with_audit(
        self, *, actor_id: object, updates: dict[str, str], client_ip: str | None
    ) -> dict[str, str]:
        uow = self.create_uow()
        with uow:
            assert uow.session is not None
            updated = update_system_settings(uow.session, cfg=self.settings, updates=updates)
            PostgresAuditAdapter(uow).record(
                tai_khoan_id=actor_id,  # type: ignore[arg-type]
                hanh_dong="UPDATE",
                doi_tuong="CAU_HINH_HE_THONG",
                du_lieu_thay_doi={"keys": sorted(updates.keys())},
                dia_chi_ip=client_ip,
            )
            uow.commit()
            return updated

    async def run_outbox_jobs(
        self, *, sender: EmailSenderPort, jobs: list[tuple[int, str, str, str]]
    ) -> None:
        await process_outbox_jobs(
            uow_factory=self.create_uow,
            outbox_repo_factory=PostgresReminderOutboxRepository,
            sender=sender,
            jobs=jobs,
            rate_limit_per_sec=self.settings.smtp_rate_limit_per_sec,
        )


def build_container(
    *,
    settings: Settings | None = None,
    database_url: str | None = None,
) -> AppContainer:
    cfg = settings or Settings()
    secrets = DockerSecretProvider(cfg.secrets_dir)
    resolved_db_url = database_url or cfg.build_database_url(secrets.get_secret("db_password"))
    engine = create_db_engine(resolved_db_url)
    session_factory = create_db_session_factory(engine=engine)
    cccd_crypto = AesHmacCccdCrypto(
        enc_key_b64=secrets.get_secret("cccd_enc_key"),
        hmac_key_b64=secrets.get_secret("cccd_hmac_key"),
    )
    token_service = PyJwtTokenService(secret=secrets.get_secret("jwt_secret"))
    policy_engine = CasbinPolicyEngine(engine=engine, model_path=cfg.casbin_model_path)
    return AppContainer(
        settings=cfg,
        engine=engine,
        session_factory=session_factory,
        secrets=secrets,
        cccd_crypto=cccd_crypto,
        password_hasher=Argon2PasswordHasher(),
        token_service=token_service,
        policy_engine=policy_engine,
    )
