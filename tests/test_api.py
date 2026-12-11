from fastapi.testclient import TestClient

from tradepilot.api.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_inquiry_then_approve():
    r = client.post("/inquiries", json={"text": "100 bags cement"})
    assert r.status_code == 200
    qid = r.json()["id"]
    a = client.post(f"/quotes/{qid}/approve")
    assert a.status_code == 200 and a.json()["quote"]["status"] == "APPROVED"
    assert client.post(f"/quotes/{qid}/approve").status_code == 409
