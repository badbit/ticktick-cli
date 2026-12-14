import json
import os
import stat
import time
from datetime import date
from email.utils import formatdate
from zoneinfo import ZoneInfo

import httpx
import pytest

from ticktick_tui.api import API_URL, APIError, ConflictError, TickTickAPI
from ticktick_tui.model import day_of, select_tasks
from ticktick_tui.service import Service, demo_snapshot
from ticktick_tui.storage import Store, cache_path


@pytest.fixture
def store():
    value = Store()
    yield value
    value.close()


@pytest.fixture
async def api():
    value = TickTickAPI("fake-token")
    yield value
    await value.close()


async def test_partial_download_never_replaces_cache(api, store, respx_mock):
    old = demo_snapshot()
    store.put("snapshot", old)
    service = Service(api, store)
    respx_mock.get(API_URL + "project").respond(json=[{"id": "a"}, {"id": "b"}])
    respx_mock.get(API_URL + "project/a/data").respond(json={"tasks": [{"id": "new"}]})
    respx_mock.get(API_URL + "project/b/data").respond(503)
    with pytest.raises(APIError):
        await service.refresh()
    assert service.snapshot == old == store.get("snapshot")
    assert not service.online
    assert await service.refresh() is False  # Honors backoff instead of hammering the API.


async def test_refresh_recovers_and_includes_inbox(api, store, respx_mock):
    service = Service(api, store)
    respx_mock.get(API_URL + "project").respond(json=[{"id": "inbox", "name": "Inbox"}])
    respx_mock.get(API_URL + "project/inbox/data").respond(json={"tasks": [{"id": "a", "status": 0}]})
    assert await service.refresh()
    assert service.online
    assert service.snapshot["tasks"][0]["projectId"] == "inbox"


async def test_update_keeps_unedited_remote_fields(api, respx_mock):
    baseline = {"id": "a", "projectId": "p", "title": "Old", "status": 0, "content": "Notes"}
    # Another device edited notes: a title-only update should keep those notes.
    respx_mock.get(API_URL + "project/p/task/a").respond(json={**baseline, "content": "New notes"})
    write = respx_mock.post(API_URL + "task/a").respond(json={**baseline, "title": "New"})
    await api.update(baseline, {"title": "New"})
    assert json.loads(write.calls.last.request.content) == {"id": "a", "projectId": "p", "title": "New"}


async def test_conflict_blocks_write(api, respx_mock):
    baseline = {"id": "a", "projectId": "p", "title": "Old", "status": 0}
    respx_mock.get(API_URL + "project/p/task/a").respond(json={**baseline, "title": "Mobile edit"})
    write = respx_mock.post(API_URL + "task/a").respond(json={})
    with pytest.raises(ConflictError):
        await api.update(baseline, {"title": "Local edit"})
    assert not write.called


async def test_completion_checks_recurring_task_version(api, respx_mock):
    baseline = {"id": "a", "projectId": "p", "status": 0, "dueDate": "2026-09-08"}
    read = respx_mock.get(API_URL + "project/p/task/a").respond(json={**baseline, "dueDate": "2026-09-09"})
    write = respx_mock.post(API_URL + "project/p/task/a/complete").respond(200)
    with pytest.raises(ConflictError):
        await api.complete(baseline)
    assert not write.called
    read.respond(json=baseline)
    await api.complete(baseline)
    assert write.call_count == 1


async def test_uncertain_creation_not_retried(api, store, respx_mock):
    service = Service(api, store)
    service.online = True
    route = respx_mock.post(API_URL + "task").mock(side_effect=httpx.ReadTimeout("private details"))
    with pytest.raises(APIError) as err:
        await service.mutate("create", fields={"title": "Once", "projectId": "p"})
    assert err.value.uncertain and "private details" not in str(err.value)
    with pytest.raises(APIError):
        await service.mutate("create", fields={"title": "Once", "projectId": "p"})
    assert route.call_count == 1


@pytest.mark.parametrize("status", [401, 403, 429, 500])
async def test_errors_hide_response_contents(api, respx_mock, status):
    respx_mock.get(API_URL + "project").respond(status, text="secret user data", headers={"Retry-After": "120"})
    with pytest.raises(APIError) as err:
        await api.snapshot()
    assert "secret" not in str(err.value)
    if status == 429:
        assert err.value.retry_after == 120


def test_calendar_dates_and_upcoming_boundary():
    viewer = ZoneInfo("America/Tijuana")
    task = {"id": "a", "dueDate": "2026-09-09T00:00:00+0000", "timeZone": "UTC", "isAllDay": True}
    assert day_of(task, viewer) == date(2026, 9, 9)
    assert day_of({**task, "isAllDay": False}, viewer) == date(2026, 9, 8)
    tasks = [{"id": str(i), "dueDate": f"2026-09-{8 + i:02d}T12:00:00+0000", "isAllDay": True,
              "timeZone": "UTC", "status": 0} for i in range(8)]
    assert len(select_tasks(tasks, "upcoming", tz=viewer, today=date(2026, 9, 8))) == 7
    assert not select_tasks([{**task, "status": 2}], "all")


def test_corrupt_cache_row_falls_back_instead_of_crashing(tmp_path):
    path = tmp_path / "cache.sqlite3"
    s = Store(path)
    s.db.execute("INSERT OR REPLACE INTO state VALUES ('snapshot', '{corrupt')")
    s.db.commit()
    assert s.get("snapshot", {"projects": []}) == {"projects": []}
    assert s.get("snapshot") is None  # corrupt row was dropped, not returned again
    s.close()


def test_misshapen_stored_snapshot_falls_back_to_empty(store):
    store.put("snapshot", {"foo": 1})
    service = Service(None, store)
    assert service.snapshot == {"version": 1, "projects": [], "tasks": [], "synced_at": None}
    store.put("snapshot", [{"not": "a dict"}])
    assert Service(None, store).snapshot["tasks"] == []


def test_snapshot_versioning(store):
    # Pre-versioning snapshots (no "version" key) with a valid shape are kept.
    store.put("snapshot", {"projects": [{"id": "a"}], "tasks": []})
    assert Service(None, store).snapshot["projects"] == [{"id": "a"}]
    # A future version is discarded and re-synced instead of misrendered.
    store.put("snapshot", {"version": 99, "projects": [{"id": "a"}], "tasks": [], "synced_at": "x"})
    assert Service(None, store).snapshot["projects"] == []


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions only")
def test_store_tightens_directory_and_file_permissions(tmp_path):
    directory = tmp_path / "data"
    directory.mkdir()
    directory.chmod(0o755)
    store = Store(directory / "cache.sqlite3")
    try:
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        assert stat.S_IMODE((directory / "cache.sqlite3").stat().st_mode) == 0o600
    finally:
        store.close()


async def test_retry_after_http_date_and_naive_date(api, respx_mock):
    future = formatdate(time.time() + 120, usegmt=True)
    respx_mock.get(API_URL + "project").respond(429, headers={"Retry-After": future})
    with pytest.raises(APIError) as err:
        await api.snapshot()
    assert 100 < err.value.retry_after <= 120
    respx_mock.get(API_URL + "project").respond(
        429, headers={"Retry-After": "Wed, 21 Oct 2015 07:28:00"})
    with pytest.raises(APIError) as err:
        await api.snapshot()
    assert err.value.retry_after == 60  # naive HTTP-date: safe fallback


def test_non_string_due_date_and_bad_task_zone_are_unrecognised():
    for bad in (12345, ["2026-01-01"], {"x": 1}):
        assert day_of({"dueDate": bad}, ZoneInfo("UTC")) is None
    assert day_of({"dueDate": "2026-09-09T00:00:00+0000", "timeZone": "Nope/Nowhere",
                   "isAllDay": True}, ZoneInfo("UTC")) is None


def test_invalid_token_raises_apierror_not_httpx_crash():
    for bad in ("tokén", "token con espacios", "token\nline", ""):
        with pytest.raises(APIError):
            TickTickAPI(bad)


async def test_demo_mutate_unknown_task_is_apierror(store):
    service = Service(None, store, demo=True)
    with pytest.raises(APIError):
        await service.mutate("complete", {"id": "ghost"})
    with pytest.raises(APIError):
        await service.mutate("update", {"id": "ghost"}, {"title": "x"})


def test_store_persists_and_separates_tokens(tmp_path):
    path = tmp_path / "data" / "cache.sqlite3"
    s = Store(path)
    s.put("snapshot", demo_snapshot())
    s.close()
    reopened = Store(path)
    assert len(reopened.get("snapshot")["tasks"]) == 5
    reopened.close()
    assert cache_path("one") != cache_path("two")
    assert "one" not in str(cache_path("one"))

