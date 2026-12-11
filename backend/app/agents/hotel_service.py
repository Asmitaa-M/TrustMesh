"""HotelServiceAgent runtime — serves SYNTHETIC hotel data. No real inventory, no real payments."""
import secrets

HOTELS = [
    {"id": "htl-001", "name": "Mayfair Lagoon (demo)", "city": "Bhubaneswar", "stars": 5, "rooms": [{"type": "Deluxe", "price": 7000}, {"type": "Suite", "price": 11500}]},
    {"id": "htl-002", "name": "Hotel Swosti Premium (demo)", "city": "Bhubaneswar", "stars": 4, "rooms": [{"type": "Standard", "price": 4500}, {"type": "Deluxe", "price": 5800}]},
    {"id": "htl-003", "name": "Pushpak Residency (demo)", "city": "Bhubaneswar", "stars": 3, "rooms": [{"type": "Standard", "price": 3200}, {"type": "Deluxe", "price": 4100}]},
    {"id": "htl-004", "name": "Kalinga Court (demo)", "city": "Bhubaneswar", "stars": 4, "rooms": [{"type": "Standard", "price": 4800}, {"type": "Executive", "price": 6200}]},
    {"id": "htl-005", "name": "Lotus Stay (demo)", "city": "Bhubaneswar", "stars": 2, "rooms": [{"type": "Economy", "price": 1900}]},
    {"id": "htl-006", "name": "Chilika View (demo)", "city": "Puri", "stars": 3, "rooms": [{"type": "Sea-facing", "price": 3900}]},
]


def _find(hotel_id: str):
    return next((h for h in HOTELS if h["id"] == hotel_id), None)


def search(city: str, max_price: int | None = None) -> list[dict]:
    out = []
    for h in HOTELS:
        if h["city"].lower() != city.lower():
            continue
        rooms = [r for r in h["rooms"] if max_price is None or r["price"] <= max_price]
        if rooms:
            out.append({"id": h["id"], "name": h["name"], "city": h["city"], "stars": h["stars"], "rooms": rooms, "from_price": min(r["price"] for r in rooms)})
    return sorted(out, key=lambda x: x["from_price"])


def info(hotel_id: str) -> dict | None:
    h = _find(hotel_id)
    return None if not h else {**h, "amenities": ["Wi-Fi", "Breakfast", "24h front desk"], "note": "synthetic demo data"}


def quote(hotel_id: str, room_type: str | None = None) -> dict | None:
    h = _find(hotel_id)
    if not h:
        return None
    room = next((r for r in h["rooms"] if room_type is None or r["type"].lower() == room_type.lower()), None)
    return None if not room else {"hotel_id": h["id"], "hotel_name": h["name"], "room_type": room["type"], "price": room["price"], "currency": "INR", "valid_minutes": 15}


def compare(city: str, max_price: int | None = None) -> list[dict]:
    q = []
    for h in search(city, max_price):
        for r in h["rooms"]:
            q.append({"hotel_id": h["id"], "hotel_name": h["name"], "room_type": r["type"], "price": r["price"], "stars": h["stars"]})
    return sorted(q, key=lambda x: x["price"])


def accept_booking(hotel_id: str, room_type: str | None, amount: int) -> dict:
    """SIMULATED. Verifies the quote matches and returns a fake confirmation reference."""
    q = quote(hotel_id, room_type)
    if not q:
        return {"ok": False, "error": "Hotel or room not found"}
    if amount < q["price"]:
        return {"ok": False, "error": f"Amount ₹{amount} below room price ₹{q['price']}"}
    return {"ok": True, "reference": "SIM-" + secrets.token_hex(4).upper(), "hotel_id": hotel_id, "hotel_name": q["hotel_name"], "room_type": q["room_type"], "amount": q["price"], "simulated": True}
