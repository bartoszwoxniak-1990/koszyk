"""Page parsers. Each one takes (html, url) and returns a list of Offer.

To support a shop that does not publish JSON-LD, add a module here with a
`parse(html, url)` function and register it in PARSERS.
"""

from . import jsonld, promo

PARSERS = {
    "jsonld": jsonld.parse,
    "promo": promo.parse,
}
