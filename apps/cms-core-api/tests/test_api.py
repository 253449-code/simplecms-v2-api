import os
import tempfile

# Configure isolated test environment before importing app
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["ALLOWED_ORIGINS"] = "https://cms-console.example.com"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-pytest-32-chars-min"

from fastapi.testclient import TestClient

from app.main import app


def get_token(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_health_and_docs():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
        docs = client.get("/docs")
        assert docs.status_code == 200


def test_rbac_idempotency_and_delete_rules():
    with TestClient(app) as client:
        admin_tok = get_token(client, "admin@simplecms.mx", "Admin123!")
        editor_tok = get_token(client, "editor@simplecms.mx", "Editor123!")
        lector_tok = get_token(client, "lector@simplecms.mx", "Lector123!")

        # Lector cannot create posts
        r_lec = client.post(
            "/api/v1/posts",
            json={"title": "X", "slug": "x-lec", "content": "c", "author": "L"},
            headers={"Authorization": f"Bearer {lector_tok}"},
        )
        assert r_lec.status_code == 403

        # Editor cannot publish directly
        r_ed_pub = client.post(
            "/api/v1/posts",
            json={
                "title": "Pub",
                "slug": "ed-pub",
                "content": "c",
                "author": "E",
                "status": "PUBLICADO",
            },
            headers={"Authorization": f"Bearer {editor_tok}"},
        )
        assert r_ed_pub.status_code == 403

        # Editor creates draft with Idempotency-Key and replays it
        idem = "idem-test-001"
        draft_payload = {
            "title": "Borrador Idempotente",
            "slug": "borrador-idempotente",
            "content": "Contenido de prueba",
            "author": "Editor",
            "status": "BORRADOR",
        }
        r1 = client.post(
            "/api/v1/posts",
            json=draft_payload,
            headers={"Authorization": f"Bearer {editor_tok}", "Idempotency-Key": idem},
        )
        assert r1.status_code == 201, r1.text
        post_id = r1.json()["id"]

        r2 = client.post(
            "/api/v1/posts",
            json=draft_payload,
            headers={"Authorization": f"Bearer {editor_tok}", "Idempotency-Key": idem},
        )
        assert r2.status_code == 201
        assert r2.headers.get("X-Idempotent-Replay") == "true"
        assert r2.json()["id"] == post_id

        # Admin deletes BORRADOR -> 204 No Content
        r_del = client.delete(
            f"/api/v1/posts/{post_id}",
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert r_del.status_code == 204

        # Admin creates PUBLICADO post -> DELETE must return 409 Conflict
        r_pub = client.post(
            "/api/v1/posts",
            json={
                "title": "Post Publicado",
                "slug": "post-publicado-409",
                "content": "Contenido publicado",
                "author": "Admin",
                "status": "PUBLICADO",
            },
            headers={"Authorization": f"Bearer {admin_tok}", "Idempotency-Key": "idem-pub-409"},
        )
        assert r_pub.status_code == 201
        pub_id = r_pub.json()["id"]

        r_del_pub = client.delete(
            f"/api/v1/posts/{pub_id}",
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert r_del_pub.status_code == 409

        # Archive it -> DELETE must still return 409 Conflict
        r_arch = client.patch(
            f"/api/v1/posts/{pub_id}",
            json={"status": "ARCHIVADO"},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert r_arch.status_code == 200
        assert r_arch.json()["status"] == "ARCHIVADO"

        r_del_arch = client.delete(
            f"/api/v1/posts/{pub_id}",
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert r_del_arch.status_code == 409


def test_strict_cors():
    with TestClient(app) as client:
        ok = client.options(
            "/api/v1/public/posts",
            headers={
                "Origin": "https://cms-console.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert ok.headers.get("access-control-allow-origin") == "https://cms-console.example.com"

        bad = client.options(
            "/api/v1/public/posts",
            headers={
                "Origin": "https://malicious.example.net",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in bad.headers
