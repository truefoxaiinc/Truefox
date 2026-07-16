import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from tests.fixtures.database import application_settings


@pytest.mark.integration
@pytest.mark.asyncio
async def test_compose_dependencies_and_readiness() -> None:
    app = create_app(application_settings())
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
