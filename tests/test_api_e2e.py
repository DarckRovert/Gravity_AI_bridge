"""End-to-End FastAPI API & SPA Tests for Gravity AI."""

from fastapi.testclient import TestClient
from server.app import app


def test_api_routes_and_static_spa():
    with TestClient(app) as client:
        r_spa = client.get("/")
        assert r_spa.status_code == 200
        assert "Gravity AI" in r_spa.text

        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        r_lem = client.get("/api/lemonade/status")
        assert r_lem.status_code == 200
        assert "loaded_models" in r_lem.json()

        r_ws = client.get("/api/workspaces")
        assert r_ws.status_code == 200
        assert len(r_ws.json()["workspaces"]) >= 1

        r_skills = client.get("/api/skills")
        assert r_skills.status_code == 200
        skill_names = {s["name"] for s in r_skills.json()["skills"]}
        assert "code-refactor" in skill_names

        r_bad_skill = client.post("/api/skills", json={"name": "!!!", "description": "bad", "instructions": "x"})
        assert r_bad_skill.status_code == 400

        r_ok_skill = client.post("/api/skills", json={"name": "e2e-temp-skill", "description": "temp", "instructions": "hola"})
        assert r_ok_skill.status_code == 200
        r_del_skill = client.delete("/api/skills/e2e-temp-skill")
        assert r_del_skill.status_code == 200

        r_plugs = client.get("/api/plugins")
        assert r_plugs.status_code == 200
        assert len(r_plugs.json()["plugins"]) >= 3

        r_add_plug = client.post("/api/plugins", json={"name": "e2e-temp-mcp", "url": "http://127.0.0.1:9999/sse"})
        assert r_add_plug.status_code == 200
        r_del_plug = client.delete("/api/plugins/e2e-temp-mcp")
        assert r_del_plug.status_code == 200

        r_gw = client.get("/api/gateway/status")
        assert r_gw.status_code == 200
        assert "telegram" in r_gw.json() and "discord" in r_gw.json()

        r_tree = client.get("/api/workspace/tree", params={"path": "."})
        assert r_tree.status_code == 200
        assert "entries" in r_tree.json()

        r_trav = client.get("/api/workspace/file", params={"path": "../secret.txt"})
        assert r_trav.status_code == 400

        r_eng = client.get("/api/engines/status")
        assert r_eng.status_code == 200
        assert "comfyui" in r_eng.json()

        r_gen404 = client.get("/api/generated/no_existe.png")
        assert r_gen404.status_code == 404

        r_stats = client.get("/api/lemonade/stats")
        assert r_stats.status_code == 200
        assert "profiles" in r_stats.json() and "custom_models_dir" in r_stats.json()

        r_foundry = client.get("/api/foundry/status")
        assert r_foundry.status_code == 200
        assert len(r_foundry.json()["presets"]) == 3
