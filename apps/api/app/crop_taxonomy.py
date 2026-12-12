"""Read-only GBIF reference lookup for a small list of common cultivated crops."""
from __future__ import annotations

import re

from app import public_provider_http

_CROPS = {
    "wheat": "Triticum aestivum", "قمح": "Triticum aestivum",
    "barley": "Hordeum vulgare", "شعير": "Hordeum vulgare",
    "olive": "Olea europaea", "زيتون": "Olea europaea",
    "tomato": "Solanum lycopersicum", "بندورة": "Solanum lycopersicum",
    "lentil": "Lens culinaris", "عدس": "Lens culinaris",
}
_URL = "https://api.gbif.org/v1/species/match"
_COMMAND = re.compile(r"^(?P<verb>crop taxonomy|تصنيف محصول)\s*:\s*(?P<name>[a-z\u0600-\u06ff]{2,20})$", re.IGNORECASE)


def lookup(text: str) -> str | None:
    if len(text) > 60 or not (match := _COMMAND.fullmatch(text.strip())):
        return None
    ar = match['verb'] == 'تصنيف محصول'
    name = _CROPS.get(match['name'].lower())
    if name is None:
        return 'فيك تختار قمح، شعير، زيتون، بندورة أو عدس.' if ar else 'Choose wheat, barley, olive, tomato, or lentil.'
    unavailable = 'ما قدرت أتأكد من تصنيف هالمحصول من GBIF هلّق.' if ar else 'A verified GBIF crop match is unavailable right now.'
    try:
        row = public_provider_http.get(_URL, {'kingdom': 'Plantae', 'name': name, 'strict': 'true'})
    except ValueError:
        return unavailable
    if not isinstance(row, dict) or row.get('canonicalName') != name or row.get('matchType') != 'EXACT' or row.get('rank') != 'SPECIES' or row.get('kingdom') != 'Plantae':
        return unavailable
    key = row.get('usageKey')
    if type(key) is not int or key <= 0:
        return unavailable
    label = 'المصدر: GBIF' if ar else 'Source: GBIF'
    return f'{name}\nhttps://www.gbif.org/species/{key}\n{label}'
