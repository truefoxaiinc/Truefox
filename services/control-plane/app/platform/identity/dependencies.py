from typing import NoReturn

from app.api.errors import ApplicationError
from app.platform.identity.principal import Principal


async def get_current_principal() -> Principal:
    raise_unauthenticated()


def raise_unauthenticated() -> NoReturn:
    raise ApplicationError(
        title="Authentication required",
        detail="Authentication is required for this operation.",
        status=401,
        error_type="https://truefox.example/problems/authentication-required",
    )
