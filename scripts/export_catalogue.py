"""Export a make/model catalogue from the scraped listings for the web app's seed.

Only make/model names and the vehicle types they appear under leave this repo; no ad content.

    python scripts/export_catalogue.py --db data/listings.sqlite --base <catalogue-base.json> --out <catalogue.json>
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

CATEGORY_TO_TYPE = {
    "cars": "car", "suvs": "suv", "vans": "van", "motorcycles": "motorcycle", "three-wheelers": "three-wheeler",
    "lorries": "lorry", "pickups": "pickup", "heavy-duties": "heavy-duty",
}


PLACEHOLDER_MAKES = ("other", "others", "unknown")


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def model_key(name: str) -> str:
    """Spacing/hyphen-insensitive identity: "C 200", "C200" and "C-200" are one model."""
    return slugify(name).replace("-", "")


def _display_name(spellings: Counter) -> str:
    """Most common spelling, preferring mixed-case ones; title-case if every spelling is all lower/upper case."""
    mixed = Counter({s: n for s, n in spellings.items() if not (s.islower() or s.isupper())})
    if mixed:
        return mixed.most_common(1)[0][0]
    top = spellings.most_common(1)[0][0]
    if top.isupper() and len(top) <= 4:  # acronyms such as CAT, DAF, IHI, MG
        return top
    return top.title()


def build_catalogue(rows: Iterable[tuple[str, str | None, str | None]], base: dict) -> dict:
    make_names: dict[str, Counter] = defaultdict(Counter)
    make_types: dict[str, set[str]] = defaultdict(set)
    model_names: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))

    for category, make, model in rows:
        vtype = CATEGORY_TO_TYPE.get(category)
        make = (make or "").strip()
        if not vtype or not make or slugify(make) in ("", *PLACEHOLDER_MAKES):
            continue
        mslug = slugify(make)
        make_names[mslug][make] += 1
        make_types[mslug].add(vtype)
        model = (model or "").strip()
        if model and model_key(model):
            model_names[mslug][model_key(model)][model] += 1

    makes: dict[str, dict] = {}
    for m in base.get("makes", []):
        makes[m["slug"]] = {"name": m["name"], "slug": m["slug"], "vehicleTypes": set(m.get("vehicleTypes", [])),
                            "models": {model_key(x["name"]): x["name"] for x in m.get("models", [])}}
    for mslug, spellings in make_names.items():
        entry = makes.setdefault(mslug, {"name": _display_name(spellings), "slug": mslug, "vehicleTypes": set(),
                                         "models": {}})
        entry["vehicleTypes"] |= make_types[mslug]
        for key, model_spellings in model_names[mslug].items():
            entry["models"].setdefault(key, _display_name(model_spellings))

    return {"makes": [
        {"name": e["name"], "slug": e["slug"], "vehicleTypes": sorted(e["vehicleTypes"]),
         "models": sorted(({"name": n, "slug": slugify(n)} for n in e["models"].values()), key=lambda x: x["slug"])}
        for _, e in sorted(makes.items())
    ]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=Path("data/listings.sqlite"))
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    base = json.loads(args.base.read_text(encoding="utf-8"))
    with sqlite3.connect(args.db) as conn:
        rows = conn.execute("SELECT category, make, model FROM listings").fetchall()
    catalogue = build_catalogue(rows, base)
    args.out.write_text(json.dumps(catalogue, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(catalogue['makes'])} makes, {sum(len(m['models']) for m in catalogue['makes'])} models -> {args.out}")


if __name__ == "__main__":
    main()
