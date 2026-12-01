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
    (r"\bprime\s*video\b", "Prime Video"),
    (r"\bcrunchyroll\b", "Crunchyroll"),
)


def canonical_platform(name):
    normalized = normalize(name or "")
    label = next((value for pattern, value in FAMILIES if re.search(pattern, normalized)), name.strip())
    key = re.sub(r"[^a-z0-9]+", "-", normalize(label)).strip("-")
    return key, label


def historical_interests(text, service_names):
    """Find explicitly named platforms in a historical message, without sales inference."""
    norm = normalize(text or "")
    if re.search(r"\b(?:no quiero|no me interesa)\b", norm):
        return []
    matches = {}
    for pattern, label in FAMILIES:
        if re.search(pattern, norm):
            key, canonical = canonical_platform(label)
            matches[key] = canonical
    for name in service_names:
        service = normalize(name)
        if len(service) >= 5 and re.search(r"(?<!\w)" + re.escape(service) + r"(?!\w)", norm):
            key, label = canonical_platform(name)
            if key:
                matches[key] = label
    return sorted(matches.items())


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
        key, label = canonical_platform(platform)
        if key:
            result[key] = label
    return sorted(result.items())
