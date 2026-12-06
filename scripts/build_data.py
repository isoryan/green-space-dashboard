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
     - URA Master Plan 2025 Land Use Layer (2025 Amendment)
       https://data.gov.sg/datasets/d_7a03324bed531cdff76a16239b0e84e1/view
       -> data/raw/URA Land Use Layer (2025 Amendment).geojson
       This file is about 190 MB, too big for GitHub (100 MB limit), so it is
       listed in .gitignore. When it is present, this script extracts its
       "PARK" zones into the small committed file
       data/raw/URA Land Use Layer (2025 Amendment) - PARK only.geojson
       and builds from that extract. Without the full file, the script uses
       the existing extract. So after re-downloading the full file, just run
       the script (step 4) and commit the regenerated extract.
2. Update ACCESSED_DATE below, and review EXCLUDED_STATIONS (remove stations
   that have since opened) and the name tables. Check the URA Park patches
   listed in _working/ura_park_check.txt and add any that aren't real parks
   yet (e.g. still under development) to EXCLUDED_URA_PARKS.
3. From the repo folder, set up the environment once:
     python -m venv .venv
     .venv\\Scripts\\python -m pip install -r requirements.txt
4. Run:
     .venv\\Scripts\\python scripts\\build_data.py
   The script rewrites the .js files in data/processed/ and prints the
   station lists, merges, centre-shift flags and file sizes to check, and
   writes _working/ura_park_check.txt.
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
LANDUSE_FULL = RAW / "URA Land Use Layer (2025 Amendment).geojson"   # not committed
LANDUSE_PARKS = RAW / "URA Land Use Layer (2025 Amendment) - PARK only.geojson"
PATCH_REPORT = ROOT / "_working" / "ura_park_check.txt"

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
# URA Master Plan "PARK" zones: the second green-space source
# ---------------------------------------------------------------------------
# Zoning includes some parks that are planned but not built yet. List their
# OBJECTIDs here (see _working/ura_park_check.txt) to leave them out.
#
# Patches checked against satellite imagery and street maps (December 2026).
# Rule used: Kept: land you can walk into, or land continuous with a park's
# grounds. Excluded: stand-alone land with no paths, especially land cut off
# from the nearest park by a road.
# Reviewed and kept: 609506, 679798, 583597, 577494, 641836, 610038, 651426,
# 577493, 684587, 631419, 675682.
EXCLUDED_URA_PARKS = [
    599303,   # undeveloped forest north of Bukit Batok, no paths
    604027,   # not park land; next to Bukit Gombak camp
    643226,   # inaccessible forest west of Springleaf station
    611216,   # inaccessible forest north-west of Springleaf station
    600445,   # no paths; separated from Bukit Batok Nature Park by Lorong Sesuai
]

# URA zones have no names. Name a zone here ({OBJECTID: display name}) and it
# is listed in the callout like an NParks park; if the name matches an NParks
# park name exactly (e.g. "Bukit Batok Town Park"), the two are merged into
# one entry. Unnamed URA park land is reported as one figure ("plus X ha of
# other land zoned as park").
URA_PARK_NAMES = {
    # Gardens by the Bay: the zones containing Bay South (1.2816, 103.8636)
    # and Bay East (1.2882, 103.8716)
    631419: "Gardens by the Bay",
    675682: "Gardens by the Bay",
    651426: "Bedok Reservoir Park",      # merges with the NParks park
    610038: "Bukit Batok Nature Park",   # merges with the NParks park
    577493: "Old Holland Field",
}
OTHER_PARK_MIN_HA = 0.1   # smaller unnamed URA park area isn't mentioned
PATCH_CHECK_HA = 1.0      # URA-only patches this big inside a circle are listed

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
def extract_ura_parks():
    """Copy the PARK zones from the full land use file into the small extract,
    keeping every attribute. Skipped if the full file isn't present."""
    if not LANDUSE_FULL.exists():
        print(f"Full land use file not found; using the existing extract {LANDUSE_PARKS.name}")
        return
    parks = gpd.read_file(LANDUSE_FULL, where="LU_DESC = 'PARK'")
    parks.to_file(LANDUSE_PARKS, driver="GeoJSON")
    print(f"Extracted {len(parks)} PARK features from {LANDUSE_FULL.name} "
          f"-> {LANDUSE_PARKS.name} ({LANDUSE_PARKS.stat().st_size / 1024:.0f} KB)")


def load_ura_parks():
    ura = gpd.read_file(LANDUSE_PARKS).to_crs(SVY21)
    assert (ura["LU_DESC"] == "PARK").all(), "extract should hold PARK zones only"
    missing = sorted(set(EXCLUDED_URA_PARKS) - set(ura["OBJECTID"]))
    assert not missing, f"EXCLUDED_URA_PARKS not found in the extract: {missing}"
    ura = ura[~ura["OBJECTID"].isin(EXCLUDED_URA_PARKS)].copy()
    ura["geometry"] = ura.geometry.make_valid().map(polygonal)
    return ura


def named_ura_parks(ura, nparks_union):
    """{display name: the named URA zones' land that isn't already NParks land}"""
    clash = sorted(set(URA_PARK_NAMES) & set(EXCLUDED_URA_PARKS))
    assert not clash, f"OBJECTIDs both named and excluded: {clash}"
    missing = sorted(set(URA_PARK_NAMES) - set(ura["OBJECTID"]))
    assert not missing, f"URA_PARK_NAMES OBJECTIDs not found in the extract: {missing}"
    named = {}
    for oid, name in URA_PARK_NAMES.items():
        named.setdefault(name, []).append(ura.loc[ura["OBJECTID"] == oid, "geometry"].iloc[0])
    return {name: polygonal(unary_union(geoms).difference(nparks_union))
            for name, geoms in named.items()}


def nearest_green(centre, green, ura):
    """For a station with no green space in its circle: distance (m) from the
    station's centre point to the nearest edge of the scored green layer, and
    which feature that edge belongs to. All NParks parks and named URA zones
    count; unnamed URA zones under OTHER_PARK_MIN_HA (slivers) are skipped.
    NParks land wins a tie, since URA land overlapping NParks land is counted
    as NParks land."""
    np_dist = green.geometry.distance(centre)
    eligible = ura[ura["OBJECTID"].isin(URA_PARK_NAMES) |
                   (ura.geometry.area / 10_000 >= OTHER_PARK_MIN_HA)]
    ura_dist = eligible.geometry.distance(centre)
    if np_dist.min() <= ura_dist.min() + 0.5:
        row = green.loc[np_dist.idxmin()]
        return np_dist.min(), row["park"], "NParks", None
    row = eligible.loc[ura_dist.idxmin()]
    oid = int(row["OBJECTID"])
    return ura_dist.min(), URA_PARK_NAMES.get(oid), "URA", oid


def write_patch_check(ura, nparks_union, stations_geo):
    """List URA Park patches not covered by NParks that put >= PATCH_CHECK_HA
    inside at least one station's circle."""
    tree = shapely.STRtree([c for _, c in stations_geo])
    rows = []
    for _, r in ura.iterrows():
        cand = tree.query(r.geometry)
        if not len(cand):
            continue
        uncovered = r.geometry.difference(nparks_union)
        if uncovered.is_empty:
            continue
        hits = []
        for i in cand:
            name, circle = stations_geo[i]
            ha = uncovered.intersection(circle).area / 10_000
            if ha >= 0.05:
                hits.append((ha, name, circle))
        if not hits or max(h[0] for h in hits) < PATCH_CHECK_HA:
            continue
        hits.sort(reverse=True)
        part = polygonal(uncovered.intersection(unary_union([h[2] for h in hits])))
        c = part.centroid if part.contains(part.centroid) else part.representative_point()
        c_ll = to_wgs84(c)
        rows.append({
            "id": int(r["OBJECTID"]),
            "max_ha": hits[0][0],
            "patch_ha": uncovered.area / 10_000,
            "zone_ha": r.geometry.area / 10_000,
            "stations": [(n, ha) for ha, n, _ in hits],
            "lat": c_ll.y, "lon": c_ll.x,
            "name": URA_PARK_NAMES.get(int(r["OBJECTID"])),
        })
    rows.sort(key=lambda x: -x["max_ha"])
    lines = [
        "URA Master Plan 2025 'PARK' zones not covered by NParks land, with at least",
        f"{PATCH_CHECK_HA:g} ha inside one or more stations' 800 m circles. Check each one; add the",
        "OBJECTID of any that isn't a real, open park yet to EXCLUDED_URA_PARKS in",
        "scripts/build_data.py, then rerun the build.",
        "",
        "ha in circle = the part of the zone outside NParks land that lies inside that",
        "station's circle. Centre = centre of that part (for zones in several circles,",
        "of the part inside any of them).",
        f"Currently excluded: {EXCLUDED_URA_PARKS or 'none'}",
        f"{len(rows)} patches.",
        "",
    ]
    for k, x in enumerate(rows, 1):
        tag = f"  [named: {x['name']}]" if x["name"] else ""
        lines.append(f"{k}. OBJECTID {x['id']}{tag}")
        lines.append("   Stations (ha in circle): " +
                     "; ".join(f"{n} {ha:.1f} ha" for n, ha in x["stations"]))
        lines.append(f"   Zone {x['zone_ha']:.1f} ha in total, of which {x['patch_ha']:.1f} ha is outside NParks land")
        lines.append(f"   Centre: {x['lat']:.5f}, {x['lon']:.5f}")
        lines.append(f"   https://www.google.com/maps/search/?api=1&query={x['lat']:.5f},{x['lon']:.5f}")
        lines.append("")
    PATCH_REPORT.parent.mkdir(exist_ok=True)
    PATCH_REPORT.write_text("\n".join(lines), encoding="utf-8")
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    extract_ura_parks()

    stations, excluded, merges, shifts = build_stations()
    names = [s["name"] for s in stations]
    assert len(names) == len(set(names)), "duplicate display names"

    # Green space: tidy names, then dissolve
    green = gpd.read_file(GREEN_FILE).to_crs(SVY21)
    green["geometry"] = green.geometry.make_valid()
    green["park"] = green["NAME"].map(tidy_park_name)
    park_map = sorted({(" ".join(n.split()), p) for n, p in zip(green["NAME"], green["park"])})
    nparks_union = unary_union(list(green.geometry))

    # URA Park zones; scored green space is the union of both sources
    ura = load_ura_parks()
    ura_union = unary_union(list(ura.geometry))
    ura_only = ura_union.difference(nparks_union)
    green_union = unary_union([nparks_union, ura_union])

    # Named parks for the callout: NParks parks, plus named URA land (merged
    # into the NParks park of the same name, if there is one)
    parks_geom = dict(green.dissolve(by="park")["geometry"])
    ura_named = named_ura_parks(ura, nparks_union)
    ura_merged = sorted(n for n in ura_named if n in parks_geom)
    for name, geom in ura_named.items():
        parks_geom[name] = unary_union([parks_geom[name], geom]) if name in parks_geom else geom
    park_names = list(parks_geom)
    park_geoms = [parks_geom[n] for n in park_names]
    park_index = shapely.STRtree(park_geoms)
    ura_named_all = unary_union(list(ura_named.values())) if ura_named else Polygon()

    circle_ha = None
    records, clipped_out, rings_out, stations_geo, nparks_pct = [], {}, {}, [], {}
    nearest_rows = []
    for s in stations:
        circle = s["centre"].buffer(WALK_RADIUS_M, quad_segs=QUAD_SEGS)
        circle_ha = circle.area / 10_000
        inside = polygonal(green_union.intersection(circle))
        green_ha = inside.area / 10_000

        touched = []
        for i in park_index.query(circle):
            ha = park_geoms[i].intersection(circle).area / 10_000
            if ha >= MIN_PARK_HA:
                touched.append((ha, park_names[i]))
        touched.sort(reverse=True)
        # Unnamed URA park land: URA-only land minus the named URA land
        other_ha = (ura_only.intersection(circle).area -
                    ura_named_all.intersection(circle).area) / 10_000
        other_ha = other_ha if other_ha >= OTHER_PARK_MIN_HA else 0
        stations_geo.append((s["name"], circle))
        nparks_pct[s["name"]] = 100 * nparks_union.intersection(circle).area / circle.area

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
            "otherHa": round(other_ha, 1),
        })
        # No green space in the circle: record the nearest green space instead
        if records[-1]["pct"] == 0:
            dist, near_name, source, oid = nearest_green(s["centre"], green, ura)
            records[-1]["nearestKm"] = round(dist / 1000, 1)
            if near_name:
                records[-1]["nearestName"] = near_name
            nearest_rows.append((s["name"], dist, near_name, source, oid))

    # Percentile: share of the other stations with a strictly lower %
    n = len(records)
    for r in records:
        lower = sum(1 for o in records if o["pct"] < r["pct"])
        r["below"] = lower
        r["pctile"] = int(100 * lower / (n - 1))   # floored, never overstated
    records.sort(key=lambda r: r["name"])

    patches = write_patch_check(ura, nparks_union, stations_geo)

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
    by_name = {r["name"]: r for r in records}
    pcts = sorted(r["pct"] for r in records)
    med = (pcts[(n - 1) // 2] + pcts[n // 2]) / 2
    old = sorted(nparks_pct.values())
    old_med = (old[(n - 1) // 2] + old[n // 2]) / 2
    print("\nURA PARK ZONES:")
    print(f"  {len(ura)} PARK features used ({len(EXCLUDED_URA_PARKS)} excluded), "
          f"{ura_union.area / 1e4:,.0f} ha; {ura_only.area / 1e4:,.0f} ha not already NParks land")
    print(f"  Named URA zones: {URA_PARK_NAMES}")
    print(f"  Named URA land merged with an NParks park of the same name: {ura_merged or 'none'}")
    print(f"  Patch check: {len(patches)} patches >= {PATCH_CHECK_HA:g} ha -> {PATCH_REPORT.relative_to(ROOT)}")
    print("\nSANITY CHECK (NParks only -> NParks + URA Park; your rough figure):")
    print(f"  median            {old_med:5.1f}% -> {med:5.1f}%   (about 4.8%)")
    print(f"  stations at 0%    {sum(v == 0 for v in old):5d}  -> {sum(v == 0 for v in pcts):5d}    (about 7)")
    print(f"  stations under 2% {sum(v < 2 for v in old):5d}  -> {sum(v < 2 for v in pcts):5d}    (about 30)")
    for name, rough in [("Gardens by the Bay", 29), ("Bayfront", 22), ("Marina Bay", 7), ("Hume", 57.6),
                        ("Bukit Gombak", 24), ("Springleaf", 30), ("Bukit Batok", 3.6)]:
        print(f"  {name:<17} {nparks_pct[name]:5.1f}% -> {by_name[name]['pct']:5.1f}%   (about {rough}%)")
    print("  Stations at 0%: " + ", ".join(r["name"] for r in records if r["pct"] == 0))
    print("\nNEAREST GREEN SPACE (stations at 0%; straight line from the station's centre")
    print("point to the nearest edge of the scored green layer, in SVY21).")
    print(f"Unnamed URA Park zones under {OTHER_PARK_MIN_HA:g} ha are skipped; named URA zones and")
    print("all NParks parks count whatever their size.")
    for name, dist, near_name, source, oid in sorted(nearest_rows):
        src = f"URA OBJECTID {oid}" if source == "URA" else "NParks"
        print(f"  {name:<16} {dist / 1000:4.1f} km ({dist:6.0f} m)  {near_name or 'unnamed':<32} {src}")
    print("\nFILE SIZES:")
    for f in files:
        print(f"  {f.relative_to(ROOT)}  {f.stat().st_size / 1024:7.1f} KB")


if __name__ == "__main__":
    sys.exit(main())
