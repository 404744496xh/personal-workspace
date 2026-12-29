import asyncio
from datetime import timedelta

from app.core.db import utcnow
from app.modules.jobs import service as jobs
from app.modules.wiki import jobs as wiki_jobs
from app.modules.wiki import repo_wiki
from tests.helpers import PREFIX, project_payload


async def test_enqueue_claim_complete(app):
    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(
            session, owner="tester", kind="wiki.generate", subject="项目A", payload={"x": 1}
        )
        assert job.status == "queued"
        assert wiki_jobs.snapshot(job)["stage"] == "排队中"

        claimed = await jobs.claim(session, "worker-1")
        assert claimed is not None
        assert claimed.id == job.id
        assert claimed.status == "running"
        assert claimed.attempts == 1

        await jobs.complete(session, claimed, {"pages": [{"status": "done"}]})
        assert claimed.status == "done"
        assert claimed.locked_by is None

        fetched = await jobs.get(session, "tester", job.id)
        assert fetched is not None and fetched.status == "done"
        latest = await jobs.latest(session, "tester", "wiki.generate", "项目A")
        assert latest is not None and latest.id == job.id


async def test_enqueue_deduplicates_active_jobs(app):
    async with app.state.db.sessionmaker() as session:
        first = await jobs.enqueue(session, owner="tester", kind="wiki.generate", subject="项目A")
        second = await jobs.enqueue(session, owner="tester", kind="wiki.generate", subject="项目A")
        assert first.id == second.id
        # 不同项目不互相去重
        other = await jobs.enqueue(session, owner="tester", kind="wiki.generate", subject="项目B")
        assert other.id != first.id


async def test_fail_retries_then_marks_failed(app):
    async with app.state.db.sessionmaker() as session:
        await jobs.enqueue(
            session,
            owner="tester",
            kind="wiki.generate",
            subject="项目A",
            max_attempts=2,
        )
        claimed = await jobs.claim(session, "worker-1")
        assert claimed is not None
        await jobs.fail(session, claimed, "boom")
        assert claimed.status == "queued"
        assert claimed.run_at > utcnow()

        # 退避时间未到，抢不到
        assert await jobs.claim(session, "worker-1") is None

        claimed.run_at = utcnow() - timedelta(seconds=1)
        await session.commit()
        again = await jobs.claim(session, "worker-1")
        assert again is not None
        assert again.attempts == 2
        await jobs.fail(session, again, "boom again")
        assert again.status == "failed"


async def test_recover_stale_jobs(app):
    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(session, owner="tester", kind="wiki.generate", subject="项目A")
        claimed = await jobs.claim(session, "dead-worker")
        assert claimed is not None
        claimed.locked_until = utcnow() - timedelta(seconds=1)
        await session.commit()

        recovered = await jobs.recover_stale(session)
        assert recovered == 1
        row = await jobs.get(session, "tester", job.id)
        assert row is not None
        assert row.status == "queued"
        assert row.locked_by is None


async def test_job_owner_isolation(app):
    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(session, owner="alice", kind="wiki.generate", subject="项目A")
        assert await jobs.get(session, "bob", job.id) is None
        assert await jobs.latest(session, "bob", "wiki.generate", "项目A") is None


async def test_dedupe_any_blocks_done_jobs(app):
    async with app.state.db.sessionmaker() as session:
        first = await jobs.enqueue(
            session,
            owner="tester",
            kind="backup.auto",
            subject="2026-12-15",
            dedupe_scope="any",
        )
        claimed = await jobs.claim(session, "worker-1")
        assert claimed is not None
        await jobs.complete(session, claimed)
        again = await jobs.enqueue(
            session,
            owner="tester",
            kind="backup.auto",
            subject="2026-12-15",
            dedupe_scope="any",
        )
        assert again.id == first.id
        # 只挡进行中时，已完成任务允许再入队
        fresh = await jobs.enqueue(
            session,
            owner="tester",
            kind="backup.auto",
            subject="2026-12-15",
            dedupe_scope="active",
        )
        assert fresh.id != first.id


async def test_cancel_queued_job_frees_active_slot(app):
    async with app.state.db.sessionmaker() as session:
        first = await jobs.enqueue(session, owner="tester", kind="wiki.generate", subject="项目A")
        cancelled = await jobs.cancel(session, "tester", first.id)
        assert cancelled is not None and cancelled.status == "cancelled"
        assert await jobs.claim(session, "worker-1") is None

        fresh = await jobs.enqueue(session, owner="tester", kind="wiki.generate", subject="项目A")
        assert fresh.id != first.id


async def test_cancel_wiki_job_endpoint(client, app):
    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(
            session, owner="tester", kind="wiki.generate", subject="项目A"
        )
    response = await client.post(
        f"{PREFIX}/projects/项目A/wiki/jobs/{job.id}/cancel"
    )
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert response.json()["stage"] == "已中断"


async def test_cancel_running_wiki_job_stops_generation(app, monkeypatch):
    started = asyncio.Event()
    interrupted = asyncio.Event()

    async def fake_generate(*_args, **_kwargs):
        started.set()
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            interrupted.set()
            raise

    monkeypatch.setattr(repo_wiki, "generate", fake_generate)
    monkeypatch.setattr(wiki_jobs, "CANCEL_POLL_SECONDS", 0.02)

    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(
            session,
            owner="tester",
            kind="wiki.generate",
            subject="项目A",
            payload={"project": "项目A"},
        )
        claimed = await jobs.claim(session, "worker-1")
        assert claimed is not None

    runner = asyncio.create_task(wiki_jobs.run(app.state.db, claimed))
    await asyncio.wait_for(started.wait(), timeout=2)
    async with app.state.db.sessionmaker() as session:
        stopped = await wiki_jobs.cancel_job(session, "tester", "项目A", job.id)
        assert stopped is not None and stopped.status == "cancelled"

    await asyncio.wait_for(runner, timeout=2)
    assert interrupted.is_set()
    async with app.state.db.sessionmaker() as session:
        row = await jobs.get(session, "tester", job.id)
        assert row is not None
        assert row.status == "cancelled"
        assert wiki_jobs.snapshot(row)["stage"] == "已中断"


async def test_retry_failed_job_endpoint_creates_retry_job(client, app, tmp_path, monkeypatch):
    from app.modules.settings import service as settings_service

    class FakeClient:
        configured = True

    monkeypatch.setattr(settings_service, "ai_client_for", lambda *_a, **_k: FakeClient())
    root = tmp_path / "repo"
    root.mkdir()
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(
                title="重试项目",
                repos=[
                    {
                        "id": "repo-1",
                        "name": "代码",
                        "platform": "other",
                        "url": None,
                        "branch": "main",
                        "localPath": str(root),
                    }
                ],
            ),
        )
    ).json()
    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(
            session,
            owner="tester",
            kind="wiki.generate",
            subject=project["name"],
            payload={"project": project["name"], "repo_id": "repo-1"},
        )
        claimed = await jobs.claim(session, "worker-1")
        assert claimed is not None
        await jobs.complete(
            session,
            claimed,
            {
                "pages": [
                    {"slug": "flow-3", "title": "流程：线上学习流程", "status": "failed", "error": "AI 接口超时，请重试"},
                    {"slug": "flow-4", "title": "流程：考试整体流程", "status": "failed", "error": "AI 接口超时，请重试"},
                ]
            },
        )

    response = await client.post(
        f"{PREFIX}/projects/{project['name']}/wiki/jobs/{job.id}/retry-failed"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "queued"
    assert data["id"] != job.id
    async with app.state.db.sessionmaker() as session:
        row = await jobs.get(session, "tester", data["id"])
        assert row is not None
        assert row.payload["mode"] == "retry"
        assert [item["slug"] for item in row.payload["retry_pages"]] == ["flow-3", "flow-4"]


async def test_retry_failed_job_accepts_failed_source_and_ignores_other_kinds(
    client, app, tmp_path, monkeypatch
):
    from app.modules.settings import service as settings_service

    class FakeClient:
        configured = True

    monkeypatch.setattr(settings_service, "ai_client_for", lambda *_a, **_k: FakeClient())
    root = tmp_path / "repo"
    root.mkdir()
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(
                title="失败重试项目",
                repos=[
                    {
                        "id": "repo-1",
                        "name": "代码",
                        "platform": "other",
                        "url": None,
                        "branch": "main",
                        "localPath": str(root),
                    }
                ],
            ),
        )
    ).json()
    pages = [
        {
            "slug": "state-6",
            "title": "状态：调研发布状态",
            "status": "failed",
            "error": "archify 校验未通过",
        }
    ]
    async with app.state.db.sessionmaker() as session:
        job = await jobs.enqueue(
            session,
            owner="tester",
            kind="wiki.generate",
            subject=project["name"],
            payload={"project": project["name"], "repo_id": "repo-1"},
        )
        claimed = await jobs.claim(session, "worker-1")
        assert claimed is not None
        await jobs.progress(
            session,
            claimed,
            {"stage": "生成失败", "done": 1, "total": 1, "pages": pages},
        )
        claimed.result = {"pages": pages}
        await jobs.fail(session, claimed, "1 个页面生成失败", retry=False)
        other = await jobs.enqueue(
            session,
            owner="tester",
            kind="report.generate",
            subject=project["name"],
            payload={},
        )

    assert (
        await client.get(f"{PREFIX}/projects/{project['name']}/wiki/jobs/{other.id}")
    ).status_code == 404
    assert (
        await client.post(
            f"{PREFIX}/projects/{project['name']}/wiki/jobs/{other.id}/retry-failed"
        )
    ).status_code == 404

    response = await client.post(
        f"{PREFIX}/projects/{project['name']}/wiki/jobs/{job.id}/retry-failed"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "queued"
    assert data["id"] != job.id
    async with app.state.db.sessionmaker() as session:
        row = await jobs.get(session, "tester", data["id"])
        assert row is not None
        assert row.payload["mode"] == "retry"
        assert [item["slug"] for item in row.payload["retry_pages"]] == ["state-6"]
