import hashlib
import json
from pathlib import Path

import pytest

from app.main import create_app
from app.platform.configuration import Settings


@pytest.mark.contract
def test_committed_openapi_matches_generated_application_contract() -> None:
    artifact = Path(__file__).parents[4] / "contracts" / "openapi" / "control-plane.json"
    committed = json.loads(artifact.read_text(encoding="utf-8"))
    generated = create_app(Settings(APP_ENV="test")).openapi()
    assert committed == generated


@pytest.mark.contract
def test_openapi_exposes_only_intended_prompt2_operations() -> None:
    paths = create_app(Settings(APP_ENV="test")).openapi()["paths"]
    assert set(paths) == {
        "/health/live",
        "/health/ready",
        "/api/v1/organizations",
        "/api/v1/organizations/{organization_id}",
        "/api/v1/organizations/{organization_id}/membership",
    }
    assert set(paths["/api/v1/organizations"]) == {"get", "post"}
    assert set(paths["/api/v1/organizations/{organization_id}"]) == {"get"}
    assert set(paths["/api/v1/organizations/{organization_id}/membership"]) == {"get"}


@pytest.mark.contract
def test_openapi_generation_is_byte_deterministic() -> None:
    first = json.dumps(
        create_app(Settings(APP_ENV="test")).openapi(), indent=2, sort_keys=True
    ).encode()
    second = json.dumps(
        create_app(Settings(APP_ENV="test")).openapi(), indent=2, sort_keys=True
    ).encode()
    assert hashlib.sha256(first).digest() == hashlib.sha256(second).digest()
