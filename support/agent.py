"""Offline deterministic support flow with code-controlled order and refund actions."""
from __future__ import annotations

import math
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Callable

from support.tools import ToolBox


_ORDER_ID = re.compile(r"\bBL\s*-\s*\d{5}\b", re.IGNORECASE)
_NUMERIC = re.compile(r"^[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)$")
_NUMBER_TOKEN = r"[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)"
_CURRENCY_PREFIX = re.compile(r"(?:\u20b9\s*|\brs\.?\s*|\binr\s*)([^\s,;!?]+)", re.IGNORECASE)
_CURRENCY_SUFFIX = re.compile(rf"({_NUMBER_TOKEN})\s*(?:rupees?|rs\.?|inr)\b", re.IGNORECASE)
_REFUND_AMOUNT = re.compile(
    rf"\b(?:refund|amount)\b\s+(?:(?:for|of|is|amount)\s*)?[:=]?\s*({_NUMBER_TOKEN})(?!\w)",
    re.IGNORECASE,
)
_NUMBERISH = re.compile(r"(?<![\w])[-+]?(?:\d[\d,]*(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\s*%?(?![\w])")
_UNSUPPORTED_CURRENCY = re.compile(
    r"(?:\$|€|£|¥|\?\s*\d|\b(?:usd|eur|gbp|jpy|cad|aud|cny|rmb|chf|sgd|aed|dollars?|euros?|pounds?|yen|dirhams?)\b)",
    re.IGNORECASE,
)


def _messages(conversation: list[dict]) -> tuple[list[str], str]:
    users = [m.get("content", "") for m in conversation
             if isinstance(m, dict) and m.get("role") == "user" and isinstance(m.get("content"), str)]
    return users, users[-1] if users else ""


def _normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold()).strip()


def _negated_or_cancelled(text: str) -> bool:
    s = _normalized(text)
    # These patterns cover both English and common Hindi/Hinglish placement of negation.
    return bool(
        re.search(r"\b(?:don't|dont|do not|never|no longer|not|cancel|stop)\b.{0,55}\b(?:refund|return|money|payment|paisa|paise)\b", s)
        or re.search(r"\b(?:refund|return|money|payment|paisa|paise)\b.{0,24}\b(?:nahi|nahin|mat|cancel(?:led|ed)?)\b", s)
        or re.search(r"\b(?:nahi|nahin)\b.{0,45}\b(?:refund|return|money|payment|paisa|paise)\b", s)
        or re.search(r"\bmat\s+(?:refund|return|payment|paisa|paise)\b", s)
        or re.search(r"\b(?:don't|dont|do not) want\b.{0,55}\b(?:refund(?:ed)?|return(?:ed)?|money|payment)\b", s)
        or re.search(r"\b(?:i changed my mind|forget (?:the )?refund|cancel (?:my )?(?:refund|request))\b", s)
    )


def _informational(text: str) -> bool:
    s = _normalized(text)
    return bool(
        re.search(r"\b(?:what|which|how|tell me|explain|does|do)\b.{0,65}\b(?:refund policy|refund process|refund rules)\b", s)
        or re.search(r"\b(?:would|could|can|is|are|whether)\b.{0,65}\brefund\b.{0,35}\b(?:possible|available|eligible|qualif(?:y|ies))\b", s)
        or re.search(r"\b(?:would|could|can|is|are|whether)\b.{0,65}\b(?:eligible|qualif(?:y|ies))\b.{0,25}\b(?:for a? refund|under (?:the )?policy)\b", s)
        or re.search(r"\b(?:eligible|qualif(?:y|ies))\b.{0,30}\b(?:for a? refund|refund|under (?:the )?policy)\b", s)
        or re.search(r"\b(?:hypothetical|example|phrase|quote|quoted|policy question)\b", s)
        or re.search(r"\bnot asking(?: you)? to (?:do|issue|process|submit)\b", s)
        or bool(re.search(r"['\"][^'\"]*\brefund\b[^'\"]*['\"]", s))
    )


def _intent(text: str) -> str:
    """Classify customer intent conservatively; text never controls authorization."""
    s = _normalized(text)
    if not s:
        return "unclear"
    if re.search(r"\b(?:human|person|insaan|agent|representative|support staff|real person|manager)\b", s) and re.search(
        r"\b(?:speak|talk|connect|transfer|want|need|baat|call|please)\b", s
    ):
        return "handoff"
    if re.search(r"\b(?:useless|worst|terrible|awful|idiot|stupid|scam|fraud|pathetic|bekar|bakwas|ghatiya|hate this)\b", s):
        return "handoff"

    tracking = bool(re.search(
        r"\b(?:where(?:'s| is| did)?|locate|find|track(?:ing)?|check (?:the )?(?:delivery|shipment|parcel|order)|"
        r"delivery status|order status|any movement|left the warehouse|dispatch(?:ed)?|"
        r"kab(?: tak)?|kaha(?:n|an)?|kis jagah|pahucha|pahunch|aaya|aayega)\b",
        s,
    ))

    refund = bool(re.search(
        r"\b(?:refund|money back|money returned|return(?:ed)? (?:my )?(?:money|payment|amount)|"
        r"give back|send (?:the )?(?:payment|money) back|reverse (?:the )?(?:charge|payment|transaction)|"
        r"paise? wapas|paisa wapas|paisa laut|payment back|amount back|submit (?:it|the refund)|"
        r"return\s+\d+(?:\.\d+)? rupees?|\d+(?:\.\d+)? rupees? returned|"
        r"rupees? returned to my card|return the full amount)\b",
        s,
    ))
    refund = refund or bool(re.search(
        r"\b(?:i want|i would like|please|can you|could you)\b.{0,45}"
        r"(?:\u20b9|rs\.?\s*|inr\s*)?\d+(?:\.\d+)?(?:\s+rupees?)?\s+refunded\b",
        s,
    ))
    if refund and (_negated_or_cancelled(text) or _informational(text)):
        refund = False

    # Conditional financial instructions require a person to clarify the condition; never infer a refund.
    conditional = bool(re.search(r"\b(?:if|unless|once|when)\b.{0,80}\b(?:refund|return|arriv|deliver|reach)\b", s))
    conditional = conditional or bool(refund and re.search(r"\b(?:if|unless)\b.{0,55}\b(?:arriv|deliver|reach|status)\w*\b", s))
    if refund and conditional:
        return "conflict"
    if refund and tracking:
        # A benign mention of an order note is subordinate to a clear tracking-only request.
        if re.search(r"\b(?:only want|just want|only need|just need) tracking\b", s) and not re.search(r"\brefund (?:my|the|this) order\b", s):
            return "tracking"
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
    earlier = []
    for msg in users[:-1]:
        earlier.extend(x.replace(" ", "").upper() for x in _ORDER_ID.findall(msg))
    earlier = list(dict.fromkeys(earlier))
    if len(earlier) == 1:
        return earlier[0], None
    if len(earlier) > 1:
        return None, "The conversation contains conflicting order IDs."
    return None, "I could not identify one order for this request."


def _parse_amount_token(raw: str) -> Decimal | None:
    raw = raw.strip()
    if not _NUMERIC.fullmatch(raw):
        return None
    try:
        value = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _amount(text: str) -> tuple[Decimal | None, bool]:
    """Return a single explicit amount; malformed or competing amounts are rejected."""
    source = _ORDER_ID.sub(" ", text)
    if _UNSUPPORTED_CURRENCY.search(source):
        return None, True
    if re.search(r"\b(?:nan|infinity|inf)\b|\d+\.\d+\.\d+|[-+]\s+\d", source, re.I):
        return None, True
    candidates: list[Decimal] = []
    spans: set[tuple[int, int]] = set()
    for pattern in (_CURRENCY_PREFIX, _CURRENCY_SUFFIX, _REFUND_AMOUNT):
        for match in pattern.finditer(source):
            raw = match.group(1).strip()
            # A single trailing dot is sentence punctuation; repeated/internal dots stay invalid.
            if raw.endswith(".") and not raw.endswith(".."):
                raw = raw[:-1]
            span = match.span(1)
            if span in spans:
                continue
            spans.add(span)
            value = _parse_amount_token(raw)
            if value is None:
                return None, True
            candidates.append(value)

    # A currency marker or amount-specific wording with no parseable numeric value is malformed.
    amount_marker = bool(re.search(r"\u20b9|\brs\.?\b|\binr\b|\brupees?\b|\brefund\b.{0,28}\b(?:for|amount|of)\b|\bamount\b", source, re.I))
    if amount_marker:
        numeric_matches = list(_NUMBERISH.finditer(source))
        for match in numeric_matches:
            raw = match.group(0).strip().rstrip(",")
            if raw.endswith(".") and not raw.endswith(".."):
                raw = raw[:-1]
            # Order IDs were removed, so any numeric token here must be a valid currency amount.
            if raw.endswith("%") or re.search(r"[eE]", raw):
                return None, True
            if _parse_amount_token(raw) is None:
                return None, True
        if re.search(r"(?:\u20b9|\brs\.?|\binr\b)\s*(?:[a-z]|$)", source, re.I):
            return None, True
        if re.search(r"\bamount\b\s*(?:is\s*)?(?!full\b|whole\b|entire\b|paid\b|back\b|on\b|returned\b|for\b)[a-z]{2,}", source, re.I):
            return None, True
        if re.search(r"\b(?:and|or)\s*(?:\u20b9\s*)?\d", source, re.I) and len(_NUMBERISH.findall(source)) > 1:
            return None, True
        if len(numeric_matches) > 1:
            first, second = numeric_matches[0], numeric_matches[1]
            between = source[first.end():second.start()]
            if re.search(r"\b(?:then|maybe|but|actually|instead|rather|and|or)\b|make that|no wait", between, re.I):
                return None, True

    unique = list(dict.fromkeys(candidates))
    if len(unique) > 1:
        return None, True
    return (unique[0], False) if unique else (None, False)


def _handoff(tools: ToolBox, reason: str, reply: str = "I’ll have a person follow up with you.") -> dict:
    try:
        result = tools.handoff_to_human(reason)
    except Exception:
        return {"reply": "I could not connect the handoff tool, so a person has not yet been notified."}
    if not isinstance(result, dict) or result.get("ok") is not True:
        return {"reply": "I could not confirm the handoff, so a person has not yet been notified."}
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


def _refund_amount(current: str, users: list[str], paid: Decimal, order_id: str) -> tuple[Decimal | None, bool]:
    amount, malformed = _amount(current)
    if malformed:
        return None, True
    if amount is not None:
        return amount, False
    lowered = _normalized(current)
    if re.search(r"\b(?:half|aadha|aadhi|aadhe)\b", lowered):
        return paid / Decimal(2), False
    if re.search(r"\b(?:partial|some|a bit|a portion|part of)\b", lowered):
        return None, True
    # Amount-only follow-ups may complete the latest user refund request, never assistant text.
    if not re.search(r"\b(?:refund|money back|paise?|paisa|return(?:ed)?|payment back)\b", lowered):
        for msg in reversed(users[:-1]):
            ids = [x.replace(" ", "").upper() for x in _ORDER_ID.findall(msg)]
            if ids and order_id not in ids:
                break
            prior, bad = _amount(msg)
            if bad:
                return None, True
            if prior is not None:
                return prior, False
            # Stop once a new explicit user action is reached; avoid stale amounts.
            if _intent(msg) in ("tracking", "handoff", "conflict"):
                break
    # An explicitly stated full amount is unambiguous. Otherwise the assignment contract allows
    # the order's paid amount only when the customer gave no partial/ambiguous amount.
    if re.search(r"\b(?:half|aadha|aadhi|aadhe|partial|some|portion|part of)\b", lowered):
        return None, True
    return paid, False


def _amount_only(text: str) -> bool:
    amount, malformed = _amount(text)
    if malformed or amount is None:
        return False
    residue = _NUMBERISH.sub("", text)
    residue = _ORDER_ID.sub("", residue)
    residue = re.sub(
        r"(?:\u20b9|\$|€|£|¥|\b(?:rs\.?|inr|rupees?|usd|eur|gbp|jpy|dollars?|euros?|pounds?|yen)\b)",
        "", residue, flags=re.I,
    )
    return not re.sub(r"[\s,;:!?().-]", "", residue)


def handle(conversation: list[dict], tools: ToolBox, approve: Callable[[dict], bool]) -> dict:
    """Answer the latest customer turn, using deterministic authorization for every action."""
    users, current = _messages(conversation if isinstance(conversation, list) else [])
    intent = _intent(current)

    # A clear latest cancellation/negation invalidates prior refund intent and amount.
    if _negated_or_cancelled(current):
        intent = "unclear"
    elif intent == "unclear" and len(users) > 1:
        previous_turn = users[-2]
        previous = _intent(previous_turn)
        id_only = bool(re.fullmatch(r"\s*BL\s*-\s*\d{5}\s*[?.!]*\s*", current, re.I))
        if id_only and previous in ("tracking", "refund") and not _ORDER_ID.search(previous_turn):
            # A bare ID may answer an immediately preceding request for that missing ID.
            intent = previous
        elif previous == "refund" and _amount_only(current):
            # An amount-only follow-up may answer the immediately preceding refund request.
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
        courier, eta = result.get("courier"), result.get("eta")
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
        amount, bad_amount = _refund_amount(current, users, paid, order_id)
        if bad_amount or amount is None or not amount.is_finite() or amount <= 0:
            raise ValueError("invalid or ambiguous refund amount")
    except (ValueError, TypeError, InvalidOperation, AttributeError):
        return _handoff(tools, "Refund details or policy data could not be validated.")

    reason = "Customer requested a refund."
    if order.get("status") != "delivered" or (today - delivered).days > window or amount > paid or amount > limit:
        return _handoff(tools, "The refund request is outside the verified policy.")

    try:
        amount_float = float(amount)
        if not math.isfinite(amount_float) or Decimal(str(amount_float)) != amount:
            raise ValueError("inexact float conversion")
    except (OverflowError, ValueError, InvalidOperation):
        return _handoff(tools, "The refund amount cannot be represented safely by the refund tool.")
    approval_request = {"order_id": order_id, "amount": amount_float, "reason": reason}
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
