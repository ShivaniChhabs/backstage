"""
seed.py — load the brief's seed data into Backstage
====================================================
Runs in-process against whatever database the environment points at:
SQLite (backstage.db) locally, or Neon when DATABASE_URL is set.
Every record goes through the same validation as the API, and is recorded
as created_by "seed". Safe to re-run: existing rows (matched by name, text
or ask) are skipped.

    python3 seed.py
"""

import app as backstage_app
from backstage import RuleError

USER = "seed"
MOCKUP_NOTE = "From the approved mockups (brief, Dec 2026)."

COLORS = [
    ("Olive", "#6B6B3A"), ("Cream", "#EFE6D2"), ("Cognac", "#8A4B2A"),
    ("Navy", "#1F2A44"), ("Camel", "#C19A6B"), ("Burgundy", "#6D1F2C"),
    ("Butter", "#F1DE9C"), ("Dove grey", "#A7A8AC"), ("Soft white", "#F7F5F0"),
    ("Wine", "#5C1A2B"), ("Cranberry", "#8C2F39"), ("Blush", "#E8C4C0"),
    ("Ecru", "#EDE6D6"), ("Breton navy", "#22304A"),
]

# (formula name, [(color name, ratio, role, fabric)], skip_line)
# Roles, fabrics and skip line only where an approved mockup gives them.
FORMULAS = [
    ("Olive", [
        ("Olive", 60, "skirt or trousers", "Suede, wool or cotton twill"),
        ("Cream", 30, "knit or top", "Chunky knit or ribbed cotton"),
        ("Cognac", 10, "belt, bag or boot", "Smooth or brushed leather"),
    ], "Olive satin next to matte cream. Shiny next to matte reads as two separate outfits."),
    ("Client Meeting", [("Navy", 60, None, None), ("Camel", 30, None, None),
                        ("Burgundy", 10, None, None)], None),
    ("Brunch", [("Butter", 60, None, None), ("Dove grey", 30, None, None),
                ("Soft white", 10, None, None)], None),
    ("Burgundy tonal", [("Wine", 50, None, None), ("Cranberry", 30, None, None),
                        ("Blush", 20, None, None)], None),
    ("Aqua Splash", [("Chocolate", 50, None, None), ("Ecru", 30, None, None),
                     ("Aqua Splash", 20, None, None)], None),
]

# (text, legend, sources). Verified per the brief; links still to be added.
FACTS = [
    ("A March 1858 French Navy regulation made the striped shirt part of the uniform: "
     "21 white stripes on the body, each twice as wide as the blue.", False,
     [{"label": "French Navy regulation of 27 March 1858"},
      {"label": "Royal Museums Greenwich"}]),
    ("The story that the 21 stripes stand for Napoleon's victories is a legend, "
     "not documented history.", True, []),
    ("During the First World War, Coco Chanel cut the sailor shirt shorter and sold it "
     "in her Deauville shop.", False, []),
    ("Sanzo Wada published Haishoku Soukan in 1933–34, later reworked by Seigensha as "
     "A Dictionary of Color Combinations with 348 combinations.", False, []),
    ("Sanzo Wada won the Academy Award for costume design for Gate of Hell (1953).", False, []),
    ("Pantone named Aqua Splash (14-4812) its 2027 Color of the Year on December 1, 2026.",
     False, []),
]

SERIES = [
    ("Color Formula", "1", "formula", "Ratio, fabric per color, and a skip line."),
    ("Style or Color History", "2", "history",
     "Journal layout, one fun fact, sources line."),
    ("Runway Reference", "3", "runway",
     "Two looks as notebook-paper breakdown cards plus a croquis template. "
     "Official photos only linked in the caption, never reposted."),
    ("Style Influence Code", "4", "influence", "Silhouette, fabrics, key pieces. Go subtle."),
    ("Weekly Challenge", "5", "play", "Shares turn 5 with Outfit Repeater; they alternate."),
    ("Outfit Repeater", "5", "repeater", "Closet rescue. Shares turn 5 with Weekly Challenge; they alternate."),
    ("Color of the Year", "Annual", "coty", "Early December, when Pantone announces."),
]


def _existing(table_id, key):
    lookup = backstage_app.make_lookup()
    return {r.get(key): rid for rid, r in lookup(table_id).items() if r.get(key)}


def _create(table_id, fields, counts):
    try:
        rec = backstage_app.create_record(table_id, fields, USER)
    except RuleError as e:
        raise SystemExit(f"Seed failed on {table_id} {fields}: {e}")
    counts[table_id] = counts.get(table_id, 0) + 1
    return rec["_id"]


def main():
    counts = {}

    colors = _existing("colors", "name")
    for name, hexv in COLORS:
        if name not in colors:
            colors[name] = _create("colors", {
                "name": name, "hex": hexv, "verified": True, "notes": MOCKUP_NOTE}, counts)
    if "Aqua Splash" not in colors:
        colors["Aqua Splash"] = _create("colors", {
            "name": "Aqua Splash", "hex": "#5FC3BF", "source": "Pantone close match",
            "verified": True,
            "notes": "Pantone 14-4812. Close match, not Pantone's official value; label it that way."},
            counts)
    if "Chocolate" not in colors:
        colors["Chocolate"] = _create("colors", {
            "name": "Chocolate", "verified": False,
            "notes": "Needed for the Aqua Splash formula. Hex not chosen yet."}, counts)

    formulas = _existing("formulas", "name")
    for name, parts, skip in FORMULAS:
        if name in formulas:
            continue
        items = []
        for cname, ratio, role, fabric in parts:
            item = {"color_id": colors[cname], "ratio": ratio}
            if role:
                item["role"] = role
            if fabric:
                item["fabric"] = fabric
            items.append(item)
        fields = {"name": name, "colors": items}
        if skip:
            fields["skip_line"] = skip
        formulas[name] = _create("formulas", fields, counts)

    facts = _existing("facts", "text")
    for text, legend, sources in FACTS:
        if text not in facts:
            fields = {"text": text, "verified": True, "legend": legend}
            if sources:
                fields["sources"] = sources
            facts[text] = _create("facts", fields, counts)

    series = _existing("series", "name")
    for name, day, tset, desc in SERIES:
        if name not in series:
            series[name] = _create("series", {
                "name": name, "rotation": day, "template_set": tset, "description": desc}, counts)

    # Gaps become Needs rows, never invented values.
    needs = _existing("needs", "ask")
    asks = [("Other", "Pick the chocolate hex for the Aqua Splash formula (50%), "
                      "then tick Chocolate as verified.")]
    for text, _, sources in FACTS:
        asks.append(("Fact check", f"Add source links for: {text}"))
    for ntype, ask in asks:
        if ask not in needs:
            _create("needs", {"type": ntype, "ask": ask}, counts)

    if counts:
        print("Seeded: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    else:
        print("Nothing to seed: everything is already there.")


if __name__ == "__main__":
    main()
