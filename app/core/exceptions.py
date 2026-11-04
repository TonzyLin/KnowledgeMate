class AppException(Exception):
    """项目统一业务异常基类。"""

    def __init__(
        self,
        message: str,
        code: str = "BUSINESS_ERROR",
        status_code: int = 400,
    ):
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(message)


class ResourceNotFoundException(AppException):
    def __init__(self, message: str = "请求的资源不存在"):
        super().__init__(
            message=message,
            code="RESOURCE_NOT_FOUND",
            status_code=404,
        )


class PermissionDeniedException(AppException):
    def __init__(self, message: str = "没有权限执行此操作"):
        super().__init__(
            message=message,
            code="PERMISSION_DENIED",
            status_code=403,
        )


class AuthenticationException(AppException):
    def __init__(self, message: str = "身份认证失败"):
        super().__init__(
            message=message,
            code="AUTHENTICATION_FAILED",
            status_code=401,
        )


class ConflictException(AppException):
    def __init__(self, message: str = "资源冲突"):
        super().__init__(
            message=message,
            code="RESOURCE_CONFLICT",
            status_code=409,
        )