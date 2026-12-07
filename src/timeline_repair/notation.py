"""Timeline notation: a compact, line-based text format (.timeline files).

Every line describes itself, so there are no sections and the order of lines is free:

    # comment
    @1900 E1                         event E1 happens in 1900
    @1950 E3 | Peja | Arben, Drita   optional place and people (after "|")
    E1 => E2                         E1 causes E2
    E4 ~> E1                         time travel: E4 sends something back to E1
    E4 !! E1                         E4 rules out E1 (both cannot happen)
    price drop E1 10                 permitted repair: drop event E1 for 10
    price cut E2 => E3 4             permitted repair: cut a causal link for 4
    price cut E4 ~> E1 5             permitted repair: cut the time travel for 5

Design choice: a repair without a price is not permitted, so the file states exactly
which repairs exist and the optimiser can never use a forbidden one.
"""
import json
import re
from pathlib import Path

_EVENT = re.compile(r"@(-?\d+)\s+([\w.-]+)\s*(?:\|\s*([^|]*?)\s*(?:\|\s*(.*))?)?$")
_LINK = re.compile(r"([\w.-]+)\s*(=>|~>|!!)\s*([\w.-]+)$")
_PRICE = re.compile(r"price\s+(drop\s+([\w.-]+)|cut\s+([\w.-]+)\s*(=>|~>)\s*([\w.-]+))\s+([\d.]+)$", re.I)


class NotationError(ValueError):
    """Raised with the line number when a .timeline file cannot be read."""


def parse_notation(text, name="timeline"):
    events, causes, travels, rules = {}, [], [], []
    drop_price, cut_price = {}, {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if m := _EVENT.match(line):
            year, eid, place, people = int(m.group(1)), m.group(2), m.group(3), m.group(4)
            events[eid] = {"id": eid, "timestamp": year, "location": place or "unknown",
                           "entities": [p.strip() for p in (people or "").split(",") if p.strip()]}
        elif m := _PRICE.match(line):
            price = float(m.group(6))
            if m.group(2):
                drop_price[m.group(2)] = price
            else:
                cut_price[(m.group(3), m.group(5))] = price
        elif m := _LINK.match(line):
            u, arrow, v = m.groups()
            {"=>": causes, "~>": travels, "!!": rules}[arrow].append((u, v))
        else:
            raise NotationError(f"line {lineno}: cannot read '{raw.strip()}'")

    used = [x for pair in causes + travels + rules + list(cut_price) for x in pair] + list(drop_price)
    for x in used:
        if x not in events:
            raise NotationError(f"event '{x}' is used but never declared with '@<year> {x}'")

    data = {"name": name, "events": [], "dependencies": [], "time_travel_operations": [], "constraints": []}
    for eid, e in events.items():
        data["events"].append({**e, "remove_cost": drop_price.get(eid, 0.0), "removable": eid in drop_price})
    for kind, pairs in (("causal", causes), ("time_travel_causal", travels)):
        for u, v in pairs:
            data["dependencies"].append({"source": u, "target": v, "kind": kind, "active": True,
                                         "can_disable": (u, v) in cut_price,
                                         "disable_cost": cut_price.get((u, v), 0.0)})
    for i, (u, v) in enumerate(travels, 1):
        data["time_travel_operations"].append({"id": f"TT{i}", "depart": u, "arrive": v,
                                               "block_cost": cut_price.get((u, v))})
    for p, q in rules:
        data["constraints"].append({"type": "excludes", "if_active": p, "excludes": q,
                                    "description": f"{p} rules out {q}"})
    return data


def load_timeline(path):
    """Read a timeline from .json (dataset format) or .timeline (notation above)."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    return parse_notation(text, name=path.stem)
