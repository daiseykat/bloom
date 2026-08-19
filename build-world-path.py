#!/usr/bin/env python3
"""
build-world-path.py — regenerate WORLD_PATH in index.html

Why this script exists: the original geometry was produced by simplifying each
country separately. Two countries sharing a border each got their own set of
vertices for that border, the two lines drifted apart, and the gap between them
showed as a sliver of open sea. There were 110 of them.

The fix is a SHARED-ARC topology. TopoJSON splits every boundary into arcs,
notices that a border is one arc used by two countries, and simplifies that arc
ONCE. Both neighbours then draw the identical line, so no gap is possible — at
any tolerance, including very aggressive ones.

    pip install geopandas==0.14.4 topojson shapely
    python3 build-world-path.py            # prints the path, verifies 0 slivers

TOLERANCE is the only dial. Lower = more vertices = smoother coastlines.
The 110m source contains 9,723 points in total, so ~7,500 is about 78% of
everything available; below ~0.08 there is nothing left to recover and only a
finer source (Natural Earth 50m) would help.

Coordinate space matches the site exactly: x = (lon+180)*10, y = (90-lat)*10,
rounded to integers. Keep it that way or every flower lands in the wrong place.
"""
import gzip, warnings
import geopandas as gpd, topojson
from shapely.geometry import Polygon
from shapely.ops import unary_union

warnings.filterwarnings("ignore")

TOLERANCE = 0.12          # degrees
MIN_ISLAND_AREA = 0.0     # sq degrees; 0 keeps every island the source has

g = gpd.read_file(gpd.datasets.get_path("naturalearth_lowres"))
g = g[g["name"] != "Antarctica"]          # the map's inhabited band stops above it

topo = topojson.Topology(g, prequantize=False)
simplified = topo.toposimplify(TOLERANCE).to_gdf()

rings = []
for geom in simplified.geometry:
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    for p in polys:
        if p.area < MIN_ISLAND_AREA:
            continue
        pts = [(round((x + 180) * 10), round((90 - y) * 10)) for x, y in p.exterior.coords]
        ded = [pts[0]]                     # rounding can collide adjacent vertices
        for q in pts[1:]:
            if q != ded[-1]:
                ded.append(q)
        if len(ded) >= 4:
            rings.append(ded)

parts = []
for r in rings:
    x0, y0 = r[0]
    s, px, py = f"M{x0} {y0}", x0, y0
    for x, y in r[1:]:
        s += f"l{x - px} {y - py}"
        px, py = x, y
    parts.append(s + "Z")
path = " ".join(parts)

# --- the check that matters: union the rings and look for holes -------------
polys = []
for r in rings:
    p = Polygon(r)
    if not p.is_valid:
        p = p.buffer(0)
    if not p.is_empty:
        polys.append(p)
u = unary_union(polys)
geoms = list(u.geoms) if u.geom_type == "MultiPolygon" else [u]
holes = sorted((Polygon(i).area for gg in geoms for i in gg.interiors), reverse=True)
slivers = [a for a in holes if a < 30]

print(f"rings {len(rings)}   points {sum(len(r) for r in rings)}")
print(f"raw {len(path)/1024:.1f} KB   gzipped {len(gzip.compress(path.encode()))/1024:.1f} KB")
print(f"holes {len(holes)} -> {[round(a, 1) for a in holes]}")
print(f"SLIVERS (area < 30, i.e. not real water): {len(slivers)}   must be 0")
if slivers:
    raise SystemExit("FAILED: borders are not meeting — do not ship this")
print("\nthe single large hole is the Caspian Sea, which is correct\n")

open("world-path.txt", "w").write(path)
print("written to world-path.txt — paste into index.html as WORLD_PATH")
