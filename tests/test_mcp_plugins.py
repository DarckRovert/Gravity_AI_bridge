"""Tests for FastMCP plugins discovery, hardening, and tool registration."""

import importlib.util
import json
from pathlib import Path
import pytest

from kernel.mcp_hub import MCPHub


def test_all_four_plugins_load_cleanly():
    plugins_dir = Path(__file__).resolve().parent.parent / "plugins"
    expected = ["obs_mcp.py", "gameserver_mcp.py", "journalist_mcp.py", "comfyui_mcp.py"]
    for fname in expected:
        fp = plugins_dir / fname
        assert fp.is_file(), f"Missing plugin {fname}"
        spec = importlib.util.spec_from_file_location(f"test_plug_{fname[:-3]}", fp)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert hasattr(mod, "mcp")


def test_plugins_hardening_real_behavior(tmp_path: Path, monkeypatch):
    # 1. Journalist atomic publish + slug dedup
    import plugins.journalist_mcp as jm
    portal = tmp_path / "portal"
    data_dir = portal / "src" / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "news.json").write_text("[]", encoding="utf-8")
    monkeypatch.setenv("GRAVITY_PORTAL_DIR", str(portal))

    r1 = jm.publish_portal_article("Titulo Prueba", "Resumen", "Contenido 1", category="IA", region="Perú", tags=["local"])
    r2 = jm.publish_portal_article("Titulo Prueba", "Resumen", "Contenido 2")
    assert r1["ok"] is True and r1["slug"] == "titulo-prueba" and r1["id"] == "titulo-prueba"
    assert r2["ok"] is True and r2["slug"] == "titulo-prueba-2"
    saved_json = json.loads((data_dir / "news.json").read_text(encoding="utf-8"))
    assert saved_json[0]["fullText"] == "Contenido 2"
    assert saved_json[1]["excerpt"] == "Resumen"
    assert saved_json[1]["region"] == "Perú"
    listed = jm.list_portal_articles("news", 5)
    assert listed["total"] == 2
    assert jm.delete_portal_article("titulo-prueba-2", "news")["ok"] is True
    assert jm.list_portal_articles("news", 5)["total"] == 1
    assert jm._extract_yt_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert "hola mundo" in jm._clean_caption_payload("WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nhola mundo")

    # 2. GameServer tail_log reads last N lines cleanly & soap_command escapes XML
    import plugins.gameserver_mcp as gm
    log_f = tmp_path / "Server.log"
    log_f.write_text("\n".join(f"line-{i}" for i in range(1, 51)), encoding="utf-8")
    monkeypatch.setenv("PROJECT_JAINA_LOG", str(log_f))
    tailed = gm.gameserver_tail_log(5)
    assert tailed["lines"] == ["line-46", "line-47", "line-48", "line-49", "line-50"]

    captured = {}

    def _fake_post(url, auth=None, content=b"", timeout=10.0):
        captured["xml"] = content.decode("utf-8")
        raise RuntimeError("offline")

    monkeypatch.setattr(gm.httpx, "post", _fake_post)
    res_soap = gm.gameserver_soap_command("announce <test> & ok")
    assert "error" in res_soap
    assert "&lt;test&gt; &amp; ok" in captured["xml"]

    # 3. OBS overlay create & delete sanitization + WS v5 SHA-256 auth helper
    import plugins.obs_mcp as om
    monkeypatch.setattr(om, "_overlays_dir", lambda: tmp_path / "overlays")
    created = om.obs_create_overlay("../evil_overlay", "<h1>Live</h1>")
    assert created["ok"] is True
    assert Path(created["path"]).parent == (tmp_path / "overlays").resolve()
    assert om.obs_delete_overlay("evil_overlay")["ok"] is True
    auth_sig = om._compute_obs_auth("secret", "salt123", "chal456")
    assert isinstance(auth_sig, str) and len(auth_sig) == 44

    # 4. Visual / ComfyUI plugin guards & FFmpeg real slideshow build
    import plugins.comfyui_mcp as cm
    st = cm.visual_engines_status()
    assert "comfyui" in st and "fooocus" in st and "v2v" in st
    assert cm.visual_start_engine("invalid_engine")["ok"] is False
    if st.get("ffmpeg_available"):
        # Write tiny valid 2x2 BMP (zero mocks, real FFmpeg encode -> real MP4)
        bmp_bytes = (
            b"BM\x46\x00\x00\x00\x00\x00\x00\x00\x36\x00\x00\x00\x28\x00\x00\x00"
            b"\x02\x00\x00\x00\x02\x00\x00\x00\x01\x00\x18\x00\x00\x00\x00\x00"
            b"\x10\x00\x00\x00\x13\x0b\x00\x00\x13\x0b\x00\x00\x00\x00\x00\x00"
            b"\x00\x00\x00\x00" + b"\xff\x00\x00\x00\xff\x00\x00\x00" * 2
        )
        img_p = tmp_path / "frame.bmp"
        img_p.write_bytes(bmp_bytes)
        monkeypatch.setattr(cm, "GENERATED_DIR", tmp_path / "gen")
        vid = cm.video_create_slideshow([str(img_p)], output_name="test_slide.mp4", seconds_per_image=0.5)
        assert vid["ok"] is True
        assert Path(vid["path"]).is_file() and vid["bytes"] > 500


@pytest.mark.asyncio
async def test_mcp_hub_toggle_add_delete_and_list_tools(tmp_path: Path):
    hub = MCPHub(config_path=tmp_path / "mcp_servers.json")
    servers = hub.list_servers()
    assert {s["name"] for s in servers} == {"obs", "journalist", "comfyui"}
    assert all(s["enabled"] is False for s in servers)

    toggled = hub.toggle_server("comfyui", enabled=True)
    assert toggled["enabled"] is True

    tools = await hub.list_server_tools("comfyui")
    tool_names = {t["name"] for t in tools}
    assert {
        "visual_engines_status",
        "visual_start_engine",
        "comfyui_queue_status",
        "comfyui_list_checkpoints",
        "comfyui_submit_prompt",
        "comfyui_generate_image",
        "fooocus_generate_image",
        "image_generate_pollinations",
        "video_create_slideshow",
    }.issubset(tool_names)

    obs_tools = await hub.list_server_tools("obs")
    assert {"obs_status", "obs_list_scenes", "obs_switch_scene", "obs_record_control", "obs_create_overlay"}.issubset(
        {t["name"] for t in obs_tools}
    )

    jour_tools = await hub.list_server_tools("journalist")
    assert {"list_portal_articles", "publish_portal_article", "delete_portal_article", "rss_fetch_news", "scrape_article_url", "youtube_analyze_url", "portal_upload_r2"}.issubset(
        {t["name"] for t in jour_tools}
    )

    added = hub.add_server(name="custom-ext", url="http://127.0.0.1:9999/sse")
    assert added["custom"] is True
    assert hub.delete_server("custom-ext") is True


@pytest.mark.asyncio
async def test_external_mcp_server_stdio_and_offload_tools(tmp_path: Path):
    from fastmcp import Client
    from fastmcp.client.transports import StdioTransport

    root = Path(__file__).resolve().parent.parent
    py_exe = root / ".venv" / "Scripts" / "python.exe"
    ext_ws = tmp_path / "mcp_ws"
    ext_ws.mkdir()

    transport = StdioTransport(
        command=str(py_exe),
        args=[str(root / "mcp_server.py")],
        cwd=str(root.parent),
    )
    async with Client(transport) as client:
        tools = {t.name for t in await client.list_tools()}
        assert {
            "lemonade_health",
            "gravity_local_ask",
            "gravity_summarize_files",
            "gravity_delegate_task",
            "gravity_web_research",
            "gravity_list_plugins",
            "gravity_plugin_call",
            "workspace_search_memory",
            "workspace_save_memory",
            "workspace_write_file",
            "workspace_edit_file",
            "workspace_undo_change",
            "workspace_run_command",
            "gravity_audit_document",
            "gravity_inspect_image",
            "gravity_inspect_pdf",
            "gravity_foundry_status",
            "gravity_foundry_export_dataset",
        }.issubset(tools)
        res = await client.call_tool("gravity_list_plugins", {})
        assert res is not None

        wr = await client.call_tool(
            "workspace_write_file",
            {"path": "nota.txt", "content": "Hola N° 1\n", "workspace_path": str(ext_ws)},
        )
        assert wr.data["ok"] is True

        ed = await client.call_tool(
            "workspace_edit_file",
            {"path": "nota.txt", "target": "Hola N° 1", "replacement": "Hola N° 2", "workspace_path": str(ext_ws)},
        )
        assert ed.data["ok"] is True
        snap_id = ed.data["snapshot_id"]

        cmd = await client.call_tool(
            "workspace_run_command",
            {"command": "python -c \"print('UTF8_OK_Perú')\"", "workspace_path": str(ext_ws)},
        )
        assert cmd.data["exit_code"] == 0
        assert "UTF8_OK_Perú" in cmd.data["stdout"]

        aud = await client.call_tool(
            "gravity_audit_document",
            {"path": "nota.txt", "required_terms": ["N° 2"], "forbidden_terms": ["PROHIBIDO"], "workspace_path": str(ext_ws)},
        )
        assert aud.data["passed"] is True

        un = await client.call_tool(
            "workspace_undo_change",
            {"snapshot_id": snap_id, "workspace_path": str(ext_ws)},
        )
        assert un.data["ok"] is True
        assert "Hola N° 1" in (ext_ws / "nota.txt").read_text(encoding="utf-8")

    # Verify ad-hoc external workspace resolution builds a complete WorkspaceConfig
    import shutil
    import mcp_server
    ws_ext = mcp_server._resolve_ws(str(ext_ws))
    try:
        assert ws_ext.memory_db and ws_ext.snapshots_dir and ws_ext.sessions_db
    finally:
        if ws_ext.id.startswith("adhoc-"):
            shutil.rmtree(Path(ws_ext.memory_db).parent, ignore_errors=True)
