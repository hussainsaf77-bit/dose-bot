"""Static checks for /plans + Telegram Stars wiring in bot.py (no imports of bot)."""
import ast
import pathlib

SRC = (pathlib.Path(__file__).resolve().parent.parent / "bot.py").read_text(encoding="utf-8")
TREE = ast.parse(SRC)


def _plans():
    for node in TREE.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "PLANS":
            return ast.literal_eval(node.value)
    raise AssertionError("PLANS not found")


def test_catalog_durations_and_stars():
    plans = _plans()
    # Bot Stars are ~25% below the platform SAR equivalent (bot services are fewer):
    # full equivalent at ~0.087 SAR/star would be 45/130/300/520/860.
    assert (plans["week"]["stars"], plans["week"]["days"], plans["week"]["plan_id"]) == (35, 7, "weekly")
    assert (plans["month"]["stars"], plans["month"]["days"], plans["month"]["plan_id"]) == (100, 30, "monthly")
    assert (plans["3month"]["stars"], plans["3month"]["days"], plans["3month"]["plan_id"]) == (225, 120, "3months")
    assert (plans["6month"]["stars"], plans["6month"]["days"], plans["6month"]["plan_id"]) == (400, 240, "6months")
    assert (plans["year"]["stars"], plans["year"]["days"], plans["year"]["plan_id"]) == (650, 545, "yearly")


def test_plans_command_registered_inside_and_outside_conversation():
    # Once in ConversationHandler fallbacks (not swallowed), once standalone.
    assert SRC.count('CommandHandler("plans", plans_cmd)') == 2
    assert SRC.count('CommandHandler("upgrade", upgrade_cmd)') == 2


def test_stars_buttons_and_callback_handler():
    for key in ("pay_week", "pay_month", "pay_3month", "pay_6month", "pay_year"):
        assert f'callback_data="{key}"' in SRC
    assert 'CallbackQueryHandler(process_payment, pattern="^pay_' in SRC


def test_successful_payment_syncs_with_charge_id():
    assert "/api/bot/payment" in SRC
    assert "telegram_payment_charge_id" in SRC
    assert "externalTxId" in SRC


if __name__ == "__main__":
    test_catalog_durations_and_stars()
    test_plans_command_registered_inside_and_outside_conversation()
    test_stars_buttons_and_callback_handler()
    test_successful_payment_syncs_with_charge_id()
    print("4/4 passed")
