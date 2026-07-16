class IdentityError(Exception):
    """Base identity-domain error."""


class IdentityConflictError(IdentityError):
    pass


class IdentityInactiveError(IdentityError):
    pass
