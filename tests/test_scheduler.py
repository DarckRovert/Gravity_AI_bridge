"""Tests for SQLite-backed APScheduler CronScheduler including restart."""

from pathlib import Path
import pytest

from kernel.scheduler import CronScheduler


@pytest.mark.asyncio
async def test_cron_job_lifecycle_and_restart(tmp_path: Path, temp_workspace):
    sched = CronScheduler(db_path=tmp_path / "sched.db")
    sched.start()
    job = sched.create_job(
        name="Check repo",
        cron_expr="0 9 * * *",
        prompt="Resume estado",
        workspace_id=temp_workspace.id,
        enabled=True,
    )
    assert job["name"] == "Check repo"
    assert len(sched.list_jobs()) == 1

    toggled = sched.toggle_job(job["id"])
    assert toggled is not None and toggled["enabled"] is False

    with pytest.raises(Exception):
        sched.create_job(name="Bad", cron_expr="invalid-cron", prompt="x")

    assert sched.delete_job(job["id"]) is True
    assert sched.list_jobs() == []

    # Verify stop -> start restart works cleanly
    sched.stop()
    sched.start()
    sched.stop()
