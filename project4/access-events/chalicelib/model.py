"""Data model: one DynamoDB table named access.

Partition key: PK (string)
Sort key: SK (string)

P1: Building accesses on a UTC day, oldest first.
    PK = BUILDING#<building_code>#<UTC_date>
    SK = TIME#<access_time>#<event_id>
    Operation: Query, ascending order.

P2: Latest N accesses of a user, newest first.
    PK = USER#<user_identity>
    SK = TIME#<access_time>#<event_id>
    Operation: Query, descending order, Limit=N.

P3: Retrieve one event by its event_id.
    PK = EVENT#<event_id>
    SK = DETAIL
    Operation: GetItem.

Each event produces three items with deterministic keys.
The event ID prevents collisions between different events
that occur at the same time.
"""

FIELDS = [
    "event_id",
    "building_code",
    "building_door_id",
    "user_identity",
    "access_time",
    "result"
]


def items_for(event):
    """Create three DynamoDB items for one normalized event."""

    event_id = event["event_id"]
    building = event["building_code"]
    user = event["user_identity"]
    access_time = event["access_time"]
    date = access_time[:10]

    sort_key = f"TIME#{access_time}#{event_id}"

    return [
        {
            **event,
            "PK": f"BUILDING#{building}#{date}",
            "SK": sort_key
        },
        {
            **event,
            "PK": f"USER#{user}",
            "SK": sort_key
        },
        {
            **event,
            "PK": f"EVENT#{event_id}",
            "SK": "DETAIL"
        }
    ]


def public(item):
    """Return only the six event fields, without key attributes."""
    return {f: item[f] for f in FIELDS if f in item}