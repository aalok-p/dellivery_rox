import importlib.util
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

def has_module(name):
    return importlib.util.find_spec(name) is not None

def stub_module(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module

class StubFunc:
    def __getattr__(self, name):
        return lambda *args, **kwargs: None

def install_stubs():
    if not has_module("pydantic"):
        class SecretStr:
            def __init__(self, value=""):
                self.value = value

            def get_secret_value(self):
                return self.value

        stub_module("pydantic", SecretStr=SecretStr)

    if not has_module("pydantic_settings"):
        class BaseSettings:
            pass

        def SettingsConfigDict(**kwargs):
            return kwargs
        stub_module(
            "pydantic_settings",
            BaseSettings=BaseSettings,
            SettingsConfigDict=SettingsConfigDict,
        )
    if not has_module("httpx"):
        class HTTPError(Exception):
            pass

        class Response:
            pass

        class AsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def aclose(self):
                pass
        stub_module(
            "httpx",
            AsyncClient=AsyncClient,
            Response=Response,
            HTTPError=HTTPError,
        )

    if not has_module("sqlalchemy"):
        class DeclarativeBase:
            pass

        class Mapped:
            def __class_getitem__(cls, item):
                return item

        def mapped_column(*args, **kwargs):
            return None

        def text(value):
            return value

        def select(*args, **kwargs):
            return None

        class ColumnType:
            def __init__(self, *args, **kwargs):
                pass
        stub_module(
            "sqlalchemy",
            BigInteger=ColumnType,
            Boolean=ColumnType,
            DateTime=ColumnType,
            Integer=ColumnType,
            String=ColumnType,
            text=text,
            func=StubFunc(),
            select=select,
        )
        stub_module("sqlalchemy.orm", DeclarativeBase=DeclarativeBase, Mapped=Mapped, mapped_column=mapped_column)
        stub_module("sqlalchemy.dialects")
        stub_module(
            "sqlalchemy.dialects.postgresql",
            JSONB=ColumnType,
            UUID=ColumnType,
            insert=lambda *args, **kwargs: None,
        )
        stub_module("sqlalchemy.ext")
        stub_module(
            "sqlalchemy.ext.asyncio",
            AsyncSession=object,
            AsyncEngine=object,
            async_sessionmaker=lambda *args, **kwargs: None,
            create_async_engine=lambda *args, **kwargs: None,
        )
install_stubs()

from app import outbox, writer 
from app.tms import TmsError  # noqa: E402

class FakeSession:
    def __init__(self):
        self.commits = 0
        self.flushes = 0

    async def execute(self, statement):
        return None

    async def flush(self):
        self.flushes += 1

    async def commit(self):
        self.commits += 1

class FakeTms:
    def __init__(self):
        self.calls = []
        self.errors = {}
        self.shipment = {}

    async def record(self, name, awb, kwargs):
        self.calls.append((name, awb, kwargs))
        error = self.errors.get(name)
        if error:
            raise error
        if name == "get_shipment":
            return self.shipment
        return {"ok": True}

    async def get_shipment(self, awb):
        return await self.record("get_shipment", awb, {})

    async def schedule_reattempt(self, awb, **kwargs):
        return await self.record("schedule_reattempt", awb, kwargs)

    async def update_address(self, awb, **kwargs):
        return await self.record("update_address", awb, kwargs)

    async def set_prepaid(self, awb, **kwargs):
        return await self.record("set_prepaid", awb, kwargs)

    async def mark_rto(self, awb, **kwargs):
        return await self.record("mark_rto", awb, kwargs)

    async def opt_out(self, awb, **kwargs):
        return await self.record("opt_out", awb, kwargs)

def make_intent(
    action="reattempt",
    payload=None,
    status="pending",
    attempts=0,
    updated_at=None):
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        id="intent-1",
        awb="AWB1",
        action=action,
        payload=payload if payload is not None else {"date": "2026-12-28", "slot": "evening"},
        idempotency_key="dellivery-key",
        status=status,
        attempts=attempts,
        last_error=None,
        tms_response=None,
        updated_at=updated_at or now,
        created_at=now,
    )

class WriteFaultTests(unittest.IsolatedAsyncioTestCase):
    async def test_tms_failure_marks_failed_without_double_commit(self):
        session = FakeSession()
        intent = make_intent()
        tms = FakeTms()
        tms.errors["schedule_reattempt"] = TmsError("TMS server error", 500)
        with patch("app.writer.get_tms_client", return_value=tms):
            outcome = await writer.execute_intent(session, intent)
        self.assertEqual(outcome.status, "failed")
        self.assertIn("TMS server error", outcome.error)
        self.assertEqual(intent.status, "failed")
        self.assertEqual(intent.attempts, 1)
        self.assertEqual(session.commits, 1)

    async def test_retry_reuses_idempotency_key(self):
        session = FakeSession()
        intent = make_intent(status="failed", attempts=1)
        tms = FakeTms()
        with patch("app.writer.get_tms_client", return_value=tms):
            outcome = await writer.execute_intent(session, intent)
        self.assertEqual(outcome.status, "confirmed")
        self.assertEqual(intent.status, "confirmed")
        self.assertEqual(intent.attempts, 2)
        self.assertEqual(tms.calls[0][2]["idempotency_key"], "dellivery-key")

    async def test_confirmed_intent_is_not_redispatched(self):
        session = FakeSession()
        intent = make_intent(status="confirmed", attempts=2)
        intent.tms_response = {"scheduled": True}
        with patch("app.writer.get_tms_client", side_effect=AssertionError("TMS should not be called")):
            outcome = await writer.execute_intent(session, intent)
        self.assertEqual(outcome.status, "confirmed")
        self.assertEqual(outcome.response, {"scheduled": True})
        self.assertEqual(session.commits, 0)

    async def test_unserviceable_pincode_blocks_address_write(self):
        session = FakeSession()
        intent = make_intent(
            action="address",
            payload={"line1": "Flat 1", "landmark": "Park", "city": "Pune", "pincode": "999999"},
        )
        tms = FakeTms()
        with patch("app.writer.get_tms_client", return_value=tms), patch(
            "app.writer.check_pincode", AsyncMock(return_value=SimpleNamespace(ok=False))
        ):
            outcome = await writer.execute_intent(session, intent)
        self.assertEqual(outcome.status, "failed")
        self.assertIn("not serviceable", outcome.error or "")
        self.assertEqual(tms.calls, [])
        self.assertEqual(intent.status, "failed")
        self.assertEqual(session.commits, 1)

    async def test_serviceable_address_writes_with_key(self):
        session = FakeSession()
        intent = make_intent(
            action="address",
            payload={"line1": "Flat 1", "landmark": "Park", "city": "Pune", "pincode": "411001"},
        )
        tms = FakeTms()
        with patch("app.writer.get_tms_client", return_value=tms), patch(
            "app.writer.check_pincode", AsyncMock(return_value=SimpleNamespace(ok=True))
        ):
            outcome = await writer.execute_intent(session, intent)
        self.assertEqual(outcome.status, "confirmed")
        name, awb, kwargs = tms.calls[0]
        self.assertEqual((name, awb), ("update_address", "AWB1"))
        self.assertEqual(kwargs["pincode"], "411001")
        self.assertEqual(kwargs["idempotency_key"], "dellivery-key")

    async def test_prepaid_rto_and_optout_dispatch(self):
        for action, tms_name, payload, expected in (
            ("prepaid", "set_prepaid", {}, None),
            ("rto", "mark_rto", {}, "customer_refused"),
            ("rto", "mark_rto", {"reason": "damaged"}, "damaged"),
            ("opt_out", "opt_out", {}, None),
        ):
            with self.subTest(action=action, reason=payload.get("reason")):
                session = FakeSession()
                intent = make_intent(action=action, payload=payload)
                tms = FakeTms()
                with patch("app.writer.get_tms_client", return_value=tms):
                    outcome = await writer.execute_intent(session, intent)
                self.assertEqual(outcome.status, "confirmed")
                name, awb, kwargs = tms.calls[0]
                self.assertEqual(name, tms_name)
                self.assertEqual(kwargs["idempotency_key"], "dellivery-key")
                if expected is not None:
                    self.assertEqual(kwargs["reason"], expected)

    async def test_reconcile_marks_reconciled_when_action_landed(self):
        session = FakeSession()
        intent = make_intent(status="sending", attempts=1)
        tms = FakeTms()
        tms.shipment = {"reattempt": {"date": "2026-12-28", "slot": "evening"}}
        with patch("app.writer.get_tms_client", return_value=tms):
            outcome = await writer.reconcile_intent(session, intent)
        self.assertEqual(outcome.status, "reconciled")
        self.assertEqual(intent.status, "reconciled")
        self.assertEqual(intent.tms_response, tms.shipment)
        self.assertEqual(session.commits, 1)

    async def test_reconcile_marks_failed_when_not_landed(self):
        session = FakeSession()
        intent = make_intent(status="sending", attempts=1)
        tms = FakeTms()
        tms.shipment = {"reattempt": {"date": "2026-12-29", "slot": "morning"}}
        with patch("app.writer.get_tms_client", return_value=tms):
            outcome = await writer.reconcile_intent(session, intent)
        self.assertEqual(outcome.status, "failed")
        self.assertEqual(intent.status, "failed")
        self.assertEqual(intent.last_error, "not found in TMS; will retry")
        self.assertEqual(intent.attempts, 1)

    def test_action_landed_covers_all_actions(self):
        self.assertTrue(
            writer.action_landed(
                make_intent("address", {"line1": "A", "landmark": "B", "city": "C", "pincode": "411001"}),
                {"address": {"line1": "A", "landmark": "B", "city": "C", "pincode": "411001"}},
            )
        )
        self.assertFalse(
            writer.action_landed(
                make_intent("address", {"line1": "A", "landmark": "B", "city": "C", "pincode": "411001"}),
                {"address": {"line1": "X", "landmark": "B", "city": "C", "pincode": "411001"}},
            )
        )
        self.assertTrue(writer.action_landed(make_intent("prepaid", {}), {"payment_mode": "PREPAID"}))
        self.assertTrue(writer.action_landed(make_intent("rto", {}), {"status": "RTO_INITIATED"}))
        self.assertTrue(writer.action_landed(make_intent("opt_out", {}), {"opt_out": True}))

    def test_retry_backoff_and_due_windows(self):
        now = datetime.now(timezone.utc)
        self.assertEqual(outbox.retry_delay(1), 5.0)
        self.assertEqual(outbox.retry_delay(2), 10.0)
        self.assertEqual(outbox.retry_delay(3), 20.0)
        self.assertEqual(outbox.retry_delay(10), 300.0)
        self.assertTrue(outbox.is_due(make_intent(status="pending", attempts=0), now))
        self.assertFalse(
            outbox.is_due(
                make_intent(status="failed", attempts=1, updated_at=now - timedelta(seconds=1)),
                now,
            )
        )
        self.assertTrue(
            outbox.is_due(
                make_intent(status="failed", attempts=1, updated_at=now - timedelta(seconds=6)),
                now,
            )
        )
        self.assertFalse(
            outbox.is_due(
                make_intent(
                    status="failed",
                    attempts=outbox.MAX_ATTEMPTS,
                    updated_at=now - timedelta(days=1),
                ),
                now,
            )
        )
        self.assertTrue(
            outbox.is_due(
                make_intent(status="sending", attempts=1, updated_at=now - timedelta(seconds=61)),
                now,
            )
        )
        self.assertFalse(
            outbox.is_due(
                make_intent(status="sending", attempts=1, updated_at=now - timedelta(seconds=5)),
                now,
            )
        )

    async def test_run_due_routes_sending_to_reconcile(self):
        pending = make_intent(status="pending")
        stale = make_intent(status="sending", attempts=1)
        session = FakeSession()
        execute = AsyncMock(return_value="executed")
        reconcile = AsyncMock(return_value="reconciled")
        with patch("app.writer.list_due", AsyncMock(return_value=[pending, stale])), patch(
            "app.writer.execute_intent", execute
        ), patch("app.writer.reconcile_intent", reconcile):
            outcomes = await writer.run_due(session, limit=5)
        self.assertEqual(outcomes, ["executed", "reconciled"])
        execute.assert_awaited_once_with(session, pending)
        reconcile.assert_awaited_once_with(session, stale)


if __name__ == "__main__":
    unittest.main()
