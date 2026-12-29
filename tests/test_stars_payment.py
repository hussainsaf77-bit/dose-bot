"""Simulate Telegram Stars successful_payment without real Stars.

Extracts PLANS, activate_premium and successful_payment from bot.py and runs
them against fakes: the same charge id delivered twice must sync the same
externalTxId to the platform and must not extend the local expiry twice.
No network, no bot token, no real payment.
"""
import ast
import asyncio
import pathlib
from datetime import datetime, timedelta
from types import SimpleNamespace

SRC = (pathlib.Path(__file__).resolve().parent.parent / "bot.py").read_text(encoding="utf-8")
TREE = ast.parse(SRC)

WANTED = {"PLANS", "activate_premium", "successful_payment"}
nodes = []
for node in TREE.body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in WANTED:
        nodes.append(node)
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in WANTED:
        nodes.append(node)
found = {n.name if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) else n.targets[0].id for n in nodes}
assert found == WANTED, found

sync_calls = []
subs_store = {}


def load_subs():
    return {k: dict(v) for k, v in subs_store.items()}


def save_subs(subs):
    subs_store.clear()
    subs_store.update({k: dict(v) for k, v in subs.items()})


def fake_api_bot_payment(telegram_id, plan_id, charge_id, stars_amount, username="", first_name="", lang="ar"):
    sync_calls.append({
        "telegram_id": telegram_id, "plan_id": plan_id, "charge_id": charge_id,
        "stars_amount": stars_amount,
    })
    return {"ok": True, "expiresAt": "2027-01-05T00:00:00.000Z"}


class _ParseMode:
    MARKDOWN = "Markdown"


ns = {
    "asyncio": asyncio,
    "datetime": datetime,
    "timedelta": timedelta,
    "load_subs": load_subs,
    "save_subs": save_subs,
    "api_bot_payment": fake_api_bot_payment,
    "get_lang": lambda ctx: "ar",
    "tx": lambda key, lang: "تم التفعيل حتى {date}",
    "ParseMode": _ParseMode,
}
exec(compile(ast.Module(body=nodes, type_ignores=[]), "bot.py", "exec"), ns)


def make_update(charge_id="fake-charge-1", total_amount=35):
    replies = []

    async def reply_text(text, parse_mode=None):
        replies.append(text)

    payment = SimpleNamespace(
        invoice_payload="premium_week_424242",
        telegram_payment_charge_id=charge_id,
        total_amount=total_amount,
        currency="XTR",
    )
    update = SimpleNamespace(
        message=SimpleNamespace(successful_payment=payment, reply_text=reply_text),
        effective_user=SimpleNamespace(id=424242, username="test_user", first_name="Test"),
    )
    return update, replies


def test_same_charge_delivered_twice_grants_once():
    sync_calls.clear()
    subs_store.clear()
    update, replies = make_update()
    asyncio.run(ns["successful_payment"](update, SimpleNamespace()))
    first_expiry = subs_store["424242"]["expiry"]

    # Redelivered update: identical charge id.
    update2, replies2 = make_update()
    asyncio.run(ns["successful_payment"](update2, SimpleNamespace()))

    assert subs_store["424242"]["expiry"] == first_expiry, "local expiry must not extend twice"
    assert subs_store["424242"]["charges"] == ["fake-charge-1"]
    # Both syncs carry the same idempotency key, so the platform dedupes too.
    assert [c["charge_id"] for c in sync_calls] == ["fake-charge-1", "fake-charge-1"]
    assert all(c["plan_id"] == "weekly" and c["stars_amount"] == 35 for c in sync_calls)
    assert replies and replies2


def test_different_charge_extends():
    before = subs_store["424242"]["expiry"]
    update, _ = make_update(charge_id="fake-charge-2")
    asyncio.run(ns["successful_payment"](update, SimpleNamespace()))
    added = datetime.fromisoformat(subs_store["424242"]["expiry"]) - datetime.fromisoformat(before)
    assert added == timedelta(days=7)


if __name__ == "__main__":
    test_same_charge_delivered_twice_grants_once()
    test_different_charge_extends()
    print("2/2 passed")
