"""Backend phục vụ bản build frontend khi đặt FRONTEND_DIST (image Docker): SPA fallback, không lộ file ngoài thư mục build,
/api/... không khớp vẫn là 404."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.main import mount_frontend


def _dist(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("bí mật", encoding="utf-8")
    return tmp_path


def test_not_mounted_without_a_build_directory(tmp_path):
    assert mount_frontend(FastAPI(), None) is False
    assert mount_frontend(FastAPI(), str(tmp_path)) is False  # chưa có index.html


def test_serves_static_files_and_falls_back_to_index_for_client_routes(tmp_path):
    app = FastAPI()

    @app.get("/api/v1/ping")
    async def ping():
        return {"ok": True}

    assert mount_frontend(app, str(_dist(tmp_path))) is True
    c = TestClient(app)
    assert c.get("/api/v1/ping").json() == {"ok": True}  # route API đăng ký trước vẫn thắng
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/").text == "<html>app</html>"
    assert c.get("/threads/case:abc").text == "<html>app</html>"  # route của React Router
    assert c.get("/api/v1/khong-co").status_code == 404
    r = c.get("/..%2Fsecret.txt")
    assert "bí mật" not in r.text
