class DomainException(Exception):
    """Base exception for pure domain business rule violations."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ValidationError(DomainException):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=422)


class UnauthorizedError(DomainException):
    def __init__(self, message: str = "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.") -> None:
        super().__init__(message, status_code=401)


class ForbiddenError(DomainException):
    def __init__(self, message: str = "Bạn không có quyền thực hiện thao tác này.") -> None:
        super().__init__(message, status_code=403)


class NotFoundError(DomainException):
    def __init__(self, message: str = "Không tìm thấy dữ liệu yêu cầu.") -> None:
        super().__init__(message, status_code=404)


class ConflictError(DomainException):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=409)
