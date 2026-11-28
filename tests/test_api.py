from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert set(data["templates"]) == {"modern", "professional", "minimal"}


def test_profile_extract_mock():
    text = "我叫王五，现在在杭州，目标职位是后端工程师，7 年经验，邮箱 wangwu@example.com，负责支付系统重构，延迟降低 50%"
    resp = client.post("/api/profile/extract", json={"text": text})
    assert resp.status_code == 200
    basics = resp.json()["profile"]["basics"]
    assert basics["name"] == "王五"
    assert basics["location"] == "杭州"
    assert basics["title"] == "后端工程师"
    assert basics["email"] == "wangwu@example.com"
    assert resp.json()["profile"]["years"] == 7


def test_profile_extract_empty_rejected():
    assert client.post("/api/profile/extract", json={"text": "   "}).status_code == 400


def test_versions_and_profiles_endpoints():
    assert isinstance(client.get("/api/versions").json()["versions"], list)
    assert isinstance(client.get("/api/profiles").json()["profiles"], list)


def test_profile_mask_and_export(tmp_path, monkeypatch):
    import app.store as store

    monkeypatch.setattr(store, "_DB", tmp_path / "t.db")
    store.init_db()
    profile = {"basics": {"name": "赵七", "email": "zhao@example.com", "phone": "13800000000"}, "experiences": []}
    pid = store.profile_key(profile)
    store.upsert_profile(profile, pid)

    listed = client.get("/api/profiles").json()["profiles"]
    row = next(p for p in listed if p["id"] == pid)
    assert "***" in row["email"]
    assert "zhao@example.com" not in row["email"]

    exported = client.get(f"/api/profiles/{pid}/export").json()
    assert exported["profile"]["basics"]["email"] == "zhao@example.com"
    imported = client.post("/api/profiles/import", json={"profile": exported["profile"]})
    assert imported.status_code == 200
    assert imported.json()["id"] == pid


def test_resume_upload_docx():
    from io import BytesIO

    from docx import Document

    doc = Document()
    doc.add_paragraph("王五 后端工程师 负责支付系统重构")
    buf = BytesIO()
    doc.save(buf)
    files = {"file": ("resume.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    resp = client.post("/api/resume/upload", files=files)
    assert resp.status_code == 200
    assert "王五" in resp.json()["text"]


def test_resume_upload_rejects_bad_type():
    assert client.post("/api/resume/upload", files={"file": ("resume.exe", b"x", "application/octet-stream")}).status_code == 400


def test_files_auth_required(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "auth_token", "secret")
    assert client.get("/files/anything.pdf").status_code == 401
    assert client.get("/files/anything.pdf?token=secret").status_code == 404