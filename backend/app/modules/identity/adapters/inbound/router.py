import uuid

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field

from app.modules.audit.adapters.outbound.pg_audit import PostgresAuditAdapter
from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    get_container,
    get_current_user,
    require_permission,
)
from app.modules.identity.adapters.outbound.pg_repos import (
    PostgresSessionRepository,
    PostgresUserRepository,
)
from app.modules.identity.application.use_cases import IdentityUseCases
from app.shared.adapters.persistence.system_settings import (
    EDITABLE_SETTING_KEYS,
    PUBLIC_SETTING_KEYS,
    SETTING_DESCRIPTIONS,
    get_effective_settings,
    update_system_settings,
)
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork

router = APIRouter(prefix="/api/v1", tags=["Xác thực & Quản trị"])


class LoginRequest(BaseModel):
    email: str
    password: str


class UserSummaryDTO(BaseModel):
    id: uuid.UUID
    email: str
    ho_ten: str
    vai_tro: str
    is_active: bool


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummaryDTO


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8)


class CreateUserRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)
    ho_ten: str = Field(min_length=2, max_length=100)
    vai_tro: str


class UpdateUserRequest(BaseModel):
    ho_ten: str | None = Field(default=None, min_length=2, max_length=100)
    vai_tro: str | None = None
    is_active: bool | None = None


class CasbinPolicyDTO(BaseModel):
    sub: str
    obj: str
    act: str


class PublicSystemConfigDTO(BaseModel):
    building_name: str
    app_subtitle: str
    management_board_name: str
    login_email_placeholder: str
    sample_apartment_code: str
    sample_period_hint: str
    sample_fee_hint: str
    sample_vehicle_hint: str


class SystemSettingItemDTO(BaseModel):
    key: str
    value: str
    description: str | None = None


class UpdateSystemSettingsRequest(BaseModel):
    settings: dict[str, str]


def _build_use_cases(request: Request) -> IdentityUseCases:
    c = get_container(request)
    uow = SQLAlchemyUnitOfWork(c.session_factory)
    return IdentityUseCases(
        uow=uow,
        users=PostgresUserRepository(uow),
        sessions=PostgresSessionRepository(uow),
        audit=PostgresAuditAdapter(uow),
        hasher=c.password_hasher,
        tokens=c.token_service,
        policy=c.policy_engine,
        max_failed_attempts=c.settings.login_max_failed_attempts,
        lockout_minutes=c.settings.login_lockout_minutes,
        session_hours=c.settings.session_absolute_hours,
    )


@router.post("/auth/jwt/login", response_model=LoginResponse, summary="Đăng nhập hệ thống (UC01)")
def login(payload: LoginRequest, request: Request) -> LoginResponse:
    """Xác thực email/mật khẩu (Argon2), tạo phiên PHIEN_DANG_NHAP và cấp JWT."""
    uc = _build_use_cases(request)
    token, user = uc.login(
        email=payload.email, password=payload.password, client_ip=get_client_ip(request)
    )
    return LoginResponse(
        access_token=token,
        user=UserSummaryDTO(
            id=user.id,
            email=user.email,
            ho_ten=user.ho_ten,
            vai_tro=user.vai_tro,
            is_active=user.is_active,
        ),
    )


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Đăng xuất & thu hồi phiên (UC02)",
)
def logout(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    """Thu hồi tức thì phiên hiện tại trong bảng PHIEN_DANG_NHAP."""
    uc = _build_use_cases(request)
    uc.logout(user_id=current_user.id, jti=current_user.jti, client_ip=get_client_ip(request))


@router.post(
    "/auth/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Đổi mật khẩu (UC02)",
)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    """Đổi mật khẩu đạt chuẩn độ mạnh và thu hồi toàn bộ phiên đang mở."""
    uc = _build_use_cases(request)
    uc.change_password(
        user_id=current_user.id,
        old_password=payload.old_password,
        new_password=payload.new_password,
        client_ip=get_client_ip(request),
    )


@router.get("/auth/me", response_model=UserSummaryDTO, summary="Lấy thông tin tài khoản hiện tại")
def get_me(current_user: AuthenticatedUser = Depends(get_current_user)) -> UserSummaryDTO:
    """Trả về thông tin và vai trò của người dùng đang đăng nhập."""
    return UserSummaryDTO(
        id=current_user.id,
        email=current_user.email,
        ho_ten=current_user.ho_ten,
        vai_tro=current_user.vai_tro,
        is_active=True,
    )


@router.get(
    "/admin/users",
    response_model=list[UserSummaryDTO],
    summary="Danh sách tài khoản (UC03)",
)
def list_users(
    request: Request,
    _: AuthenticatedUser = Depends(require_permission),
) -> list[UserSummaryDTO]:
    """Liệt kê toàn bộ tài khoản cán bộ nội bộ. Chỉ dành cho ADMIN."""
    uc = _build_use_cases(request)
    return [
        UserSummaryDTO(
            id=u.id, email=u.email, ho_ten=u.ho_ten, vai_tro=u.vai_tro, is_active=u.is_active
        )
        for u in uc.list_users()
    ]


@router.post(
    "/admin/users",
    response_model=UserSummaryDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo tài khoản cán bộ mới (UC03)",
)
def create_user(
    payload: CreateUserRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> UserSummaryDTO:
    """Tạo tài khoản mới và gán vai trò tương ứng vào bảng CASBIN_RULE."""
    uc = _build_use_cases(request)
    u = uc.create_user(
        actor_id=current_user.id,
        email=payload.email,
        password=payload.password,
        ho_ten=payload.ho_ten,
        vai_tro=payload.vai_tro,
        client_ip=get_client_ip(request),
    )
    return UserSummaryDTO(
        id=u.id, email=u.email, ho_ten=u.ho_ten, vai_tro=u.vai_tro, is_active=u.is_active
    )


@router.patch(
    "/admin/users/{user_id}",
    response_model=UserSummaryDTO,
    summary="Cập nhật / khóa / đổi vai trò tài khoản (UC03)",
)
def update_user(
    user_id: uuid.UUID,
    payload: UpdateUserRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> UserSummaryDTO:
    """Cập nhật thông tin, mở khóa/khóa tài khoản hoặc đồng bộ vai trò PyCasbin."""
    uc = _build_use_cases(request)
    u = uc.update_user(
        actor_id=current_user.id,
        target_user_id=user_id,
        ho_ten=payload.ho_ten,
        vai_tro=payload.vai_tro,
        is_active=payload.is_active,
        client_ip=get_client_ip(request),
    )
    return UserSummaryDTO(
        id=u.id, email=u.email, ho_ten=u.ho_ten, vai_tro=u.vai_tro, is_active=u.is_active
    )


@router.get(
    "/admin/casbin-policies",
    response_model=list[CasbinPolicyDTO],
    summary="Danh sách chính sách PyCasbin (UC03)",
)
def list_casbin_policies(
    request: Request,
    _: AuthenticatedUser = Depends(require_permission),
) -> list[CasbinPolicyDTO]:
    """Liệt kê toàn bộ rule phân quyền RBAC đang lưu trong CASBIN_RULE."""
    uc = _build_use_cases(request)
    return [CasbinPolicyDTO(sub=s, obj=o, act=a) for s, o, a in uc.list_policies()]


@router.post(
    "/admin/casbin-policies",
    status_code=status.HTTP_201_CREATED,
    summary="Thêm rule chính sách PyCasbin (UC03)",
)
def add_casbin_policy(
    payload: CasbinPolicyDTO,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, bool]:
    """Thêm rule (vai trò, đường dẫn API, phương thức) vào bảng CASBIN_RULE."""
    uc = _build_use_cases(request)
    added = uc.add_policy(
        actor_id=current_user.id,
        sub=payload.sub,
        obj=payload.obj,
        act=payload.act,
        client_ip=get_client_ip(request),
    )
    return {"added": added}


@router.delete("/admin/casbin-policies", summary="Xóa rule chính sách PyCasbin (UC03)")
def delete_casbin_policy(
    payload: CasbinPolicyDTO,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, bool]:
    """Gỡ bỏ rule phân quyền khỏi bảng CASBIN_RULE và ghi nhật ký kiểm toán."""
    uc = _build_use_cases(request)
    removed = uc.remove_policy(
        actor_id=current_user.id,
        sub=payload.sub,
        obj=payload.obj,
        act=payload.act,
        client_ip=get_client_ip(request),
    )
    return {"removed": removed}


@router.get(
    "/system/config",
    response_model=PublicSystemConfigDTO,
    summary="Cấu hình hiển thị & gợi ý nhập liệu công khai",
)
def get_public_system_config(request: Request) -> PublicSystemConfigDTO:
    """Trả về thông tin tên tòa nhà, phụ đề, ban quản trị và gợi ý placeholder cho UI."""
    c = get_container(request)
    with c.session_factory() as s:
        effective = get_effective_settings(s, c.settings)
    return PublicSystemConfigDTO(**{k: effective[k] for k in PUBLIC_SETTING_KEYS})


@router.get(
    "/admin/settings",
    response_model=list[SystemSettingItemDTO],
    summary="Danh sách toàn bộ cấu hình hệ thống có thể chỉnh sửa",
)
def list_admin_settings(
    request: Request,
    _: AuthenticatedUser = Depends(require_permission),
) -> list[SystemSettingItemDTO]:
    """Lấy toàn bộ cấu hình vận hành, thương hiệu và mẫu nhập liệu cho Quản trị viên."""
    c = get_container(request)
    with c.session_factory() as s:
        effective = get_effective_settings(s, c.settings)
    return [
        SystemSettingItemDTO(
            key=k,
            value=effective[k],
            description=SETTING_DESCRIPTIONS.get(k),
        )
        for k in sorted(EDITABLE_SETTING_KEYS)
    ]


@router.patch(
    "/admin/settings",
    response_model=list[SystemSettingItemDTO],
    summary="Cập nhật cấu hình hệ thống",
)
def patch_admin_settings(
    payload: UpdateSystemSettingsRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> list[SystemSettingItemDTO]:
    """Lưu thay đổi cấu hình vào bảng CAU_HINH_HE_THONG và ghi nhật ký kiểm toán."""
    c = get_container(request)
    uow = SQLAlchemyUnitOfWork(c.session_factory)
    with uow:
        assert uow.session is not None
        updated = update_system_settings(uow.session, cfg=c.settings, updates=payload.settings)
        PostgresAuditAdapter(uow).record(
            tai_khoan_id=current_user.id,
            hanh_dong="UPDATE",
            doi_tuong="CAU_HINH_HE_THONG",
            du_lieu_thay_doi={"keys": sorted(payload.settings.keys())},
            dia_chi_ip=get_client_ip(request),
        )
        uow.commit()
    return [
        SystemSettingItemDTO(
            key=k,
            value=updated[k],
            description=SETTING_DESCRIPTIONS.get(k),
        )
        for k in sorted(EDITABLE_SETTING_KEYS)
    ]
