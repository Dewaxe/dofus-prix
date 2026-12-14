import re
from dataclasses import dataclass

from .catalog import Item, normalize
from .model import LOTS, parse_amount


@dataclass(frozen=True)
class Word:
    text: str
    x: int
    y: int
    width: int
    height: int

    @property
    def center(self):
        return self.y + self.height / 2

    @property
    def right(self):
        return self.x + self.width


@dataclass(frozen=True)
class Header:
    name: str
    item: Item | None
    level: Word
    recipe: bool


@dataclass(frozen=True)
class Reading:
    item: Item
    average: int | None = None
    offers: tuple = ()
    recipe: bool = False


def band(words, anchor, left, right):
    return sorted(
        (word for word in words if left <= word.x < right
         and abs(word.center - anchor.center) <= max(3, anchor.height * .54)),
        key=lambda word: word.x,
    )


def amount(words):
    digits = []
    for word in words:
        token = word.text
        if token in {":", "•"} and not digits:
            continue
        number = re.fullmatch(r"([0-9][0-9., \u202f\u00a0]*)([Kk*¥₭€]?)", token)
        if not number:
            break
        digits.append(number[1])
        if number[2]:
            break
    try:
        return parse_amount(" ".join(digits))
    except ValueError:
        return None


def find_headers(lines, catalog):
    headings = [word for line in lines for word in line if normalize(word.text) == "recettes"]
    for line in lines:
        for index, anchor in enumerate(line):
            inline = re.fullmatch(r"niv(?:eau)?\.?([0-9]{1,3}|[lI])?", anchor.text, re.IGNORECASE)
            if not inline:
                continue
            rest = line[index + 1:]
            level = inline[1]
            if level is None:
                if not rest or not re.fullmatch(r"[0-9]{1,3}|[lI]", rest[0].text):
                    continue
                level, rest = rest[0].text, rest[1:]
            level = int(level) if level.isdigit() else 1
            first = line[0]
            recipe = index > 0 and any(
                1.5 * first.height < first.y - title.y < 8 * title.height
                and abs(first.x - title.x) < 14 * title.height
                for title in headings
            )
            # A recipe line includes the profession before the level. An item detail
            # starts at the same left edge as the item's name.
            start = first if recipe else anchor
            names = [
                candidate for candidate in lines if candidate
                and -start.height * .65 <= candidate[0].x - start.x <= start.height * .65
                and .55 * start.height <= start.center - candidate[0].center <= 3.2 * start.height
            ]
            if not names:
                continue
            nearby = min(names, key=lambda candidate: start.center - candidate[0].center)
            name_words = [nearby[0]]
            for word in nearby[1:]:
                if word.x - name_words[-1].right > nearby[0].height * 1.15:
                    break
                name_words.append(word)
            name = " ".join(word.text for word in name_words)
            kind = " ".join(word.text for word in rest) if not recipe else ""
            item = catalog.identify(name, level, kind)
            if item and recipe and item.id not in catalog.recipes:
                item = None
            yield Header(name, item, start, recipe)


def mean_labels(words):
    for start in words:
        if normalize(start.text) != "prix":
            continue
        followers = band(words, start, start.right - 1, start.right + 4 * start.height)
        if followers and normalize(followers[0].text) == "moyen":
            yield start, followers[0]


def market_headers(words):
    for lot in words:
        if normalize(lot.text) != "lot":
            continue
        for price in band(words, lot, lot.x + lot.height * 7, lot.x + lot.height * 34):
            if normalize(price.text) == "prix":
                yield lot, price


def market_offers(words, lot, price_heading):
    offers = {}
    candidates = []
    split = lot.x + 6 * lot.height
    for anchor in words:
        if not (lot.x - 1.5 * lot.height <= anchor.x < split
                and lot.center + lot.height < anchor.center < lot.center + 38 * lot.height
                and re.match(r"[0-9]", anchor.text)):
            continue
        quantity_words = band(words, anchor, lot.x - 1.5 * lot.height, split)
        size = amount(quantity_words)
        if size not in LOTS:
            continue
        cells = band(words, anchor, split, price_heading.x + 19 * lot.height)
        if not cells:
            continue
        if re.search(r"\baucune offre\b", normalize(" ".join(word.text for word in cells))):
            offers.setdefault(size, None)
            continue
        # A clipped or unreadable button can leave the price intact. Require
        # the numeric group to end in the region of the right-aligned prices.
        digits = []
        for word in cells:
            if not re.match(r"[0-9]", word.text):
                break
            digits.append(word)
            if word.text[-1] in "Kk*¥₭€":
                break
        if not digits or digits[-1].right < price_heading.x - 3 * lot.height:
            continue
        price = amount(digits)
        if price is not None:
            last = digits[-1]
            currency_width = last.width / len(last.text) if last.text[-1] in "Kk*¥₭€" else 0
            candidates.append((size, price, last.right - currency_width))
    # Prices in the same HDV panel end at the same column. A shorter OCR
    # reading ending too far left can be missing its last group of digits.
    right_edge = max((edge for _, _, edge in candidates), default=0)
    for size, price, edge in candidates:
        if right_edge - edge <= lot.height:
            previous = offers.get(size)
            offers[size] = price if previous is None else min(price, previous)
    return tuple(sorted(offers.items()))


def separated_lines(view):
    for parts in view["lines"]:
        line = []
        for word in sorted((Word(*part) for part in parts), key=lambda word: word.x):
            if line and word.x - line[-1].right > 2.4 * max(word.height, line[-1].height):
                yield line
                line = []
            line.append(word)
        if line:
            yield line


def parse_view(view, catalog):
    lines = list(separated_lines(view))
    words = [word for line in lines for word in line]
    headers = list(find_headers(lines, catalog))
    results = [Reading(header.item, recipe=True) for header in headers if header.recipe and header.item]
    uncertain = {header.name for header in headers if header.recipe and not header.item}
    markets = list(market_headers(words))
    tables = {
        tuple(table["lot"]): [Word(*part) for line in table["lines"] for part in line]
        for table in view.get("markets", ())
    }
    for label, end in mean_labels(words):
        markets_below = [
            market for market in markets
            if label.y + 3 * label.height < market[0].y < label.y + 11 * label.height
            and abs(market[0].x - label.x) < 3.8 * label.height
        ]
        candidates = [
            header for header in headers if not header.recipe
            and label.height < label.y - header.level.y < 26 * label.height
            and -label.height * 1.1 < header.level.x - label.x < label.height * 13
            and (not markets_below or abs(header.level.x - label.x) < label.height * 1.1)
        ]
        if not candidates:
            continue
        header = min(candidates, key=lambda candidate: label.y - candidate.level.y)
        if not header.item:
            uncertain.add(header.name)
            continue
        average = amount(band(words, label, end.right - 1, end.right + 11 * label.height))
        offers = ()
        if markets_below:
            lot, price_heading = markets_below[0]
            offers = market_offers(words, lot, price_heading)
            table = tables.get((lot.x, lot.y))
            if table:
                offers = merge_offers(offers, market_offers(table, lot, price_heading))
        results.append(Reading(header.item, average, offers))
    return results, uncertain


def scan_frame(frame, catalog):
    readings, uncertain = parse_view(frame, catalog)
    ordered = {(entry.item.id, entry.recipe): entry for entry in readings}
    for view in frame.get("views", ()):
        enhanced, extra_uncertain = parse_view(view, catalog)
        uncertain.update(extra_uncertain)
        for entry in enhanced:
            index = entry.item.id, entry.recipe
            previous = ordered.get(index)
            if previous and not entry.recipe:
                average = entry.average if entry.average is not None else previous.average
                entry = Reading(entry.item, average, merge_offers(previous.offers, entry.offers))
            ordered[index] = entry
    for result in ordered.values():
        uncertain.discard(result.item.name)
    return tuple(ordered.values()), tuple(sorted(uncertain))


def merge_offers(original, enhanced):
    offers = dict(original)
    for size, price in enhanced:
        if price is not None or size not in offers:
            offers[size] = complete_price(offers.get(size), price)
    return tuple(sorted(offers.items()))


def complete_price(original, enhanced):
    if original is not None and enhanced is not None and original > enhanced:
        # Two OCR views of the same pixels can differ by a missing group.
        original_groups = f"{original:,}".split(",")
        enhanced_groups = f"{enhanced:,}".split(",")
        count = len(enhanced_groups)
        if original_groups[:count] == enhanced_groups or original_groups[-count:] == enhanced_groups:
            return original
    return enhanced
