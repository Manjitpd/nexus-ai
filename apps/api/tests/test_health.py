def test_health_ok_when_database_and_vector_are_available(client, monkeypatch):
    monkeypatch.setattr("app.services.health.check_database", lambda: ("ok", "ok"))

    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["vector_extension"] == "ok"
    assert body["app"]
    assert body["environment"]


def test_health_is_degraded_when_the_database_is_down(client, monkeypatch):
    monkeypatch.setattr("app.services.health.check_database", lambda: ("error", "error"))

    response = client.get("/api/health")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == "error"
    assert body["vector_extension"] == "error"


def test_health_stays_up_when_pgvector_is_missing(client, monkeypatch):
    monkeypatch.setattr("app.services.health.check_database", lambda: ("ok", "missing"))

    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["vector_extension"] == "missing"


def test_live_health_reports_database_state(client):
    response = client.get("/api/health")
    body = response.json()

    assert set(body) == {"status", "app", "environment", "database", "vector_extension"}
    if body["database"] == "ok":
        assert response.status_code == 200
        assert body["status"] == "ok"
    else:
        assert response.status_code == 503
        assert body["status"] == "degraded"
