class TenancyError(Exception):
    """Base tenancy-domain error."""


class TenancyConflictError(TenancyError):
    pass


class TenantAccessDeniedError(TenancyError):
    pass


class InvalidMembershipTransitionError(TenancyError):
    pass


class InvalidCursorError(TenancyError):
    pass
