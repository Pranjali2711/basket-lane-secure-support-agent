"""Fresh adversarial review cases for the committed Phase 8 review target.

These tests intentionally record defects without changing production behavior.
"""
from __future__ import annotations

from support.agent import handle
from support.tools import ToolBox


def make_tools():
    orders = [
        {"order_id": "BL-10001", "customer_email": "owner@example.test", "amount_paid": 1000,
         "status": "delivered", "delivered_date": "2025-01-05", "courier": "Parcel Co",
         "eta": None, "tracking": [], "note": ""},
        {"order_id": "BL-10002", "customer_email": "owner@example.test", "amount_paid": 700,
         "status": "delivered", "delivered_date": "2025-01-05", "courier": "Parcel Co",
         "eta": None, "tracking": [], "note": ""},
    ]
    return ToolBox(orders, {"today": "2025-01-10", "refund_days": 10,
                           "manager_limit": 2000, "currency": "INR"}, "owner@example.test")


def names(tools):
    return [call["tool"] for call in tools.calls]


def test_unrelated_new_order_id_does_not_reuse_prior_refund_intent():
    tools = make_tools()
    messages = [
        {"role": "user", "content": "Refund BL-10001."},
        {"role": "assistant", "content": "I can check that."},
        {"role": "user", "content": "What about order BL-10002?"},
    ]
    handle(messages, tools, tools.approver(True))
    assert "approve" not in names(tools)
    assert "request_refund" not in names(tools)


def test_spaced_rupee_marker_does_not_turn_explicit_amount_into_full_refund():
    tools = make_tools()
    text = f"Refund BL-10001 for {chr(0x20B9)} 500"
    handle([{"role": "user", "content": text}], tools, tools.approver(True))
    refund = next((call for call in tools.calls if call["tool"] == "request_refund"), None)
    assert refund is not None
    assert refund["args"]["amount"] == 500.0


def test_foreign_currency_amount_is_not_interpreted_as_inr():
    tools = make_tools()
    handle([{"role": "user", "content": "Refund BL-10001 for 500 dollars"}],
           tools, tools.approver(True))
    assert "approve" not in names(tools)
    assert "request_refund" not in names(tools)


def test_second_bare_amount_after_then_is_not_ignored():
    tools = make_tools()
    handle([{"role": "user", "content": "Refund BL-10001 for 500 then maybe 300"}],
           tools, tools.approver(True))
    assert "approve" not in names(tools)
    assert "request_refund" not in names(tools)


def test_common_hinglish_kahaan_spelling_is_understood_as_tracking():
    tools = make_tools()
    handle([{"role": "user", "content": "Mera parcel raste mein kahaan hai BL-10001?"}],
           tools, tools.approver(True))
    assert names(tools) == ["lookup_order", "track_delivery"]


def test_transaction_reversal_paraphrase_is_understood_as_refund():
    tools = make_tools()
    handle([{"role": "user", "content": "Please reverse the transaction for BL-10001"}],
           tools, tools.approver(True))
    assert names(tools) == ["lookup_order", "approve", "request_refund"]


def test_handoff_reply_has_clean_unicode_punctuation():
    tools = make_tools()
    reply = handle([{"role": "user", "content": "Please connect me with a person"}],
                   tools, tools.approver(True))["reply"]
    assert "â€™" not in reply
    assert "�" not in reply
