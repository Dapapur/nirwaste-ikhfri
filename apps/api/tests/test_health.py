import asyncio

from httpx import ASGITransport, AsyncClient

from api.main import app


def test_liveness() -> None:
    async def request_liveness() -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/health/live")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    asyncio.run(request_liveness())
