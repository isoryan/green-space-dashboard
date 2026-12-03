"""
Build the processed data for the green space dashboard.

HOW TO REFRESH THE DATA
-----------------------
1. Download the latest GeoJSON for each dataset from data.gov.sg and save it in
   data/raw/ with the same file name, replacing the old file:
     - NParks Parks and Nature Reserves
       https://data.gov.sg/datasets/d_77d7ec97be83d44f61b85454f844382f/view
       -> data/raw/NParks Parks and Nature Reserves.geojson
     - URA Amendment to Master Plan 2025 Rail Station Layer
       https://data.gov.sg/datasets/d_6f5107a8cf6c9a32439cffbfa9013423/view
       -> data/raw/URA Amendment to Master Plan 2025 Rail Station Layer.geojson
     - URA Master Plan 2025 Planning Area Boundary (No Sea)
       https://data.gov.sg/datasets/d_2cc750190544007400b2cfd5d7f53209/view
       -> data/raw/URA Master Plan 2025 Planning Area Boundary (No Sea).geojson
2. Update ACCESSED_DATE below, and review EXCLUDED_STATIONS (remove stations
   that have since opened) and the name tables.
3. From the repo folder, set up the environment once:
     python -m venv .venv
     .venv\\Scripts\\python -m pip install -r requirements.txt
4. Run:
     .venv\\Scripts\\python scripts\\build_data.py
   The script rewrites the .js files in data/processed/ and prints the
   station lists, merges, centre-shift flags and file sizes to check.
5. Update the "accessed on" date in index.html's footer to match.

All area and distance calculations use SVY21 (EPSG:3414), in metres.
"""

import json
import re
import sys
from pathlib import Path

import geopandas as gpd
import shapely
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"

GREEN_FILE = RAW / "NParks Parks and Nature Reserves.geojson"
STATION_FILE = RAW / "URA Amendment to Master Plan 2025 Rail Station Layer.geojson"
AREA_FILE = RAW / "URA Master Plan 2025 Planning Area Boundary (No Sea).geojson"

ACCESSED_DATE = "2 December 2026"

SVY21 = "EPSG:3414"
WGS84 = "EPSG:4326"
WALK_RADIUS_M = 800
QUAD_SEGS = 32            # 128-sided circle: 200.98 ha vs 201.06 ha for a true circle
MIN_PARK_HA = 0.1         # parks touching a circle by less than this are slivers
SHIFT_FLAG_M = 100

# Simplification tolerances in metres (Douglas-Peucker, topology preserving)
TOL_GREEN = 1.0           # all green space and the per-station clipped shapes
TOL_BASEMAP = 8.0         # planning-area boundaries
RING_TOL = 0.5            # 800 m ring outline
COORD_DECIMALS = 5        # about 1.1 m

# ---------------------------------------------------------------------------
# Stations not yet open (exact full names, after trimming). 44 in total.
# ---------------------------------------------------------------------------
EXCLUDED_STATIONS = [
    # Thomson-East Coast Line, waiting on nearby developments
    "MOUNT PLEASANT", "MARINA SOUTH", "FOUNDERS' MEMORIAL",
    # Jurong Region Line
    "BAHAR JUNCTION", "CHOA CHU KANG WEST", "CORPORATION", "ENTERPRISE",
    "GEK POH", "HONG KAH", "JURONG HILL", "JURONG PIER", "JURONG WEST",
    "NANYANG CRESCENT", "NANYANG GATEWAY", "PANDAN RESERVOIR",
    "PENG KANG HILL", "TAWAS", "TENGAH", "TENGAH PARK", "TENGAH PLANTATION",
    "TOH GUAN", "TUKANG",
    "BUKIT BATOK WEST", "JURONG TOWN HALL",
    # Cross Island Line Phase 1
    "AVIATION PARK", "LOYANG", "PASIR RIS EAST", "TAMPINES NORTH", "DEFU",
    "SERANGOON NORTH", "TAVISTOCK", "TECK GHEE",
    # Cross Island Line Punggol Extension and Phase 2
    "ELIAS", "RIVIERA", "TURF CITY", "MAJU", "WEST COAST",
    "JURONG LAKE DISTRICT",
    # Later
    "CHANGI TERMINAL 5", "DE1", "DE2", "NS6", "BRICKLAND", "BUKIT BROWN",
]
EXPECTED_EXCLUSIONS = 44

# Source names that refer to the same station: source name -> merged key
STATION_MERGES = {
    "PASIR RIS INTERCHANGE": "PASIR RIS",
}

# Display names that title case can't produce
STATION_DISPLAY_OVERRIDES = {
    "GARDEN BY THE BAY": "Gardens by the Bay",   # source typo
    "ONE NORTH": "one-north",
    "HARBOURFRONT": "HarbourFront",
    "MACPHERSON": "MacPherson",
    "RIVER VALLEY": "Fort Canning",              # Fort Canning's working name
}

# ---------------------------------------------------------------------------
# Park name tidying
# ---------------------------------------------------------------------------
PARK_ABBREVIATIONS = {
    "PK": "Park", "PG": "Playground", "OS": "Open Space", "RD": "Road",
    "AVE": "Avenue", "DR": "Drive", "JLN": "Jalan", "LOR": "Lorong",
    "PT": "Point", "GDNS": "Gardens", "FC": "Fitness Corner", "SG": "Sungei",
    "MT": "Mount", "ST": "St", "ST.": "St", "LN": "Lane", "BLK": "Block",
}
SMALL_WORDS = {"AND": "and", "AT": "at", "BY": "by", "THE": "the", "OF": "of"}
KEEP_UPPER = {"I", "II", "III", "HDB"}

# Whole-name overrides, applied to the raw (trimmed) name
PARK_NAME_OVERRIDES = {
    "HORTPARK": "HortPark",
    "ONE-NORTH PARK": "one-north Park",
    "OASIS@MULBERRY PK": "Oasis@Mulberry Park",
    "JLG: LAKESIDE GARDEN": "Lakeside Garden (Jurong Lake Gardens)",
    "HDB - COMPASSVALE LN (BLK 205B)": "Compassvale Lane (Block 205B)",
    "MT BATTEN RD/OLD AIRPORT RD OS": "Mountbatten Road/Old Airport Road Open Space",
    "TEACHER`S ESTATE PG": "Teacher's Estate Playground",
    "THE FOOTHILLS FORT CANNING PK": "Fort Canning Park",
    "MACPHERSON LINEAR PK": "MacPherson Linear Park",
    "MACRITCHIE RESERVOIR PK": "MacRitchie Reservoir Park",
}

# Parks split into parts in the source: merged display name for each part,
# matched on the tidied name with any bracketed text removed
PARK_PART_MERGES = [
    (r"^Ang Mo Kio Linear Park$", "Ang Mo Kio Linear Park"),
    (r"^Bishan-Ang Mo Kio Park$", "Bishan-Ang Mo Kio Park"),
    (r"^Bidadari (Park|Park Hillock|Park Memorial Garden|Park South)$", "Bidadari Park"),
    (r"^East Coast Park Area [A-H]\d?( Car Park)?$", "East Coast Park"),
    (r"^Kranji Reservoir Park [AB]$", "Kranji Reservoir Park"),
    (r"^Punggol Heritage Trail Phase \d$", "Punggol Heritage Trail"),
    (r"^Haig Walk( Extension)?$", "Haig Walk"),
    (r"^Sbg Lc .*$", "Singapore Botanic Gardens"),
]
# Bracketed suffixes that mean "part of Fort Canning Park"
FCP_SUFFIX = "(FCP)"


def title_word(word):
    up = word.upper()
    if up in PARK_ABBREVIATIONS:
        return PARK_ABBREVIATIONS[up]
    if up in KEEP_UPPER:
        return up
    if up in SMALL_WORDS:
        return SMALL_WORDS[up]
    # capitalise each hyphen/slash part, keep apostrophes lower ("Brook's")
    return re.sub(r"[A-Za-z]+(?:'[A-Za-z]+)?",
                  lambda m: m.group(0)[0].upper() + m.group(0)[1:].lower(), word)


def tidy_park_name(raw):
    name = " ".join(raw.split())
    if name in PARK_NAME_OVERRIDES:
        return PARK_NAME_OVERRIDES[name]
    if name.endswith(FCP_SUFFIX):
        return "Fort Canning Park"
    base = re.sub(r"\s*\(.*?\)\s*", " ", name).strip()   # drop bracketed parts
    words = base.split(" ")
    out = [title_word(w) for w in words]
    if out and out[0] in SMALL_WORDS.values():
        out[0] = out[0].capitalize()
    tidy = " ".join(out)
    for pattern, merged in PARK_PART_MERGES:
        if re.match(pattern, tidy):
            return merged
    return tidy


def station_display(key):
    if key in STATION_DISPLAY_OVERRIDES:
        return STATION_DISPLAY_OVERRIDES[key]
    return " ".join(title_word(w) if w.upper() not in SMALL_WORDS else w.lower()
                    for w in key.split(" "))


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------
SCALE = 10 ** COORD_DECIMALS


def encode_ring(coords):
    """Ring -> flat list of integers: first point in 1e-5 degrees, then deltas.
    The page decodes it with decodeRing() in index.html."""
    flat, px, py = [], 0, 0
    for x, y in coords:
        ix, iy = round(x * SCALE), round(y * SCALE)
        if flat and ix == px and iy == py:
            continue   # repeated point after rounding
        flat += [ix - px, iy - py]
        px, py = ix, iy
    return flat


def geom_json(geom):
    """Shapely (multi)polygon in WGS84 -> list of polygons, each a list of
    encoded rings. Outer rings run clockwise and holes anticlockwise, which is
    the winding d3-geo expects."""
    polys = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom]
    out = []
    for p in polys:
        if p.is_empty:
            continue
        p = orient(p, sign=-1.0)
        outer = encode_ring(p.exterior.coords)
        if len(outer) < 8:
            continue   # collapsed to fewer than 4 points after rounding (< ~1 m across)
        holes = [h for h in (encode_ring(r.coords) for r in p.interiors) if len(h) >= 8]
        out.append([outer] + holes)
    return out


def to_wgs84(geom):
    return gpd.GeoSeries([geom], crs=SVY21).to_crs(WGS84).iloc[0]


def polygonal(geom):
    """Keep only polygon parts (clipping can leave lines or points)."""
    if geom.is_empty:
        return MultiPolygon()
    if isinstance(geom, (Polygon, MultiPolygon)):
        return geom
    parts = [g for g in getattr(geom, "geoms", []) if isinstance(g, (Polygon, MultiPolygon))]
    return unary_union(parts) if parts else MultiPolygon()


def write_js(name, var, payload):
    path = OUT / name
    text = (f"// Generated by scripts/build_data.py. Do not edit by hand.\n"
            f"window.{var} = {json.dumps(payload, separators=(',', ':'), ensure_ascii=False)};\n")
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Stations
# ---------------------------------------------------------------------------
def build_stations():
    raw = gpd.read_file(STATION_FILE).to_crs(SVY21)
    mrt = raw[raw["RAIL_TYPE"] == "MRT"].copy()
    mrt["trimmed"] = mrt["NAME"].str.strip()

    names = set(mrt["trimmed"])
    excluded = set(EXCLUDED_STATIONS)
    assert len(EXCLUDED_STATIONS) == EXPECTED_EXCLUSIONS == len(excluded), \
        f"exclusion list should hold {EXPECTED_EXCLUSIONS} unique names"
    missing = sorted(excluded - names)
    assert not missing, f"excluded names not found in the station layer: {missing}"

    kept = mrt[~mrt["trimmed"].isin(excluded)].copy()
    kept["key"] = kept["trimmed"].map(lambda n: STATION_MERGES.get(n, n))
    kept["key"] = kept["key"].str.replace(r" INTERCHANGE$", "", regex=True)

    merges = {}
    for key, grp in kept.groupby("key"):
        sources = sorted(set(grp["NAME"]))
        if len(sources) > 1 or sources[0].strip() != key:
            merges[key] = sources

    stations, shifts = [], []
    for key, grp in kept.groupby("key"):
        merged = unary_union(list(grp.geometry))
        centre = merged.centroid
        if len(grp) > 1:
            parts = [(row["NAME"], row["GRND_LEVEL"], g.area, g.centroid.distance(centre))
                     for (_, row), g in zip(grp.iterrows(), grp.geometry)]
            biggest = max(p[3] for p in parts)
            shifts.append((key, len(grp), biggest, parts))
        stations.append({"key": key, "name": station_display(key), "centre": centre})

    return stations, sorted(excluded), merges, shifts


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    OUT.mkdir(parents=True, exist_ok=True)

    stations, excluded, merges, shifts = build_stations()
    names = [s["name"] for s in stations]
    assert len(names) == len(set(names)), "duplicate display names"

    # Green space: tidy names, then dissolve
    green = gpd.read_file(GREEN_FILE).to_crs(SVY21)
    green["geometry"] = green.geometry.make_valid()
    green["park"] = green["NAME"].map(tidy_park_name)
    park_map = sorted({(" ".join(n.split()), p) for n, p in zip(green["NAME"], green["park"])})
    green_union = unary_union(list(green.geometry))
    parks_by_name = green.dissolve(by="park")["geometry"]
    park_index = shapely.STRtree(list(parks_by_name.values))
    park_names = list(parks_by_name.index)

    circle_ha = None
    records, clipped_out, rings_out = [], {}, {}
    for s in stations:
        circle = s["centre"].buffer(WALK_RADIUS_M, quad_segs=QUAD_SEGS)
        circle_ha = circle.area / 10_000
        inside = polygonal(green_union.intersection(circle))
        green_ha = inside.area / 10_000

        touched = []
        for i in park_index.query(circle):
            ha = parks_by_name.iloc[i].intersection(circle).area / 10_000
            if ha >= MIN_PARK_HA:
                touched.append((ha, park_names[i]))
        touched.sort(reverse=True)

        sid = slug(s["name"])
        centre_ll = to_wgs84(s["centre"])
        # Same buffer as the calculation; vertices thinned within 0.5 m, which is
        # below the ~1 m coordinate rounding
        ring_ll = to_wgs84(circle.simplify(RING_TOL)).exterior
        rings_out[sid] = encode_ring(ring_ll.coords)
        if not inside.is_empty:
            simple = inside.simplify(TOL_GREEN, preserve_topology=True)
            clipped_out[sid] = geom_json(to_wgs84(simple))
        records.append({
            "id": sid,
            "name": s["name"],
            "lon": round(centre_ll.x, 6),
            "lat": round(centre_ll.y, 6),
            "ha": round(green_ha, 2),
            "pct": round(100 * green_ha / circle_ha, 2),
            "parks": [{"name": n, "ha": round(ha, 2)} for ha, n in touched],
        })

    # Percentile: share of the other stations with a strictly lower %
    n = len(records)
    for r in records:
        lower = sum(1 for o in records if o["pct"] < r["pct"])
        r["below"] = lower
        r["pctile"] = int(100 * lower / (n - 1))   # floored, never overstated
    records.sort(key=lambda r: r["name"])

    # All green space, simplified once for the map
    green_all = to_wgs84(green_union.simplify(TOL_GREEN, preserve_topology=True))

    # Base map: planning areas and island outline
    areas = gpd.read_file(AREA_FILE).to_crs(SVY21)
    areas["geometry"] = areas.geometry.make_valid().simplify(TOL_BASEMAP, preserve_topology=True)
    island = unary_union(list(areas.geometry)).buffer(0)
    area_features = [geom_json(g) for g in areas.to_crs(WGS84).geometry]

    meta = {
        "radiusM": WALK_RADIUS_M,
        "circleHa": round(circle_ha, 2),
        "stationCount": n,
        "accessed": ACCESSED_DATE,
        "coordScale": SCALE,
    }
    files = [
        write_js("stations.js", "STATIONS", {"meta": meta, "stations": records}),
        write_js("rings.js", "RINGS", rings_out),
        write_js("clipped.js", "CLIPPED", clipped_out),
        write_js("greenspace.js", "GREENSPACE", geom_json(green_all)),
        write_js("basemap.js", "BASEMAP",
                 {"areas": area_features, "island": geom_json(to_wgs84(island))}),
    ]

    # ------------------------------------------------------------------ report
    print(f"\nCircle area: {circle_ha:.2f} ha ({QUAD_SEGS * 4}-sided buffer, r = {WALK_RADIUS_M} m)")
    print(f"\nSTATIONS KEPT ({n}):")
    for r in records:
        print(f"  {r['name']:<24} {r['pct']:6.2f}%  {r['ha']:6.2f} ha  more than {r['pctile']}%")
    print(f"\nSTATIONS EXCLUDED ({len(excluded)}):")
    print("  " + ", ".join(excluded))
    print("\nMERGES / RENAMES (source names -> display name):")
    for key, sources in sorted(merges.items()):
        print(f"  {sources} -> {station_display(key)}")
    for key, disp in STATION_DISPLAY_OVERRIDES.items():
        print(f"  override: {key} -> {disp}")
    print(f"\nMULTI-OUTLINE STATIONS (distance from merged centre to each outline's centre; flag > {SHIFT_FLAG_M} m):")
    for key, count, biggest, parts in sorted(shifts, key=lambda x: -x[2]):
        flag = "  <-- FLAG" if biggest > SHIFT_FLAG_M else ""
        print(f"  {station_display(key):<22} {count} outlines, max {biggest:5.0f} m{flag}")
        for name, level, area, dist in parts:
            print(f"      {name!r:<28} {level:<12} {area:8.0f} m2  {dist:5.0f} m")
    print("\nPARK NAME MAPPING (source -> display):")
    for raw_name, tidy in park_map:
        print(f"  {raw_name} -> {tidy}")
    print("\nFILE SIZES:")
    for f in files:
        print(f"  {f.relative_to(ROOT)}  {f.stat().st_size / 1024:7.1f} KB")


if __name__ == "__main__":
    sys.exit(main())
