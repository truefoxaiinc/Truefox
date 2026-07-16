from app.modules.identity.domain.entities import UserIdentity
from app.modules.identity.domain.enums import UserStatus
from app.modules.identity.persistence.models import UserModel


def to_domain(model: UserModel) -> UserIdentity:
    return UserIdentity(
        id=model.id,
        issuer=model.issuer,
        subject=model.subject,
        email=model.email,
        normalized_email=model.normalized_email,
        display_name=model.display_name,
        status=UserStatus(model.status),
        created_at=model.created_at,
        updated_at=model.updated_at,
        disabled_at=model.disabled_at,
        version=model.version,
    )


def to_model(entity: UserIdentity) -> UserModel:
    return UserModel(
        id=entity.id,
        issuer=entity.issuer,
        subject=entity.subject,
        email=entity.email,
        normalized_email=entity.normalized_email,
        display_name=entity.display_name,
        status=entity.status.value,
        created_at=entity.created_at,
        updated_at=entity.updated_at,
        disabled_at=entity.disabled_at,
        version=entity.version,
    )
