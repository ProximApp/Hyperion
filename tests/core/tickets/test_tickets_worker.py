# ruff: noqa: SLF001, TRY003

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fakeredis.aioredis import FakeRedis
from fastapi import HTTPException
from redis.exceptions import ResponseError
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.core.groups.groups_type import AccountType
from app.core.mypayment.types_mypayment import RequestType
from app.core.tickets import (
    cruds_tickets,
    endpoints_tickets,
    schemas_tickets,
    utils_tickets,
    worker_tickets,
)
from app.core.tickets.exceptions_tickets import RedisCheckoutConfirmPublishError
from app.core.tickets.redis_event_tool import RedisEventTool
from app.core.tickets.types_tickets import AnswerType, EventRedisKeys, LuaResult
from app.core.tickets.utils_redis_tickets import hold_key
from app.core.tickets.worker_tickets import TicketsWriteBehindWorker


@pytest.fixture(scope="module", autouse=True)
def client():
    return None


async def test_bulk_insert_answers_serializes_all_fields():
    answer = schemas_tickets.AnswerBulkRow(
        id=uuid4(),
        question_id=uuid4(),
        checkout_id=uuid4(),
        answer="answer",
    )
    db = AsyncMock()

    await cruds_tickets.bulk_insert_answers([answer], db)

    statement = db.execute.await_args.args[0]
    compiled = statement.compile()
    assert set(compiled.params.values()) == {
        answer.id,
        answer.question_id,
        answer.checkout_id,
        answer.answer,
    }
    assert "ON CONFLICT (id) DO NOTHING" in str(compiled)


def stream_event():
    payload = schemas_tickets.CheckoutPayload(
        event_id=uuid4(),
        category_id=uuid4(),
        session_id=uuid4(),
        price=100,
        answers=[],
    )
    return (
        "1-0",
        {
            "action": "HOLD",
            "checkout_id": str(uuid4()),
            "user_id": "user",
            "qty": "1",
            "ts": "100",
            "expires_at": "200",
            "payload": payload.model_dump_json(),
        },
    )


async def test_worker_acknowledges_after_persistence():
    worker = TicketsWriteBehindWorker(AsyncMock(), AsyncMock())
    calls = []

    async def persist(events):
        calls.append("commit")

    async def acknowledge(message_ids):
        calls.append("ack")

    worker._persist = persist
    worker._ack = acknowledge
    buffer = [stream_event()]

    assert await worker._flush(buffer)
    assert calls == ["commit", "ack"]
    assert buffer == []


async def test_worker_retains_event_after_database_failure():
    worker = TicketsWriteBehindWorker(AsyncMock(), AsyncMock())
    worker._persist = AsyncMock(
        side_effect=OperationalError("statement", {}, Exception()),
    )
    worker._ack = AsyncMock()
    buffer = [stream_event()]

    assert not await worker._flush(buffer)
    assert len(buffer) == 1
    worker._ack.assert_not_awaited()


async def test_worker_leaves_failed_database_event_pending():
    worker = TicketsWriteBehindWorker(AsyncMock(), AsyncMock())
    worker._persist = AsyncMock(
        side_effect=[SQLAlchemyError("batch"), SQLAlchemyError("event"), None],
    )
    worker._ack = AsyncMock()
    worker._dead_letter = AsyncMock()
    first = stream_event()
    second = ("2-0", stream_event()[1])
    buffer = [first, second]

    assert await worker._flush(buffer)
    assert buffer == []
    worker._ack.assert_awaited_once_with(["2-0"])
    worker._dead_letter.assert_not_awaited()


@pytest.mark.parametrize("group_lost", [False, True])
async def test_worker_recovers_consumer_group(monkeypatch, group_lost):
    worker = TicketsWriteBehindWorker(AsyncMock(), AsyncMock())
    stop_event = asyncio.Event()
    group_calls = 0
    read_calls = 0

    async def ensure_group():
        nonlocal group_calls
        group_calls += 1
        if not group_lost and group_calls == 1:
            raise ConnectionError("Redis unavailable")

    async def read_entries(count, block_ms):
        nonlocal read_calls
        read_calls += 1
        if group_lost and read_calls == 1:
            raise ResponseError("NOGROUP missing consumer group")
        stop_event.set()
        return []

    worker._ensure_group = ensure_group
    worker._claim_stale_entries = AsyncMock(return_value=[])
    worker._read_new_entries = read_entries
    monkeypatch.setattr(worker_tickets.asyncio, "sleep", AsyncMock())

    await worker.run(stop_event)

    assert group_calls == 2


async def test_counter_keeps_deficit_when_quota_is_lowered():
    redis = MagicMock()
    redis.connection_pool.get_encoder.return_value.encode.side_effect = str.encode
    redis.exists = AsyncMock(return_value=False)
    redis.set = AsyncMock()
    tool = RedisEventTool(redis)
    tool._get_redis_pending_stock = AsyncMock(return_value=(12, []))

    await tool._initialize_counter(
        "stock",
        10,
        AsyncMock(return_value=0),
        "stock_event",
    )

    redis.set.assert_awaited_once_with("stock", -2, nx=True)


async def test_sold_out_fallback_keeps_quota_deficit():
    redis = MagicMock()
    redis.connection_pool.get_encoder.return_value.encode.side_effect = str.encode
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock()
    tool = RedisEventTool(redis)

    assert await tool.is_stock_key_sold_out("stock", 10, AsyncMock(return_value=12))
    redis.set.assert_awaited_once_with("stock", -2, nx=True)


async def test_quota_deficit_requires_enough_releases_before_new_reservation():
    redis = cast("Any", FakeRedis())
    tool = RedisEventTool(redis)
    await redis.set("stock", -2)
    checkout_ids = [uuid4() for _ in range(3)]
    for checkout_id in checkout_ids:
        await redis.hset(
            hold_key(checkout_id),
            mapping={
                "status": "pending",
                "user_id": str(checkout_id),
                "qty": "1",
                "expires_at": "100",
                "user_hold_key": f"guard:{checkout_id}",
                "payload": "{}",
                "stock_event": "stock",
            },
        )

    new_checkout = uuid4()
    for index, checkout_id in enumerate(checkout_ids):
        assert await tool.release_hold(checkout_id) == LuaResult.RELEASED
        result = await tool.run_script(
            tool.RESERVE_SCRIPT,
            keys=[
                "stock",
                "category",
                "session",
                "new_guard",
                hold_key(new_checkout),
                EventRedisKeys.EXPIRATIONS_ZSET_KEY,
                EventRedisKeys.STREAM_KEY,
            ],
            args=[
                1,
                "new_user",
                100,
                600,
                str(new_checkout),
                3600,
                "{}",
                "1",
                "0",
                "0",
            ],
        )
        if index < 2:
            assert result == "SOLD_OUT_OR_INSUFFICIENT_STOCK:EVENT"
        else:
            assert result == LuaResult.RESERVED
    await redis.aclose()


@pytest.mark.parametrize("invalid_stock", ["1.5", "01", "9223372036854775808"])
async def test_reservation_rejects_invalid_stock_before_any_write(invalid_stock):
    redis = cast("Any", FakeRedis())
    tool = RedisEventTool(redis)
    checkout_id = uuid4()
    await redis.set("event_stock", "2")
    await redis.set("category_stock", invalid_stock)
    await redis.set("session_stock", "2")

    result = await tool.run_script(
        tool.RESERVE_SCRIPT,
        keys=[
            "event_stock",
            "category_stock",
            "session_stock",
            "guard",
            hold_key(checkout_id),
            EventRedisKeys.EXPIRATIONS_ZSET_KEY,
            EventRedisKeys.STREAM_KEY,
        ],
        args=[1, "user", 100, 600, str(checkout_id), 3600, "{}", "1", "1", "1"],
    )

    assert result == "REDIS_STATE_ERROR:stock_value_CATEGORY"
    assert await redis.get("event_stock") == b"2"
    assert await redis.get("category_stock") == invalid_stock.encode()
    assert await redis.get("session_stock") == b"2"
    assert not await redis.exists(hold_key(checkout_id))
    assert await redis.xlen(EventRedisKeys.STREAM_KEY) == 0
    await redis.aclose()


@pytest.mark.parametrize("quantity", ["0", "-1", "01", "1.5", "9007199254740992"])
async def test_reservation_rejects_invalid_quantity_before_any_write(quantity):
    redis = cast("Any", FakeRedis())
    tool = RedisEventTool(redis)
    checkout_id = uuid4()
    await redis.set("stock", "5")

    result = await tool.run_script(
        tool.RESERVE_SCRIPT,
        keys=[
            "stock",
            "category",
            "session",
            "guard",
            hold_key(checkout_id),
            EventRedisKeys.EXPIRATIONS_ZSET_KEY,
            EventRedisKeys.STREAM_KEY,
        ],
        args=[quantity, "user", 100, 600, str(checkout_id), 3600, "{}", "1", "0", "0"],
    )

    assert result == "REDIS_STATE_ERROR:quantity"
    assert await redis.get("stock") == b"5"
    assert not await redis.exists(hold_key(checkout_id))
    assert await redis.xlen(EventRedisKeys.STREAM_KEY) == 0
    await redis.aclose()


@pytest.mark.parametrize(
    "invalid_stock",
    ["1.5", "01", "9223372036854775808", "9223372036854775807"],
)
async def test_release_rejects_invalid_stock_before_any_write(invalid_stock):
    redis = cast("Any", FakeRedis())
    tool = RedisEventTool(redis)
    checkout_id = uuid4()
    await redis.set("event_stock", "2")
    await redis.set("category_stock", invalid_stock)
    await redis.set("session_stock", "2")
    await redis.hset(
        hold_key(checkout_id),
        mapping={
            "status": "pending",
            "user_id": "user",
            "qty": "1",
            "expires_at": "100",
            "user_hold_key": "guard",
            "payload": "{}",
            "stock_event": "event_stock",
            "stock_category": "category_stock",
            "stock_session": "session_stock",
        },
    )

    assert await tool.release_hold(checkout_id) == "RELEASE_PUBLISH_FAILED"
    assert await redis.get("event_stock") == b"2"
    assert await redis.get("category_stock") == invalid_stock.encode()
    assert await redis.get("session_stock") == b"2"
    assert await redis.hget(hold_key(checkout_id), "status") == b"pending"
    assert await redis.xlen(EventRedisKeys.STREAM_KEY) == 0
    await redis.aclose()


@pytest.mark.parametrize(
    ("stock", "quantity", "expected"),
    [
        ("2", "100", "102"),
        ("-2", "3", "1"),
        ("-9223372036854775808", "1", "-9223372036854775807"),
        ("9223372036854775707", "100", "9223372036854775807"),
        ("9223372036854775708", "100", None),
    ],
)
async def test_release_checks_integer_addition_exactly(stock, quantity, expected):
    redis = cast("Any", FakeRedis())
    tool = RedisEventTool(redis)
    checkout_id = uuid4()
    await redis.set("stock", stock)
    await redis.hset(
        hold_key(checkout_id),
        mapping={
            "status": "pending",
            "user_id": "user",
            "qty": quantity,
            "expires_at": "100",
            "payload": "{}",
            "stock_event": "stock",
        },
    )

    result = await tool.release_hold(checkout_id)

    assert result == (LuaResult.RELEASED if expected else "RELEASE_PUBLISH_FAILED")
    assert await redis.get("stock") == (expected or stock).encode()
    assert await redis.xlen(EventRedisKeys.STREAM_KEY) == (1 if expected else 0)
    await redis.aclose()


@pytest.mark.parametrize("quantity", ["0", "-1", "01", "1.5", "9007199254740992"])
async def test_release_rejects_invalid_quantity_before_any_write(quantity):
    redis = cast("Any", FakeRedis())
    tool = RedisEventTool(redis)
    checkout_id = uuid4()
    await redis.set("stock", "2")
    await redis.hset(
        hold_key(checkout_id),
        mapping={
            "status": "pending",
            "user_id": "user",
            "qty": quantity,
            "expires_at": "100",
            "payload": "{}",
            "stock_event": "stock",
        },
    )

    assert await tool.release_hold(checkout_id) == "RELEASE_PUBLISH_FAILED"
    assert await redis.get("stock") == b"2"
    assert await redis.hget(hold_key(checkout_id), "status") == b"pending"
    assert await redis.xlen(EventRedisKeys.STREAM_KEY) == 0
    await redis.aclose()


async def test_confirm_released_hold_does_not_issue_ticket():
    redis = cast("Any", FakeRedis())
    checkout_id = uuid4()
    await redis.hset(hold_key(checkout_id), mapping={"status": "released"})
    await redis.set("stock", 0)
    tool = RedisEventTool(redis)

    assert await tool.confirm_hold(checkout_id) == LuaResult.HOLD_RELEASED
    assert await redis.hget(hold_key(checkout_id), "status") == b"released"
    assert await redis.get("stock") == b"0"
    assert await redis.xlen(EventRedisKeys.STREAM_KEY) == 0
    await redis.aclose()


@pytest.mark.parametrize("invalid_key", ["expirations", "stream", "guard"])
@pytest.mark.parametrize("expired", [False, True])
async def test_confirmation_rejects_invalid_key_before_mutation(invalid_key, expired):
    redis = cast("Any", FakeRedis())
    checkout_id = uuid4()
    expiration = 1 if expired else int(datetime.now(UTC).timestamp()) + 600
    await redis.hset(
        hold_key(checkout_id),
        mapping={
            "status": "pending",
            "expires_at": str(expiration),
            "user_hold_key": "guard",
            "user_id": "user",
            "qty": "1",
            "payload": "{}",
        },
    )
    await redis.expire(hold_key(checkout_id), 120)
    if invalid_key == "expirations":
        await redis.set(EventRedisKeys.EXPIRATIONS_ZSET_KEY, "wrong type")
    else:
        await redis.zadd(
            EventRedisKeys.EXPIRATIONS_ZSET_KEY,
            {str(checkout_id): expiration},
        )
    if invalid_key == "stream":
        await redis.set(EventRedisKeys.STREAM_KEY, "wrong type")
    if invalid_key == "guard":
        await redis.hset("guard", mapping={"wrong": "type"})
    else:
        await redis.set("guard", str(checkout_id), ex=120)
    tool = RedisEventTool(redis)

    with pytest.raises(RedisCheckoutConfirmPublishError):
        await tool.confirm_hold(checkout_id)

    assert await redis.hget(hold_key(checkout_id), "status") == b"pending"
    assert await redis.ttl(hold_key(checkout_id)) > 0
    if invalid_key != "expirations":
        assert await redis.zscore(EventRedisKeys.EXPIRATIONS_ZSET_KEY, str(checkout_id))
    if invalid_key != "stream":
        assert await redis.xlen(EventRedisKeys.STREAM_KEY) == 0
    await redis.aclose()


@pytest.mark.parametrize("missing_field", ["user_id", "qty", "expires_at", "payload"])
async def test_confirmation_rejects_incomplete_hold_before_mutation(missing_field):
    redis = cast("Any", FakeRedis())
    checkout_id = uuid4()
    fields = {
        "status": "pending",
        "expires_at": str(int(datetime.now(UTC).timestamp()) + 600),
        "user_hold_key": "guard",
        "user_id": "user",
        "qty": "1",
        "payload": "{}",
    }
    del fields[missing_field]
    await redis.hset(hold_key(checkout_id), mapping=fields)
    await redis.expire(hold_key(checkout_id), 120)
    tool = RedisEventTool(redis)

    with pytest.raises(RedisCheckoutConfirmPublishError):
        await tool.confirm_hold(checkout_id)

    assert await redis.hget(hold_key(checkout_id), "status") == b"pending"
    assert await redis.ttl(hold_key(checkout_id)) > 0
    assert await redis.xlen(EventRedisKeys.STREAM_KEY) == 0
    await redis.aclose()


async def test_expired_paid_hold_remains_reserved_for_manual_review():
    redis = cast("Any", FakeRedis())
    checkout_id = uuid4()
    await redis.hset(
        hold_key(checkout_id),
        mapping={
            "status": "pending",
            "expires_at": "1",
            "user_hold_key": "guard",
            "user_id": "user",
            "qty": "1",
            "payload": "{}",
            "stock_event": "stock",
        },
    )
    await redis.expire(hold_key(checkout_id), 60)
    await redis.set("guard", str(checkout_id), ex=60)
    await redis.set("stock", 0)
    await redis.zadd(EventRedisKeys.EXPIRATIONS_ZSET_KEY, {str(checkout_id): 1})
    tool = RedisEventTool(redis)

    assert await tool.confirm_hold(checkout_id) == LuaResult.HOLD_EXPIRED
    assert await tool.confirm_hold(checkout_id) == LuaResult.HOLD_EXPIRED
    assert await tool.release_hold(checkout_id) == LuaResult.NOT_PENDING
    assert await redis.hget(hold_key(checkout_id), "status") == b"payment_review"
    assert await redis.ttl(hold_key(checkout_id)) == -1
    assert await redis.ttl("guard") == -1
    assert (
        await redis.zscore(EventRedisKeys.EXPIRATIONS_ZSET_KEY, str(checkout_id))
        is None
    )
    assert await redis.get("stock") == b"0"
    assert await redis.xlen(EventRedisKeys.STREAM_KEY) == 0
    assert await tool._get_redis_pending_stock("stock", "stock_event") == (
        1,
        [checkout_id],
    )
    await redis.aclose()


async def test_expired_free_hold_can_be_confirmed_while_still_reserved():
    redis = cast("Any", FakeRedis())
    checkout_id = uuid4()
    await redis.hset(
        hold_key(checkout_id),
        mapping={
            "status": "pending",
            "expires_at": "1",
            "user_hold_key": "guard",
            "user_id": "user",
            "qty": "1",
            "payload": "{}",
        },
    )
    await redis.set("guard", str(checkout_id))
    await redis.zadd(EventRedisKeys.EXPIRATIONS_ZSET_KEY, {str(checkout_id): 1})
    tool = RedisEventTool(redis)

    assert (
        await tool.confirm_hold(checkout_id, free_checkout=True) == LuaResult.CONFIRMED
    )
    assert await redis.hget(hold_key(checkout_id), "status") == b"paid"
    assert await redis.xlen(EventRedisKeys.STREAM_KEY) == 1
    await redis.aclose()


@pytest.mark.parametrize(
    "status",
    [LuaResult.HOLD_EXPIRED, LuaResult.HOLD_RELEASED, LuaResult.CONFIRMED_LATE],
)
async def test_callback_records_released_hold_anomaly(monkeypatch, status):
    checkout_id = uuid4()
    db = AsyncMock()
    redis = AsyncMock()
    tool = MagicMock()
    tool.confirm_hold = AsyncMock(return_value=status)
    record = AsyncMock()
    monkeypatch.setattr(utils_tickets, "RedisEventTool", lambda client: tool)
    monkeypatch.setattr(cruds_tickets, "record_payment_anomaly", record)

    await utils_tickets.ticket_mypayment_callback(checkout_id, db, redis)

    record.assert_awaited_once_with(checkout_id, status, db)
    db.commit.assert_not_awaited()


@pytest.mark.parametrize("paid", [False, True])
async def test_callback_missing_hold_does_not_mark_checkout_paid(monkeypatch, paid):
    checkout_id = uuid4()
    db = AsyncMock()
    redis = AsyncMock()
    tool = MagicMock()
    tool.confirm_hold = AsyncMock(return_value=LuaResult.HOLD_NOT_FOUND)
    record = AsyncMock()
    mark_paid = AsyncMock()
    monkeypatch.setattr(utils_tickets, "RedisEventTool", lambda client: tool)
    monkeypatch.setattr(cruds_tickets, "checkout_is_paid", AsyncMock(return_value=paid))
    monkeypatch.setattr(cruds_tickets, "record_payment_anomaly", record)
    monkeypatch.setattr(cruds_tickets, "mark_checkout_as_paid", mark_paid)

    await utils_tickets.ticket_mypayment_callback(checkout_id, db, redis)

    mark_paid.assert_not_awaited()
    assert record.await_count == (0 if paid else 1)


async def test_payment_anomaly_insert_is_idempotent():
    db = AsyncMock()
    checkout_id = uuid4()

    await cruds_tickets.record_payment_anomaly(checkout_id, "HOLD_RELEASED", db)

    statement = db.execute.await_args.args[0]
    compiled = statement.compile()
    assert checkout_id in compiled.params.values()
    assert "ON CONFLICT (checkout_id) DO NOTHING" in str(compiled)
    db.commit.assert_not_awaited()


def checkout_snapshot():
    now = datetime.now(UTC)
    event_id, category_id, session_id = uuid4(), uuid4(), uuid4()
    return schemas_tickets.EventComplete(
        id=event_id,
        name="Event",
        store_id=uuid4(),
        open_datetime=now - timedelta(hours=1),
        close_datetime=now + timedelta(hours=1),
        quota=10,
        disabled=False,
        categories=[
            schemas_tickets.CategoryComplete(
                id=category_id,
                event_id=event_id,
                name="Category",
                price=100,
                quota=10,
                required_membership=None,
                disabled=False,
            ),
        ],
        sessions=[
            schemas_tickets.SessionComplete(
                id=session_id,
                event_id=event_id,
                name="Session",
                start_datetime=now + timedelta(days=1),
                quota=10,
                disabled=False,
            ),
        ],
        questions=[],
    )


def checkout_dependencies(event, refreshed):
    checkout = schemas_tickets.Checkout(
        category_id=event.categories[0].id,
        session_id=event.sessions[0].id,
        answers=[],
        mypayment_request_method=RequestType.TRANSFER_REQUEST,
        mypayment_transfer_redirect_url="https://example.test/return",
    )
    user = SimpleNamespace(
        id="user",
        name="Name",
        firstname="First",
        full_name="First Name",
        email="user@example.test",
        school_id=uuid4(),
        account_type=AccountType.student,
    )
    tool = MagicMock()
    tool.get_event_snapshot = AsyncMock(return_value=event)
    tool.warm_up_event = AsyncMock(return_value=refreshed)
    tool.hold_ttl_for_request.return_value = 1200
    tool.reserve = AsyncMock(
        side_effect=[
            schemas_tickets.ReservationResult(
                status=LuaResult.STOCK_NOT_INITIALIZED,
                dimension="EVENT",
                expires_at=1,
            ),
            schemas_tickets.ReservationResult(
                status=LuaResult.RESERVED,
                dimension=None,
                expires_at=1,
            ),
        ],
    )
    payment = MagicMock()
    payment.request_payment = AsyncMock(
        return_value=SimpleNamespace(end_date=datetime.now(UTC), checkout_url="url"),
    )
    return checkout, user, tool, payment


async def test_checkout_recalculates_price_after_stock_warmup():
    event = checkout_snapshot()
    refreshed = event.model_copy(deep=True)
    refreshed.categories[0].price = 200
    checkout, user, tool, payment = checkout_dependencies(event, refreshed)

    result = await endpoints_tickets.create_checkout(
        event.id,
        checkout,
        user,
        AsyncMock(),
        tool,
        payment,
    )

    assert result.price == 200
    assert payment.request_payment.await_args.kwargs["payment_info"].total == 200
    payload = tool.reserve.await_args_list[1].kwargs["payload_json"]
    assert schemas_tickets.CheckoutPayload.model_validate_json(payload).price == 200


@pytest.mark.parametrize("change", ["disabled", "removed"])
async def test_checkout_revalidates_category_after_stock_warmup(change):
    event = checkout_snapshot()
    refreshed = event.model_copy(deep=True)
    if change == "disabled":
        refreshed.categories[0].disabled = True
    else:
        refreshed.categories.clear()
    checkout, user, tool, payment = checkout_dependencies(event, refreshed)

    with pytest.raises(HTTPException) as exc:
        await endpoints_tickets.create_checkout(
            event.id,
            checkout,
            user,
            AsyncMock(),
            tool,
            payment,
        )

    assert exc.value.status_code == (400 if change == "disabled" else 404)
    assert tool.reserve.await_count == 1
    payment.request_payment.assert_not_awaited()


@pytest.mark.parametrize(
    ("change", "status_code"),
    [
        ("event_disabled", 400),
        ("event_closed", 400),
        ("event_removed", 404),
        ("session_disabled", 400),
        ("session_removed", 404),
        ("required_question", 400),
        ("required_membership", 400),
    ],
)
async def test_checkout_revalidates_refreshed_snapshot(
    monkeypatch,
    change,
    status_code,
):
    event = checkout_snapshot()
    refreshed = event.model_copy(deep=True)
    if change == "event_disabled":
        refreshed.disabled = True
    elif change == "event_closed":
        refreshed.close_datetime = datetime.now(UTC) - timedelta(seconds=1)
    elif change == "event_removed":
        refreshed = None
    elif change == "session_disabled":
        refreshed.sessions[0].disabled = True
    elif change == "session_removed":
        refreshed.sessions.clear()
    elif change == "required_question":
        refreshed.questions.append(
            schemas_tickets.Question(
                id=uuid4(),
                event_id=event.id,
                question="Required",
                answer_type=AnswerType.TEXT,
                price=None,
                required=True,
                disabled=False,
            ),
        )
    elif change == "required_membership":
        refreshed.categories[0].required_membership = uuid4()
        monkeypatch.setattr(
            utils_tickets,
            "user_has_required_membership",
            AsyncMock(return_value=False),
        )
    checkout, user, tool, payment = checkout_dependencies(event, refreshed)

    with pytest.raises(HTTPException) as exc:
        await endpoints_tickets.create_checkout(
            event.id,
            checkout,
            user,
            AsyncMock(),
            tool,
            payment,
        )

    assert exc.value.status_code == status_code
    assert tool.reserve.await_count == 1
    payment.request_payment.assert_not_awaited()


async def test_checkout_returns_503_if_stock_remains_uninitialized():
    event = checkout_snapshot()
    checkout, user, tool, payment = checkout_dependencies(event, event)
    tool.reserve = AsyncMock(
        return_value=schemas_tickets.ReservationResult(
            status=LuaResult.STOCK_NOT_INITIALIZED,
            dimension="EVENT",
            expires_at=1,
        ),
    )

    with pytest.raises(HTTPException) as exc:
        await endpoints_tickets.create_checkout(
            event.id,
            checkout,
            user,
            AsyncMock(),
            tool,
            payment,
        )

    assert exc.value.status_code == 503
    assert tool.reserve.await_count == 2
    payment.request_payment.assert_not_awaited()
