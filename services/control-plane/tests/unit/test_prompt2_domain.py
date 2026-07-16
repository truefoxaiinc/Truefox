from uuid import UUID

import pytest

from app.modules.identity.domain.entities import UserIdentity, normalize_email
from app.modules.identity.domain.enums import UserStatus
from app.modules.tenancy.application.queries import decode_cursor
from app.modules.tenancy.domain.entities import Membership, Organization, normalize_slug
from app.modules.tenancy.domain.enums import MembershipStatus
from app.modules.tenancy.domain.errors import InvalidCursorError, InvalidMembershipTransitionError
from app.platform.identifiers import new_uuid7


def test_uuid7_is_valid_version_seven_and_time_sortable() -> None:
    identifiers = [new_uuid7() for _ in range(20)]
    assert all(
        isinstance(identifier, UUID) and identifier.version == 7 for identifier in identifiers
    )
    assert identifiers == sorted(identifiers)


def test_prompt2_entities_receive_uuid7_before_persistence() -> None:
    user = UserIdentity.create("https://issuer.example", "subject-1")
    organization = Organization.create("acme-security", "Acme Security")
    membership = Membership.create_pending(organization.id, user.id)
    assert {user.id.version, organization.id.version, membership.id.version} == {7}


def test_slug_normalization() -> None:
    assert normalize_slug("  Acme-Security  ") == "acme-security"


@pytest.mark.parametrize("slug", ["ab", "-acme", "acme-", "acme--security", "acme security"])
def test_invalid_slug_rejection(slug: str) -> None:
    with pytest.raises(ValueError, match="slug"):
        normalize_slug(slug)


def test_email_normalization_without_global_linking() -> None:
    display, normalized = normalize_email("  Person.Name@Example.COM  ")
    assert display == "Person.Name@Example.COM"
    assert normalized == "person.name@example.com"


def test_membership_transition_matrix() -> None:
    membership = Membership.create_pending(new_uuid7(), new_uuid7())
    active = membership.activate()
    suspended = active.suspend()
    revoked = suspended.revoke()
    assert [membership.status, active.status, suspended.status, revoked.status] == [
        MembershipStatus.PENDING,
        MembershipStatus.ACTIVE,
        MembershipStatus.SUSPENDED,
        MembershipStatus.REVOKED,
    ]


def test_revoked_membership_cannot_reactivate() -> None:
    revoked = Membership.create_active(new_uuid7(), new_uuid7()).revoke()
    with pytest.raises(InvalidMembershipTransitionError):
        revoked.activate()


def test_oversized_cursor_is_rejected_before_decoding() -> None:
    with pytest.raises(InvalidCursorError):
        decode_cursor("A" * 10_000)


def test_pending_membership_cannot_be_suspended() -> None:
    pending = Membership.create_pending(new_uuid7(), new_uuid7())
    with pytest.raises(InvalidMembershipTransitionError):
        pending.suspend()


def test_disable_user_sets_timestamp_and_version() -> None:
    active = UserIdentity.create("issuer", "subject")
    disabled = active.disable()
    assert disabled.status is UserStatus.DISABLED
    assert disabled.disabled_at is not None
    assert disabled.version == 2
