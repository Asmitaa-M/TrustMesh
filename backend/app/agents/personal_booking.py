"""PersonalBookingAgent runtime: parses the owner's request and decides what to ask the HotelServiceAgent."""
import re
from ..services import llm


def parse_request(prompt: str) -> dict:
    parsed = llm.parse_task(prompt)
    if parsed:
        return parsed
    city = "Bhubaneswar"
    m = re.search(r"\bin\s+([A-Z][a-zA-Z]+(?:\s[A-Z][a-zA-Z]+)?)", prompt)
    if m:
        city = m.group(1)
    budget = 5000
    b = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]+)", prompt, re.I) or re.search(r"budget[^\d]{0,15}([\d,]+)", prompt, re.I)
    if b:
        budget = int(b.group(1).replace(",", ""))
    return {"city": city, "budget": budget, "source": "rules"}
