import httpx
import pytest

from tta.server import app as server


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_catalog_tracks_installs_and_removals_without_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("TTA_MODELS_DIR", str(tmp_path))
    monkeypatch.setenv("TTA_WEB_AI_CHECKPOINT", str(tmp_path / "missing.pt"))
    monkeypatch.setattr(server, "find_spec", lambda name: True)
    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
        async def models():
            return (await client.get("/api/models")).json()["models"]

        assert await models() == []
        (tmp_path / "a.pt").touch()
        (tmp_path / "b.pt").touch()
        (tmp_path / "manifest.json").write_text('{"models":[{"file":"a.pt","title":"Peace SOTA"}]}')
        assert await models() == [{"id": "model:a.pt", "title": "Peace SOTA"},
                                  {"id": "model:b.pt", "title": "b"}]
        (tmp_path / "a.pt").unlink()
        assert await models() == [{"id": "model:b.pt", "title": "b"}]
        for key in ("model:a.pt", "model:../b.pt"):
            reply = await client.post("/api/matches", json={"seats": ["human", key]})
            assert reply.status_code == 422
        reply = await client.post("/api/matches", json={"seats": ["human", "model:b.pt", "rule"],
                                                        "player_count": 3})
        assert reply.status_code == 422
        monkeypatch.setattr(server, "find_spec", lambda name: None)
        assert await models() == []


@pytest.mark.anyio
async def test_folder_opener_is_local_and_fixed(tmp_path, monkeypatch):
    target = tmp_path / "models"
    monkeypatch.setenv("TTA_MODELS_DIR", str(target))
    opened = []
    monkeypatch.setattr(server.os, "startfile", opened.append, raising=False)
    url = "/api/models/open-folder"
    header = {"X-TTA-Open-Folder": "1"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app),
                                 base_url="http://localhost") as client:
        assert (await client.post(url)).status_code == 403
        assert (await client.post(url, headers={**header, "Host": "other.test"})).status_code == 403
        assert (await client.post(url, headers={**header, "Sec-Fetch-Site": "cross-site"})).status_code == 403
        if server.os.name == "nt":
            assert (await client.post(url, headers=header)).status_code == 204
            assert opened == [target] and target.is_dir()
    remote = httpx.ASGITransport(app=server.app, client=("192.168.1.25", 12000))
    async with httpx.AsyncClient(transport=remote, base_url="http://localhost") as client:
        assert not (await client.get("/api/models")).json()["can_open_folder"]
        assert (await client.post(url, headers=header)).status_code == 403
