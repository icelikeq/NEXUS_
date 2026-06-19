from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_read_health():
    """
    Verify health check returns active state, RLS flags, and multi-agent metrics.
    """
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert data["tenancy_mode"] == "multi-tenant-RLS"
    assert data["active_subagents"] == 10
