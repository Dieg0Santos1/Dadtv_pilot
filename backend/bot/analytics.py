"""Small, auditable catalog analytics; this module never estimates sales."""

import re

from bot.conversation import mentioned_products
from bot.domain import normalize


FAMILIES = (
    (r"\bnetflix\b", "Netflix"),
    (r"\bdisney\b", "Disney"),
    (r"\bhbo\b", "HBO Max"),
    (r"\bapple\s*tv\b", "Apple TV"),
    (r"\bvix\b", "ViX"),
    (r"\bparamount\b", "Paramount+"),
)


def catalog_interests(text, products):
    """Return distinct catalog families explicitly mentioned in a message.

    The six-class model supplies intent. This separate catalog matcher supplies
    product identity using actual service names; it never infers a sale.
    """
    norm = normalize(text or "")
    if re.search(r"\b(?:no quiero|no me interesa)\b", norm):
        return []
    result = {}
    for product in mentioned_products(text, products):
        platform = product.platform.strip()
        normalized = normalize(platform)
        label = next((name for pattern, name in FAMILIES if re.search(pattern, normalized)), platform)
        key = re.sub(r"[^a-z0-9]+", "-", normalize(label)).strip("-")
        if key:
            result[key] = label
    return sorted(result.items())
