import ast
from inspect import signature
from pathlib import Path

import pytest

from app.modules.tenancy.persistence.repository import TenantRepository
from app.platform.tenancy import TenantContext

APP_ROOT = Path(__file__).parents[2] / "app"


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


@pytest.mark.architecture
def test_tenant_repository_requires_non_optional_tenant_context() -> None:
    parameter = signature(TenantRepository.__init__).parameters["context"]
    assert parameter.annotation is TenantContext
    assert parameter.default is parameter.empty


@pytest.mark.architecture
def test_domain_modules_do_not_import_fastapi_or_sqlalchemy() -> None:
    domain_files = list((APP_ROOT / "modules" / "identity" / "domain").glob("*.py"))
    domain_files += list((APP_ROOT / "modules" / "tenancy" / "domain").glob("*.py"))
    for path in domain_files:
        imports = imported_modules(path)
        assert not any(name.startswith(("fastapi", "sqlalchemy")) for name in imports), path


@pytest.mark.architecture
def test_identity_and_tenancy_do_not_import_later_business_modules() -> None:
    forbidden = ("app.modules.cameras", "app.modules.events", "app.modules.alerts")
    files = list((APP_ROOT / "modules" / "identity").rglob("*.py"))
    files += list((APP_ROOT / "modules" / "tenancy").rglob("*.py"))
    for path in files:
        imports = imported_modules(path)
        assert not any(name.startswith(forbidden) for name in imports), path


@pytest.mark.architecture
def test_no_runtime_schema_creation_rls_disable_or_debug_principal_bypass() -> None:
    banned = ("create_all", "row_security = off", "x-user-id", "x-principal-id", "x-admin")
    for path in APP_ROOT.rglob("*.py"):
        source = path.read_text(encoding="utf-8").casefold()
        assert not any(term in source for term in banned), path
