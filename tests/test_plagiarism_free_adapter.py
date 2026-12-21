"""Tests de l'adaptateur Plagiarism.Free : aperçu, confirmation, relecture, délai, échec."""
from __future__ import annotations

import asyncio

import pytest

from detector_api.domain.errors import CheckPendingError, PaidCheckRefusedError, UpstreamToolError
from detector_api.infrastructure.adapters import PlagiarismFreeAdapter
from tests.conftest import FREE_PREVIEW, PAID_PREVIEW, check_tool
from tests.fakes import FakeConnection

QUEUED = {"check_id": "c1", "status": "queued", "credits_charged": 0}


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


def adapter_with(handlers, *, max_wait=60.0, allow_credits=False):
    connection = FakeConnection("plagiarism-free", handlers)
    asyncio.run(connection.start())
    clock = FakeClock()
    adapter = PlagiarismFreeAdapter(
        connection,
        poll_interval=3.0,
        max_wait=max_wait,
        allow_credits=allow_credits,
        sleep=clock.sleep,
        clock=clock,
    )
    return adapter, connection, clock


def test_previews_confirms_then_polls_until_done():
    states = iter(
        [
            {"check_id": "c1", "status": "running"},
            {"check_id": "c1", "status": "done", "similarity_pct": 12},
        ]
    )
    adapter, connection, clock = adapter_with(
        {"check_plagiarism": check_tool(FREE_PREVIEW, QUEUED), "get_check": lambda _: next(states)}
    )

    report = asyncio.run(adapter.check("un texte"))

    assert report == {"check_id": "c1", "status": "done", "similarity_pct": 12}
    assert connection.calls == [
        ("check_plagiarism", {"text": "un texte"}),
        ("check_plagiarism", {"text": "un texte", "confirm": True}),
        ("get_check", {"check_id": "c1"}),
        ("get_check", {"check_id": "c1"}),
    ]
    assert clock.now == 6.0


def test_paid_check_is_never_confirmed_by_default():
    adapter, connection, _ = adapter_with({"check_plagiarism": check_tool(PAID_PREVIEW, QUEUED)})

    with pytest.raises(PaidCheckRefusedError, match="plus aucune vérification gratuite") as error:
        asyncio.run(adapter.check("un texte"))

    assert error.value.to_dict()["upstream"] == PAID_PREVIEW
    assert connection.calls == [("check_plagiarism", {"text": "un texte"})]


def test_paid_check_runs_when_credits_are_allowed():
    adapter, connection, _ = adapter_with(
        {"check_plagiarism": check_tool(PAID_PREVIEW, {"check_id": "c1", "status": "done"})},
        allow_credits=True,
    )

    assert asyncio.run(adapter.check("un texte"))["status"] == "done"
    assert connection.calls[-1] == ("check_plagiarism", {"text": "un texte", "confirm": True})


def test_unknown_cost_is_confirmed_only_while_free_checks_remain():
    unknown_cost = {"confirmation_required": True, "free_checks_left_today": 0}
    adapter, _, _ = adapter_with({"check_plagiarism": check_tool(unknown_cost, QUEUED)})

    with pytest.raises(PaidCheckRefusedError):
        asyncio.run(adapter.check("un texte"))


def test_result_already_final_is_returned_without_polling():
    adapter, connection, _ = adapter_with(
        {"check_plagiarism": check_tool(FREE_PREVIEW, {"check_id": "c1", "status": "done"})}
    )

    asyncio.run(adapter.check("un texte"))

    assert [tool for tool, _ in connection.calls] == ["check_plagiarism", "check_plagiarism"]


def test_gives_back_the_check_id_when_waiting_too_long():
    adapter, _, _ = adapter_with(
        {
            "check_plagiarism": check_tool(FREE_PREVIEW, {"check_id": "c9", "status": "queued"}),
            "get_check": {"check_id": "c9", "status": "running"},
        },
        max_wait=10.0,
    )

    with pytest.raises(CheckPendingError) as error:
        asyncio.run(adapter.check("un texte"))

    assert error.value.check_id == "c9"
    assert error.value.to_dict()["check_id"] == "c9"


def test_failed_check_raises_a_tool_error():
    adapter, _, _ = adapter_with(
        {
            "check_plagiarism": check_tool(FREE_PREVIEW, QUEUED),
            "get_check": {"check_id": "c1", "status": "failed", "error": "Page introuvable"},
        }
    )

    with pytest.raises(UpstreamToolError, match="Page introuvable"):
        asyncio.run(adapter.check("un texte"))


def test_preview_and_account():
    adapter, connection, _ = adapter_with(
        {"check_plagiarism": check_tool(FREE_PREVIEW, QUEUED), "get_account": {"plan": "free"}}
    )

    assert asyncio.run(adapter.preview("un texte")) == FREE_PREVIEW
    assert asyncio.run(adapter.get_account()) == {"plan": "free"}
    assert connection.calls == [("check_plagiarism", {"text": "un texte"}), ("get_account", {})]
