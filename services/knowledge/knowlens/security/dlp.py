# -*- coding: utf-8 -*-
"""Detect and redact sensitive identifiers before external model calls.

Policy (environment):
    KNOWLENS_DLP=on|off (default off)
    KNOWLENS_DLP_MODE=redact|block (default redact)

Only IDs, phone numbers and bank cards are targeted. Local providers are
exempt, because no data leaves the machine.
"""
import os
import re

ID_CARD = re.compile(r"(?<!\d)([1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])"
                     r"(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx])(?!\d)")
PHONE = re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)")
BANK = re.compile(r"(?<!\d)(\d{16,19})(?!\d)")

MASK = {"id_card": "[身份证已脱敏]", "phone": "[手机号已脱敏]",
        "bank_card": "[银行卡已脱敏]"}


class DLPError(Exception):
    def __init__(self, message="外发内容包含敏感信息，已被 DLP 策略拦截"):
        super().__init__(message)
        self.code = "DLP_BLOCKED"


TYPES = ("id_card", "phone", "bank_card")


def policy(tenant_id="t_default"):
    """DB policy wins; environment is the fallback for headless installs."""
    try:
        from .. import db
        row = db.one("SELECT * FROM dlp_policies WHERE tenant_id=?",
                     (tenant_id,))
    except Exception:
        row = None
    if row:
        import json
        try:
            types = json.loads(row.get("types") or "[]")
        except Exception:
            types = list(TYPES)
        return {"enabled": bool(row.get("enabled")),
                "mode": (row.get("mode") or "redact").lower(),
                "types": [name for name in types if name in TYPES]}
    env_types = os.environ.get("KNOWLENS_DLP_TYPES") or ""
    types = [name for name in env_types.split(",") if name in TYPES]
    return {"enabled": enabled_env(),
            "mode": (os.environ.get("KNOWLENS_DLP_MODE") or "redact").lower(),
            "types": types or list(TYPES)}


def enabled_env():
    return os.environ.get("KNOWLENS_DLP", "off").lower() in ("1", "on", "true")


def enabled():
    return policy()["enabled"]


def mode():
    return policy()["mode"]


def _overlaps(start, end, taken):
    return any(start < other_end and other_start < end
               for other_start, other_end in taken)


def scan(text, types=None):
    """Return findings without echoing the original sensitive value."""
    text = str(text or "")
    types = list(types if types is not None else policy()["types"])
    found = []
    taken = []
    for pattern, kind in ((ID_CARD, "id_card"), (PHONE, "phone"),
                          (BANK, "bank_card")):
        if kind not in types:
            continue
        for match in pattern.finditer(text):
            start, end = match.start(1), match.end(1)
            if _overlaps(start, end, taken):
                continue
            taken.append((start, end))
            found.append({"type": kind, "start": start, "end": end,
                          "length": end - start, "mask": MASK[kind]})
    return sorted(found, key=lambda item: item["start"])


def scrub(text, types=None):
    text = str(text or "")
    pieces = []
    cursor = 0
    for item in scan(text, types):
        pieces.append(text[cursor:item["start"]])
        pieces.append(item["mask"])
        cursor = item["end"]
    pieces.append(text[cursor:])
    return "".join(pieces)


def outbound_messages(messages):
    """Redact or block outbound chat messages according to policy."""
    active = policy()
    if not active["enabled"]:
        return messages
    types = active["types"]
    hits = []
    cleaned = []
    for message in messages:
        content = message.get("content")
        if isinstance(content, str):
            hits.extend(scan(content))
            content = scrub(content)
        elif isinstance(content, list):
            parts = []
            for part in content:
                if (isinstance(part, dict) and part.get("type") == "text"
                        and isinstance(part.get("text"), str)):
                    hits.extend(scan(part["text"]))
                    part = dict(part, text=scrub(part["text"]))
                parts.append(part)
            content = parts
        cleaned.append(dict(message, content=content))
    if hits and mode() == "block":
        raise DLPError("外发内容包含 %d 处敏感信息，已被 DLP 策略拦截" % len(hits))
    return cleaned