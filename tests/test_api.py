from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_create_transaction():
    response = client.post("/api/v1/transactions/", json={
        "id": "test1",
        "correlation_id": "corr1",
        "amount": 100.0,
        "from_account": "acc1",
        "to_account": "acc2",
        "timestamp": "2025-10-19T10:00:00Z",
        "type": "transfer"
    })
    assert response.status_code == 200