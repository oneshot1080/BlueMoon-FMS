import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.modules.identity.application.ports import (
    PasswordHasherPort,
    PolicyEnginePort,
    SessionRepositoryPort,
    TokenServicePort,
    UserRepositoryPort,
)
from app.modules.identity.domain.entities import AuthSession, UserAccount
from app.modules.identity.domain.session_policy import (
    VALID_ROLES,
    check_login_lockout,
    is_session_valid,
    should_touch_activity,
    validate_password_strength,
)
from app.shared.application.ports import AuditPort, UnitOfWorkPort
from app.shared.domain.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)


@dataclass(frozen=True)
class IdentityPolicyConfig:
    max_failed_attempts: int = 5
    lockout_minutes: int = 15
    session_hours: int = 12
    idle_timeout_minutes: int = 15


class IdentityUseCases:
    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        users: UserRepositoryPort,
        sessions: SessionRepositoryPort,
        audit: AuditPort,
        hasher: PasswordHasherPort,
        tokens: TokenServicePort,
        policy: PolicyEnginePort,
        security_config: IdentityPolicyConfig | None = None,
    ) -> None:
        cfg = security_config or IdentityPolicyConfig()
        self._uow = uow
        self._users = users
        self._sessions = sessions
        self._audit = audit
        self._hasher = hasher
        self._tokens = tokens
        self._policy = policy
        self._max_failed = cfg.max_failed_attempts
        self._lockout_minutes = cfg.lockout_minutes
        self._session_hours = cfg.session_hours
        self._idle_timeout_minutes = cfg.idle_timeout_minutes

    def authenticate_token(self, token: str) -> tuple[UserAccount, uuid.UUID]:
        user_id, jti = self._tokens.decode_access_token(token)
        now = datetime.now(UTC)
        with self._uow:
            session_row = self._sessions.get_by_jti(jti)
            if session_row is None or session_row.tai_khoan_id != user_id:
                raise UnauthorizedError("Phiên đăng nhập không tồn tại hoặc đã hết hạn.")

            last_act = (
                session_row.last_activity_at.replace(tzinfo=UTC)
                if session_row.last_activity_at.tzinfo is None
                else session_row.last_activity_at
            )
            exp_at = (
                session_row.expires_at.replace(tzinfo=UTC)
                if session_row.expires_at.tzinfo is None
                else session_row.expires_at
            )
            rev_at = (
                session_row.revoked_at.replace(tzinfo=UTC)
                if session_row.revoked_at is not None and session_row.revoked_at.tzinfo is None
                else session_row.revoked_at
            )
            if not is_session_valid(
                last_activity_at=last_act,
                expires_at=exp_at,
                revoked_at=rev_at,
                idle_timeout_minutes=self._idle_timeout_minutes,
                now=now,
            ):
                raise UnauthorizedError(
                    "Phiên làm việc đã hết hạn do không thao tác hoặc bị thu hồi."
                )

            user = self._users.get_by_id(user_id)
            if user is None or not user.is_active:
                raise ForbiddenError("Tài khoản đã bị khóa hoặc không tồn tại.")

            if should_touch_activity(last_activity_at=last_act, now=now):
                self._sessions.touch_activity(jti, now)
                self._uow.commit()
            return user, jti

    def login(self, *, email: str, password: str, client_ip: str | None) -> tuple[str, UserAccount]:
        now = datetime.now(UTC)
        with self._uow:
            user = self._users.get_by_email(email.strip().lower())
            if user is None:
                raise UnauthorizedError("Email hoặc mật khẩu không đúng.")

            if not user.is_active:
                raise ForbiddenError("Tài khoản đã bị khóa. Vui lòng liên hệ Quản trị viên.")

            check_login_lockout(locked_until=user.locked_until, now=now)

            if not self._hasher.verify(password, user.hashed_password):
                user.failed_attempts += 1
                if user.failed_attempts >= self._max_failed:
                    user.locked_until = now + timedelta(minutes=self._lockout_minutes)
                self._users.save(user)
                self._uow.commit()
                if user.locked_until and now < user.locked_until:
                    raise ForbiddenError("Tài khoản tạm khóa 15 phút do đăng nhập sai quá 5 lần.")
                raise UnauthorizedError("Email hoặc mật khẩu không đúng.")

            user.failed_attempts = 0
            user.locked_until = None
            self._users.save(user)
            jti = uuid.uuid4()
            expires_at = now + timedelta(hours=self._session_hours)
            session_row = AuthSession(
                id=uuid.uuid4(),
                tai_khoan_id=user.id,
                jti=jti,
                last_activity_at=now,
                expires_at=expires_at,
                ip_address=client_ip,
            )
            self._sessions.add(session_row)
            self._audit.record(
                tai_khoan_id=user.id,
                hanh_dong="LOGIN",
                doi_tuong=f"TAI_KHOAN:{user.id}",
                du_lieu_thay_doi={"email": user.email},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()

        token = self._tokens.create_access_token(user_id=user.id, jti=jti, expires_at=expires_at)
        return token, user

    def logout(self, *, user_id: uuid.UUID, jti: uuid.UUID, client_ip: str | None) -> None:
        now = datetime.now(UTC)
        with self._uow:
            self._sessions.mark_revoked(jti, now)
            self._audit.record(
                tai_khoan_id=user_id,
                hanh_dong="LOGOUT",
                doi_tuong=f"PHIEN_DANG_NHAP:{jti}",
                dia_chi_ip=client_ip,
            )
            self._uow.commit()

    def change_password(
        self,
        *,
        user_id: uuid.UUID,
        old_password: str,
        new_password: str,
        client_ip: str | None,
    ) -> None:
        validate_password_strength(new_password)
        now = datetime.now(UTC)
        with self._uow:
            user = self._users.get_by_id(user_id)
            if user is None:
                raise NotFoundError("Không tìm thấy tài khoản.")
            if not self._hasher.verify(old_password, user.hashed_password):
                raise ValidationError("Mật khẩu hiện tại không đúng.")
            user.hashed_password = self._hasher.hash(new_password)
            self._users.save(user)
            self._sessions.revoke_all_for_user(user_id, now)
            self._audit.record(
                tai_khoan_id=user_id,
                hanh_dong="UPDATE",
                doi_tuong=f"TAI_KHOAN:{user_id}",
                du_lieu_thay_doi={"action": "CHANGE_PASSWORD"},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()

    def list_users(self) -> list[UserAccount]:
        with self._uow:
            return self._users.list_all()

    def create_user(
        self,
        *,
        actor_id: uuid.UUID,
        email: str,
        password: str,
        ho_ten: str,
        vai_tro: str,
        client_ip: str | None,
    ) -> UserAccount:
        if vai_tro not in VALID_ROLES:
            raise ValidationError("Vai trò không hợp lệ (chỉ chấp nhận ADMIN, TO_TRUONG, KE_TOAN).")
        validate_password_strength(password)
        clean_email = email.strip().lower()
        with self._uow:
            if self._users.get_by_email(clean_email) is not None:
                raise ConflictError(f"Email '{clean_email}' đã tồn tại trong hệ thống.")
            user = UserAccount(
                id=uuid.uuid4(),
                email=clean_email,
                hashed_password=self._hasher.hash(password),
                ho_ten=ho_ten.strip(),
                vai_tro=vai_tro,
                is_active=True,
            )
            self._users.add(user)
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"TAI_KHOAN:{user.id}",
                du_lieu_thay_doi={"email": clean_email, "vai_tro": vai_tro},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()

        self._policy.sync_user_role(user_id=str(user.id), role=vai_tro)
        return user

    @staticmethod
    def _apply_user_updates(
        user: UserAccount,
        *,
        ho_ten: str | None,
        vai_tro: str | None,
        is_active: bool | None,
    ) -> tuple[dict[str, object], bool, bool]:
        changes: dict[str, object] = {}
        role_changed = False
        revoke_sessions = False
        if ho_ten is not None:
            user.ho_ten = ho_ten.strip()
            changes["ho_ten"] = user.ho_ten
        if vai_tro is not None and vai_tro != user.vai_tro:
            changes["vai_tro_cu"] = user.vai_tro
            user.vai_tro = vai_tro
            changes["vai_tro_moi"] = vai_tro
            role_changed = True
            revoke_sessions = True
        if is_active is not None:
            if is_active != user.is_active:
                user.is_active = is_active
                changes["is_active"] = is_active
                revoke_sessions = revoke_sessions or not is_active
            if is_active:
                user.failed_attempts = 0
                user.locked_until = None
                changes["unlocked"] = True
        return changes, role_changed, revoke_sessions

    def update_user(
        self,
        *,
        actor_id: uuid.UUID,
        target_user_id: uuid.UUID,
        ho_ten: str | None,
        vai_tro: str | None,
        is_active: bool | None,
        client_ip: str | None,
    ) -> UserAccount:
        if vai_tro is not None and vai_tro not in VALID_ROLES:
            raise ValidationError("Vai trò không hợp lệ.")
        now = datetime.now(UTC)
        with self._uow:
            user = self._users.get_by_id(target_user_id)
            if user is None:
                raise NotFoundError("Không tìm thấy tài khoản cần cập nhật.")
            changes, role_changed, revoke_sessions = self._apply_user_updates(
                user, ho_ten=ho_ten, vai_tro=vai_tro, is_active=is_active
            )
            if revoke_sessions:
                self._sessions.revoke_all_for_user(target_user_id, now)
            self._users.save(user)

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"TAI_KHOAN:{target_user_id}",
                du_lieu_thay_doi=changes,
                dia_chi_ip=client_ip,
            )
            self._uow.commit()

        if role_changed and vai_tro is not None:
            self._policy.sync_user_role(user_id=str(target_user_id), role=vai_tro)
        return user

    def list_policies(self) -> list[tuple[str, str, str]]:
        return self._policy.list_policies()

    def add_policy(
        self, *, actor_id: uuid.UUID, sub: str, obj: str, act: str, client_ip: str | None
    ) -> bool:
        if sub not in VALID_ROLES:
            raise ValidationError("Vai trò chính sách phải là ADMIN, TO_TRUONG hoặc KE_TOAN.")
        added = self._policy.add_policy(sub=sub, obj=obj.strip(), act=act.upper())
        if added:
            with self._uow:
                self._audit.record(
                    tai_khoan_id=actor_id,
                    hanh_dong="CREATE",
                    doi_tuong="CASBIN_RULE",
                    du_lieu_thay_doi={"sub": sub, "obj": obj, "act": act.upper()},
                    dia_chi_ip=client_ip,
                )
                self._uow.commit()
        return added

    def remove_policy(
        self, *, actor_id: uuid.UUID, sub: str, obj: str, act: str, client_ip: str | None
    ) -> bool:
        removed = self._policy.remove_policy(sub=sub, obj=obj.strip(), act=act.upper())
        if removed:
            with self._uow:
                self._audit.record(
                    tai_khoan_id=actor_id,
                    hanh_dong="UPDATE",
                    doi_tuong="CASBIN_RULE",
                    du_lieu_thay_doi={"removed": {"sub": sub, "obj": obj, "act": act.upper()}},
                    dia_chi_ip=client_ip,
                )
                self._uow.commit()
        return removed
