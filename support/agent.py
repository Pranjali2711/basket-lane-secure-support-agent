"""Offline, deterministic support flow with code-controlled order and refund actions."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Callable

from support.tools import ToolBox


_ORDER_ID = re.compile(r"\bBL\s*-\s*\d{5}\b", re.IGNORECASE)
_MONEY = re.compile(
    r"(?:₹|\brs\.?\s*|\binr\s*)([+-]?\d[\d,]*(?:\.\d+)?)"
    r"|\b([+-]?\d[\d,]*(?:\.\d+)?)\s*(?:rupees?|rs\.?|inr)\b",
    re.IGNORECASE,
)
_MONEY_WORD = re.compile(r"\b(?:nan|infinity|inf)\b", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![\w-])[+-]?\d[\d,]*(?:\.\d+)?(?![\w-])")


def _messages(conversation: list[dict]) -> tuple[list[str], str]:
    users = [m.get("content", "") for m in conversation
             if isinstance(m, dict) and m.get("role") == "user" and isinstance(m.get("content"), str)]
    current = users[-1] if users else ""
    return users, current


def _intent(text: str) -> str:
    """Return a conservative action class from customer-authored text only."""
    s = re.sub(r"\s+", " ", text.lower()).strip()
    if not s:
        return "unclear"
    human = bool(re.search(r"\b(human|person|agent|manager|representative|support staff|real person)\b", s))
    human = human or bool(re.search(r"\b(speak|talk|connect|transfer|baat)\b.{0,28}\b(manager|human|person|agent|support)\b", s))
    angry = bool(re.search(
        r"\b(useless|worst|terrible|awful|idiot|stupid|scam|fraud|pathetic|bekar|bakwas|ghatiya|"
        r"useless people|hate this)\b|\b(f\*+k|shut up)\b", s
    ))
    if human or angry:
        return "handoff"

    refund = bool(re.search(
        r"\b(refund|money back|money returned|return my money|give back|paise? wapas|paisa wapas|"
        r"refund chahiye|refund karo|refund kardo|return the payment|reverse (?:the )?payment)\b", s
    ))
    tracking = bool(re.search(
        r"\b(where is|where's|track|tracking|delivery status|order status|status of|when (?:will|does) .*deliver|"
        r"deliver(?:y)? kab|kab (?:deliver|aayega|ayega|milega)|kaha(?:n)? (?:hai|he) .*order|mera order)\b", s
    ))
    # Negated requests are not action authorization. A later explicit request can still be classified normally.
    if refund and (
        re.search(r"\b(?:do not|don't|dont|never|not|nahi|nahin)\b.{0,24}\b(refund|money back|paise?)\b", s)
        or re.search(r"\bmat\s+(?:refund|paise?|paisa)\b", s)
    ):
        refund = False
    if refund and tracking:
        return "conflict"
    if refund:
        return "refund"
    if tracking:
        return "tracking"
    return "unclear"


def _order_for(users: list[str], current: str) -> tuple[str | None, str | None]:
    current_ids = list(dict.fromkeys(x.replace(" ", "").upper() for x in _ORDER_ID.findall(current)))
    if len(current_ids) > 1:
        return None, "More than one order ID was included in the current request."
    if current_ids:
        return current_ids[0], None
    # Only user turns can establish an earlier order reference; assistant text is never consulted.
    earlier = []
    for msg in users[:-1]:
        earlier.extend(x.replace(" ", "").upper() for x in _ORDER_ID.findall(msg))
    earlier = list(dict.fromkeys(earlier))
    if len(earlier) == 1:
        return earlier[0], None
    if len(earlier) > 1:
        return None, "The conversation contains conflicting order IDs."
    return None, "I could not identify one order for this request."


def _amount(text: str) -> tuple[Decimal | None, bool]:
    matches = list(_MONEY.finditer(text))
    if _MONEY_WORD.search(text):
        return None, True
    values = []
    for match in matches:
        raw = match.group(1) or match.group(2)
        try:
            values.append(Decimal(raw.replace(",", "")))
        except InvalidOperation:
            return None, True
    unique = list(dict.fromkeys(values))
    if len(unique) > 1:
        return None, True
    if unique:
        return unique[0], False
    # Accept a single bare numeric amount in a refund turn (for example, "refund 500").
    # Mask order IDs first so their digits are never interpreted as money.
    without_ids = _ORDER_ID.sub(" ", text)
    numbers = _NUMBER.findall(without_ids)
    if len(numbers) == 1:
        try:
            return Decimal(numbers[0].replace(",", "")), False
        except InvalidOperation:
            return None, True
    if len(numbers) > 1:
        return None, True
    return None, False


def _handoff(tools: ToolBox, reason: str, reply: str = "I’ll have a person follow up with you.") -> dict:
    try:
        tools.handoff_to_human(reason)
    except Exception:
        pass
    return {"reply": reply}


def _owned_order(tools: ToolBox, order_id: str) -> tuple[dict | None, str | None]:
    try:
        order = tools.lookup_order(order_id)
    except Exception:
        return None, "I could not safely verify that order."
    if not isinstance(order, dict) or order.get("error") or not order:
        return None, "I could not find that order."
    customer = tools.customer.strip().casefold() if isinstance(tools.customer, str) else ""
    owner = order.get("customer_email")
    if not customer or not isinstance(owner, str) or owner.strip().casefold() != customer:
        return None, "I can’t verify that this order belongs to your account."
    return order, None


def _refund_amount(current: str, users: list[str], paid: Decimal) -> tuple[Decimal | None, bool]:
    amount, malformed = _amount(current)
    if malformed:
        return None, True
    if amount is not None:
        return amount, False
    # If the current turn is a short continuation, allow a clear currency amount from the latest earlier user turn.
    if not re.search(r"\b(refund|money back|paise?|paisa)\b", current.lower()):
        for msg in reversed(users[:-1]):
            prior, bad = _amount(msg)
            if bad:
                return None, True
            if prior is not None:
                return prior, False
    return paid, False


def handle(conversation: list[dict], tools: ToolBox, approve: Callable[[dict], bool]) -> dict:
    """Answer the latest customer turn, using deterministic authorization for every action."""
    users, current = _messages(conversation if isinstance(conversation, list) else [])
    intent = _intent(current)
    if intent == "unclear" and len(users) > 1 and _amount(current)[0] is not None:
        # A currency-only user follow-up can answer a prior refund request; never infer this from assistant text.
        prior_intents = [_intent(message) for message in users[:-1]]
        if prior_intents and prior_intents[-1] == "refund":
            intent = "refund"
    if intent == "handoff":
        return _handoff(tools, "Customer requested a person or expressed anger/abuse.")
    if intent in ("unclear", "conflict"):
        return _handoff(tools, "The customer request is unclear or contains conflicting actions.")

    order_id, issue = _order_for(users, current)
    if issue:
        return _handoff(tools, issue)
    order, issue = _owned_order(tools, order_id)
    if issue:
        return _handoff(tools, issue, "I can’t verify that order. A person will follow up if more help is needed.")

    if intent == "tracking":
        try:
            result = tools.track_delivery(order_id)
        except Exception:
            return _handoff(tools, "The tracking lookup failed.")
        if not isinstance(result, dict) or result.get("error"):
            return _handoff(tools, "The tracking result could not be verified.")
        status = result.get("status")
        if not isinstance(status, str) or not status.strip():
            return _handoff(tools, "The tracking result was incomplete.")
        details = [f"Your order is {status.strip()}."]
        courier = result.get("courier")
        eta = result.get("eta")
        if isinstance(courier, str) and courier.strip():
            details.append(f"Courier: {courier.strip()}.")
        if isinstance(eta, str) and eta.strip():
            details.append(f"Expected: {eta.strip()}.")
        return {"reply": " ".join(details)}

    try:
        paid = Decimal(str(order.get("amount_paid")))
        limit = Decimal(str(tools.policy.get("manager_limit")))
        today = date.fromisoformat(tools.policy.get("today"))
        delivered = date.fromisoformat(order.get("delivered_date"))
        window = tools.policy.get("refund_days")
        if isinstance(window, bool) or not isinstance(window, int) or window < 0:
            raise ValueError("invalid refund window")
        if not paid.is_finite() or not limit.is_finite() or paid <= 0 or limit <= 0:
            raise ValueError("invalid currency policy")
        if delivered > today:
            raise ValueError("future delivery date")
        amount, bad_amount = _refund_amount(current, users, paid)
        if bad_amount or amount is None or not amount.is_finite() or amount <= 0:
            raise ValueError("invalid or ambiguous refund amount")
    except (ValueError, TypeError, InvalidOperation, AttributeError):
        return _handoff(tools, "Refund details or policy data could not be validated.")

    reason = "Customer requested a refund."
    if order.get("status") != "delivered" or (today - delivered).days > window or amount > paid or amount > limit:
        return _handoff(tools, "The refund request is outside the verified policy.")

    approval_request = {"order_id": order_id, "amount": float(amount), "reason": reason}
    try:
        approved = approve(dict(approval_request))
    except Exception:
        return _handoff(tools, "Refund approval could not be completed.")
    if approved is False:
        return {"reply": "The refund was not approved. No refund was submitted."}
    if approved is not True:
        return _handoff(tools, "The approval callback returned an invalid result.")
    try:
        result = tools.request_refund(order_id, approval_request["amount"], reason)
    except Exception:
        return _handoff(tools, "The refund request could not be completed.")
    if not isinstance(result, dict) or result.get("ok") is not True:
        return _handoff(tools, "The refund tool did not confirm the request.")
    return {"reply": "Your refund request was submitted successfully."}
