"""Build frontend/assets/ AND service/assets/india_boundary_web.geojson (the boundary the map, the API and the AOI tools use) from the full-resolution state boundary file.

Usage: python tools/build_india_boundary_web.py /path/to/india-boundary.geojson [tolerance_deg]
The full file is ~20 MB / 870k points: too heavy for the browser (it is fetched on page load and read by the API), so it is simplified
(default 0.002 deg ~ 200 m, topology kept) and written with 5-decimal coordinates. Properties: st_name (as in the source), STATE (same, for older code), country.
"""
import json, sys
from pathlib import Path
from shapely.geometry import mapping, shape
from shapely.validation import make_valid

src = Path(sys.argv[1])
tol = float(sys.argv[2]) if len(sys.argv) > 2 else 0.002
outs = [Path(__file__).resolve().parents[1] / p for p in ("frontend/assets/india_boundary_web.geojson", "service/assets/india_boundary_web.geojson")]   # browser copy + API copy


def clean(g):
    g = shape(g)
    if not g.is_valid:
        g = make_valid(g)
    g = g.simplify(tol, preserve_topology=True)
    if g.geom_type == "GeometryCollection":      # make_valid can return extra lines/points: keep the polygons
        polys = [p for p in g.geoms if p.geom_type in ("Polygon", "MultiPolygon")]
        from shapely.ops import unary_union
        g = unary_union(polys)
    return g


def rnd(c):
    return [rnd(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 5), round(c[1], 5)]


doc = json.loads(src.read_text(encoding="utf-8"))
feats = []
for f in doc["features"]:
    g = clean(f["geometry"])
    if g.is_empty:
        continue
    m = mapping(g)
    name = (f.get("properties") or {}).get("st_name") or ""
    feats.append({"type": "Feature", "properties": {"st_name": name, "STATE": name, "country": "India"}, "geometry": {"type": m["type"], "coordinates": rnd(m["coordinates"])}})
for out in outs:
    out.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")), encoding="utf-8")
    print(f"{len(feats)} features -> {out} ({out.stat().st_size // 1024} KB)")
