"""Checks on the sender's money limit and record keeping. No network and no trip data."""

import json
import threading

from fixreferee.collect import LIMIT_USD, STAGE, STAGE_LIMIT_USD, Budget, Queue, jobs, send

PRICE = (4e-6, 20e-6)


def test_this_stage_is_20_first_tries_on_the_held_out_changes(tmp_path):
    cut = {"status": 200, "finish_reason": "length", "text": "", "max_tokens": 32_000}
    paused = Queue([], [cut | {"model": "google/gemini-4-neon"}] * 2).paused()
    stage = [j for j in jobs(tmp_path) if j[2].stem in STAGE and j[3] == 1 and j[1] not in paused]
    assert len(stage) == 20
    assert STAGE_LIMIT_USD == 3.00
    assert {j[2].stem for j in stage} == {"C09", "C10", "C11", "C12"}


def test_a_model_is_paused_after_two_incomplete_replies(tmp_path):
    cut = {"status": 200, "finish_reason": "length", "text": ""}
    a = cut | {"model": "google/gemini-4-neon", "max_tokens": 32_000}
    old = a | {"max_tokens": 16_000}
    assert Queue([], [a, old]).paused() == []
    q = Queue(jobs(tmp_path), [a, a])
    assert q.paused() == ["google/gemini-4-neon"]
    first, second = q.take(), q.take()
    assert first and second
    assert first[1] != second[1]
    assert "google/gemini-4-neon" not in {first[1], second[1]}


def test_approved_run_is_144_requests_with_first_tries_first(tmp_path):
    todo = jobs(tmp_path)
    assert LIMIT_USD == 23.50
    assert len(todo) == 144
    assert [j[3] for j in todo] == [1] * 72 + [2] * 72


def test_money_set_aside_counts_against_the_limit():
    b = Budget(1.0)
    assert b.hold(0.6)
    assert not b.hold(0.6)
    b.settle(0.6, 0.1)
    assert b.hold(0.6)


def test_nothing_is_sent_past_the_limit(tmp_path):
    calls = []
    stop = threading.Event()
    result = send(jobs(tmp_path)[0], PRICE, Budget(0.01), stop, lambda b: calls.append(b))
    assert result == "not sent: spending limit"
    assert calls == []
    assert stop.is_set()


def test_unknown_outcome_is_kept_charged_in_full_and_not_resent(tmp_path):
    job, budget = jobs(tmp_path)[0], Budget(1.0)
    send(job, PRICE, budget, threading.Event(), lambda b: (0, {"error": "timed out"}))
    record = json.loads(job[0].read_text(encoding="utf-8"))
    assert record["cost_usd"] == budget.spent > 0
    assert not record["cost_is_reported"]
    assert job not in jobs(tmp_path)


def test_refused_key_costs_nothing_and_stops_the_run(tmp_path):
    job, budget, stop = jobs(tmp_path)[0], Budget(1.0), threading.Event()
    send(job, PRICE, budget, stop, lambda b: (401, {"error": "no"}))
    assert budget.spent == 0
    assert stop.is_set()
    assert job in jobs(tmp_path)


def test_reported_cost_is_used_and_the_prompt_is_unchanged(tmp_path):
    job, budget, sent = jobs(tmp_path)[0], Budget(1.0), []

    def post(body):
        sent.append(body)
        meta = {"gateway": {"cost": "0.02", "gatewayCost": "0.021"}}
        message = {"content": "{}", "provider_metadata": meta}
        return 200, {"choices": [{"finish_reason": "stop", "message": message}]}

    assert send(job, PRICE, budget, threading.Event(), post) == "saved"
    assert abs(budget.spent - 0.021) < 1e-9
    assert sent[0]["messages"][0]["content"] == job[2].read_text(encoding="utf-8")
    assert sent[0]["max_tokens"] == 32_000
