"""Seeded, deterministic data generators for the Nightmare API."""

import hashlib
import json
import random
from datetime import datetime, timedelta, timezone

SEED = 42
BASE_DATE = datetime(2024, 1, 1, tzinfo=timezone.utc)

FIRST_NAMES = [
    "Alice", "Bob", "Carol", "Dave", "Eve", "Frank", "Grace", "Hank",
    "Iris", "Jack", "Karen", "Leo", "Mona", "Nate", "Olivia", "Pete",
    "Quinn", "Rosa", "Sam", "Tina", "Uma", "Vince", "Wendy", "Xander",
    "Yuki", "Zane",
]
LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez",
    "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin",
]
CITIES = [
    "New York", "San Francisco", "Austin", "Chicago", "Seattle", "Denver",
    "Portland", "Boston", "Miami", "Atlanta", "Nashville", "Minneapolis",
]
STREETS = [
    "Main St", "Oak Ave", "Elm Blvd", "Cedar Ln", "Pine Dr", "Maple Ct",
    "Birch Way", "Walnut Rd", "Spruce Pl", "Willow Ter",
]
PRODUCTS = [
    ("Widget Pro", 29.99), ("Gadget X", 49.99), ("Gizmo Plus", 19.99),
    ("Thingamajig", 9.99), ("Doohickey", 39.99), ("Whatchamacallit", 14.99),
    ("Contraption", 59.99), ("Apparatus", 24.99),
]
EVENT_TYPES = [
    "page_view", "click", "signup", "purchase", "logout", "error",
    "search", "add_to_cart", "remove_from_cart", "checkout_start",
]

# Extra fields that rotate in/out for nightmare mode customers
OPTIONAL_FIELDS = [
    ("phone", lambda rng: f"+1-{rng.randint(200,999)}-{rng.randint(100,999)}-{rng.randint(1000,9999)}"),
    ("company", lambda rng: rng.choice(["Acme Corp", "Globex", "Initech", "Umbrella", "Stark Industries", "Wayne Enterprises"])),
    ("title", lambda rng: rng.choice(["Engineer", "Manager", "Director", "VP", "Analyst", "Consultant"])),
    ("department", lambda rng: rng.choice(["Engineering", "Sales", "Marketing", "Finance", "Operations"])),
    ("loyalty_tier", lambda rng: rng.choice(["bronze", "silver", "gold", "platinum"])),
]


def _make_rng(seed: int) -> random.Random:
    return random.Random(seed)


def generate_customers(count: int, nightmare: bool = False) -> list[dict]:
    rng = _make_rng(SEED)
    customers = []
    for i in range(count):
        c = {
            "id": i + 1,
            "first_name": rng.choice(FIRST_NAMES),
            "last_name": rng.choice(LAST_NAMES),
            "email": f"user{i+1}@example.com",
            "address": {
                "street": f"{rng.randint(1, 9999)} {rng.choice(STREETS)}",
                "city": rng.choice(CITIES),
                "state": rng.choice(["CA", "NY", "TX", "WA", "CO", "IL", "FL", "GA", "MA", "OR"]),
                "zip": f"{rng.randint(10000, 99999)}",
            },
            "created_at": (BASE_DATE + timedelta(hours=i * 3)).isoformat(),
        }
        if nightmare:
            # Rotate optional fields based on record index
            for j, (field_name, field_gen) in enumerate(OPTIONAL_FIELDS):
                # Each field appears on ~60% of records, but different ones per record
                if (i + j * 7) % 5 != 0:
                    c[field_name] = field_gen(rng)
        customers.append(c)
    return customers


def generate_orders(count: int, max_customer_id: int, nightmare: bool = False) -> list[dict]:
    rng = _make_rng(SEED + 1)
    orders = []
    for i in range(count):
        num_items = rng.randint(1, 5)
        items = []
        for _ in range(num_items):
            product, price = rng.choice(PRODUCTS)
            qty = rng.randint(1, 3)
            items.append({"product": product, "unit_price": price, "quantity": qty})

        total = round(sum(it["unit_price"] * it["quantity"] for it in items), 2)

        o = {
            "id": i + 1,
            "customer_id": rng.randint(1, max_customer_id),
            "status": rng.choice(["pending", "shipped", "delivered", "cancelled"]),
            "line_items": items,
            "total": total,
            "currency": "USD",
            "created_at": (BASE_DATE + timedelta(hours=i * 2, minutes=rng.randint(0, 59))).isoformat(),
        }

        if nightmare:
            # Mixed-type metadata: sometimes a dict, sometimes a stringified JSON,
            # sometimes a flat string, sometimes a list
            variant = i % 4
            if variant == 0:
                o["metadata"] = {"source": "web", "campaign": f"camp_{rng.randint(1,50)}", "ab_test": rng.choice([True, False])}
            elif variant == 1:
                o["metadata"] = json.dumps({"source": "mobile", "version": f"{rng.randint(1,5)}.{rng.randint(0,9)}", "device": rng.choice(["ios", "android"])})
            elif variant == 2:
                o["metadata"] = f"ref:{rng.randint(1000,9999)}"
            else:
                o["metadata"] = [rng.choice(["promo", "organic", "referral"]), f"v{rng.randint(1,3)}"]

        orders.append(o)
    return orders


def generate_events(count: int, max_customer_id: int, nightmare: bool = False) -> list[dict]:
    rng = _make_rng(SEED + 2)
    events = []
    for i in range(count):
        event_type = rng.choice(EVENT_TYPES)

        if nightmare:
            # payload is stringified JSON — connector must double-parse
            payload_dict = {
                "url": f"/page/{rng.randint(1, 200)}",
                "duration_ms": rng.randint(50, 5000),
                "referrer": rng.choice(["google", "direct", "twitter", "linkedin", "email", None]),
            }
            # Schema drift: extra fields appear on some events
            if i % 3 == 0:
                payload_dict["experiment_id"] = f"exp_{rng.randint(1, 20)}"
            if i % 5 == 0:
                payload_dict["error_code"] = rng.choice(["E001", "E002", "E003", None])
            if i % 7 == 0:
                payload_dict["tags"] = [rng.choice(["beta", "internal", "external"]) for _ in range(rng.randint(1, 3))]

            payload = json.dumps(payload_dict)
        else:
            payload = {
                "url": f"/page/{rng.randint(1, 200)}",
                "duration_ms": rng.randint(50, 5000),
            }

        e = {
            "id": i + 1,
            "event_type": event_type,
            "user_id": rng.randint(1, max_customer_id),
            "payload": payload,
            "timestamp": (BASE_DATE + timedelta(minutes=i * 5, seconds=rng.randint(0, 59))).isoformat(),
        }
        events.append(e)
    return events


def generate_hell_customers(count: int) -> list[dict]:
    """Hell mode: customers with soft deletes (no updated_at on deleted records)."""
    rng = _make_rng(SEED + 3)
    customers = []
    for i in range(count):
        c = {
            "id": i + 1,
            "first_name": rng.choice(FIRST_NAMES),
            "last_name": rng.choice(LAST_NAMES),
            "email": f"user{i+1}@example.com",
            "address": {
                "street": f"{rng.randint(1, 9999)} {rng.choice(STREETS)}",
                "city": rng.choice(CITIES),
                "state": rng.choice(["CA", "NY", "TX", "WA", "CO", "IL", "FL", "GA", "MA", "OR"]),
                "zip": f"{rng.randint(10000, 99999)}",
            },
            "created_at": (BASE_DATE + timedelta(hours=i * 3)).isoformat(),
        }
        # Soft delete: ~15% of records are marked deleted (no updated_at!)
        if i % 7 == 0:
            c["is_deleted"] = True
            # CRITICAL: no updated_at for deleted records = incremental syncs miss them
        else:
            c["updated_at"] = (BASE_DATE + timedelta(hours=i * 3, minutes=rng.randint(0, 59))).isoformat()
        customers.append(c)
    return customers


def generate_hell_orders(count: int, max_customer_id: int) -> list[dict]:
    """Hell mode: orders with eventual consistency (cursor returns different data each time)."""
    rng = _make_rng(SEED + 4)
    orders = []
    for i in range(count):
        num_items = rng.randint(1, 5)
        items = []
        for _ in range(num_items):
            product, price = rng.choice(PRODUCTS)
            qty = rng.randint(1, 3)
            items.append({"product": product, "unit_price": price, "quantity": qty})

        total = round(sum(it["unit_price"] * it["quantity"] for it in items), 2)

        o = {
            "id": i + 1,
            "customer_id": rng.randint(1, max_customer_id),
            "status": rng.choice(["pending", "shipped", "delivered", "cancelled"]),
            "line_items": items,
            "total": total,
            "currency": "USD",
            "created_at": (BASE_DATE + timedelta(hours=i * 2, minutes=rng.randint(0, 59))).isoformat(),
        }
        orders.append(o)
    return orders


def generate_hell_events(count: int, max_customer_id: int) -> list[dict]:
    """Hell mode: events with random type drift (amount field is int, string, or null randomly)."""
    rng = _make_rng(SEED + 5)
    events = []
    for i in range(count):
        event_type = rng.choice(EVENT_TYPES)

        e = {
            "id": i + 1,
            "event_type": event_type,
            "user_id": rng.randint(1, max_customer_id),
            "timestamp": (BASE_DATE + timedelta(minutes=i * 5, seconds=rng.randint(0, 59))).isoformat(),
        }

        # CRITICAL: amount field has random type
        # 1/3 chance: integer (correct type)
        # 1/3 chance: stringified integer
        # 1/3 chance: null
        variant = i % 3
        if variant == 0:
            e["amount"] = rng.randint(1, 1000)  # int
        elif variant == 1:
            e["amount"] = str(rng.randint(1, 1000))  # string
        else:
            e["amount"] = None  # null

        events.append(e)
    return events
