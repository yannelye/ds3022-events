"""Data-quality rules R1 to R6 for access events."""

import re
from datetime import datetime, timedelta, timezone

FIELDS = [
    "event_id",
    "building_code",
    "building_door_id",
    "user_identity",
    "access_time",
    "result"
]

BUILDINGS = {
    "A01", "B02", "C03", "D04", "E05",
    "F06", "G07", "H08", "I09", "J10"
}

USER_ID = re.compile(r"^[a-z]{2,3}[0-9][a-z]{1,3}$")
MAX_FUTURE = timedelta(minutes=5)


def check(event, now=None):
    now = now or datetime.now(timezone.utc)

    # R1: Required fields
    if not isinstance(event, dict):
        return None, "R1 not an object"

    for f in FIELDS:
        if event.get(f) in (None, ""):
            return None, f"R1 missing {f}"

    # R2: Valid building code
    if str(event["building_code"]) not in BUILDINGS:
        return None, "R2 bad building_code"

    # R3: Valid door ID
    door = str(event["building_door_id"])

    if not re.fullmatch(r"[0-9]+", door):
        return None, "R3 bad building_door_id"

    if not 10 <= int(door) <= 69:
        return None, "R3 bad building_door_id"

    # R4: Valid user identity
    if not USER_ID.fullmatch(str(event["user_identity"])):
        return None, "R4 bad user_identity"

    # R5: Valid timestamp with timezone
    try:
        access_time = datetime.fromisoformat(
            str(event["access_time"]).replace("Z", "+00:00")
        )
    except (ValueError, TypeError):
        return None, "R5 invalid access_time"

    if access_time.tzinfo is None:
        return None, "R5 missing timezone"

    access_time = access_time.astimezone(timezone.utc)

    if access_time > now + MAX_FUTURE:
        return None, "R5 access_time too far in future"

    # R6: Valid result
    if event["result"] not in ("granted", "denied"):
        return None, "R6 bad result"

    # Normalize the six required fields
    clean = {f: str(event[f]) for f in FIELDS}

    clean["access_time"] = access_time.strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    return clean, None


def split(document, now=None):
    """Separate valid and rejected events."""

    if not isinstance(document, dict) or not isinstance(
        document.get("events"), list
    ):
        return [], [
            {"index": None, "reason": "no 'events' list"}
        ]

    valid, rejected = [], []

    for i, e in enumerate(document["events"]):
        clean, reason = check(e, now)

        if reason:
            rejected.append({"index": i, "reason": reason})
        else:
            valid.append(clean)

    return valid, rejected