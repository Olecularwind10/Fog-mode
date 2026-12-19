"""Convert OSM platform outlines and pedestrian ways into demo routing graphs.

Platform access connectors are inferred by proximity and require verification.
Only OSM shared node IDs join mapped pedestrian ways. This is not a surveyed
accessibility network.
"""
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build_osm_graph(code, name, allowed_platforms):
    raw_code = "DR" if code == "DDR" else code
    path = ROOT / "data" / "osm" / f"{raw_code}.json"
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    elements = raw.get("elements", [])
    platforms, walks, unnumbered = {}, [], []
    for element in elements:
        tags = element.get("tags", {})
        if element["type"] != "way" or not element.get("geometry"):
            continue
        if tags.get("railway") == "platform":
            ref = tags.get("ref") or tags.get("name", "")
            ref = re.sub(r"(?i)^platforms?\s*(?:number|no\.?\s*)?\s*", "", ref)
            if not re.fullmatch(r"\d+[A-Za-z]?(?:\s*[;/,]\s*\d+[A-Za-z]?)*", ref):
                unnumbered.append(element)
                continue
            for number in re.split(r"\s*[;/,]\s*", ref):
                p = int(re.match(r"\d+", number).group())
                if p in allowed_platforms:
                    # Prefer the most detailed outline if duplicate refs exist.
                    if p not in platforms or len(element["geometry"]) > len(platforms[p]["geometry"]):
                        platforms[p] = element
        elif tags.get("highway") in {"footway", "path", "steps", "corridor", "elevator"}:
            if tags.get("access") not in {"private", "no"}:
                walks.append(element)
    inferred_numbers = False
    if code == "GHY" and not platforms:
        # OSM outlines here lack refs. Assign display-only identifiers and flag
        # them as inferred; these are not official platform numbers.
        ordered = sorted(unnumbered, key=lambda e: sum(p["lon"] for p in e["geometry"]) / len(e["geometry"]))
        platforms = {i: e for i, e in enumerate(ordered, 1)}
        inferred_numbers = bool(platforms)
    if len(platforms) < 2 or not walks:
        return None

    points = [p for e in [*platforms.values(), *walks] for p in e["geometry"]]
    lat0 = sum(p["lat"] for p in points) / len(points)
    lon0 = sum(p["lon"] for p in points) / len(points)
    scale_x = 111320 * math.cos(math.radians(lat0))
    def project(p):
        return ((p["lon"] - lon0) * scale_x, (lat0 - p["lat"]) * 111320)
    def distance(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    coords, nodes, edges = {}, {}, []
    def add_node(id, xy, label, kind, **extra):
        coords[id] = xy
        nodes[id] = {"id": id, "label": label, "type": kind, **extra}
    def add_edge(a, b, length, kind, free, source, inferred=False):
        if a == b:
            return
        wait = .15 if kind == "stairs" else 0
        edges.append({
            "id": f"{code}_OSM_{len(edges)}", "source": a, "target": b,
            "distance_m": round(length, 2), "walk_min": round(max(.01, length / 78 + wait), 4),
            "extra_min": wait, "step_free": free, "crowd_factor": 1.0,
            "kind": kind, "osm_source": source, "estimated": inferred,
        })
    walk_nodes = set()
    for way in walks:
        tags = way["tags"]
        ids, geom = way.get("nodes", []), way["geometry"]
        if len(ids) != len(geom):
            continue
        kind = "stairs" if tags["highway"] == "steps" else "footway"
        # A flat mapped way is modeled as step-free; accessibility is unverified.
        free = kind != "stairs" and tags.get("wheelchair") != "no"
        for nid, p in zip(ids, geom):
            key = "OSM_" + str(nid)
            add_node(key, project(p), kind.title(), kind)
            walk_nodes.add(key)
        for i in range(len(ids) - 1):
            a, b = "OSM_" + str(ids[i]), "OSM_" + str(ids[i + 1])
            add_edge(a, b, distance(coords[a], coords[b]), kind, free, f"way/{way['id']}")
    if not walk_nodes:
        return None

    for p, way in sorted(platforms.items()):
        xy = [project(v) for v in way["geometry"]]
        cx = sum(v[0] for v in xy) / len(xy)
        cy = sum(v[1] for v in xy) / len(xy)
        xx = sum((x-cx)**2 for x, y in xy)
        yy = sum((y-cy)**2 for x, y in xy)
        cross = sum((x-cx)*(y-cy) for x, y in xy)
        angle = .5 * math.atan2(2*cross, xx-yy)
        ux, uy = math.cos(angle), math.sin(angle)
        projections = [(x-cx)*ux + (y-cy)*uy for x, y in xy]
        lo, hi = min(projections), max(projections)
        ids = []
        for suffix, fraction in (("_FRONT", .15), ("", .5), ("_REAR", .85)):
            t = lo + (hi-lo)*fraction
            id = f"PF{p}{suffix}"
            point = (cx+t*ux, cy+t*uy)
            add_node(id, point, f"PF {p} {suffix.strip('_').title()}".strip(),
                     "platform" if not suffix else "platform_position", platform=str(p))
            ids.append(id)
            nearest = min(walk_nodes, key=lambda n: distance(point, coords[n]))
            gap = distance(point, coords[nearest])
            if gap <= 45:
                add_edge(id, nearest, gap, "access", True, f"way/{way['id']}", True)
        for a, b in zip(ids, ids[1:]):
            add_edge(a, b, distance(coords[a], coords[b]), "platform_walk", True,
                     f"way/{way['id']}", True)

    # Choose a connected default pair, preferring the usual PF 2 to PF 6 demo.
    adj = {}
    for e in edges:
        a, b = e["source"], e["target"]
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    def reachable(start):
        seen, todo = set(), [start]
        while todo:
            u = todo.pop()
            if u in seen:
                continue
            seen.add(u)
            todo.extend(adj.get(u, []))
        return seen
    pairs = [(a, b) for a in sorted(platforms) for b in sorted(platforms)
             if a != b and f"PF{b}" in reachable(f"PF{a}")]
    if not pairs:
        return None
    pair = (2, 6) if (2, 6) in pairs else max(pairs, key=lambda p: abs(p[1]-p[0]))
    # Fit geographic coordinates to the viewBox with equal scale on both axes.
    xs, ys = zip(*coords.values())
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    scale = min(860 / max(1, maxx-minx), 360 / max(1, maxy-miny))
    ox, oy = (920-(maxx-minx)*scale)/2, (420-(maxy-miny)*scale)/2
    for id, node in nodes.items():
        x, y = coords[id]
        node.update(x=round(ox+(x-minx)*scale, 2), y=round(oy+(y-miny)*scale, 2))
    return {
        "station_code": code, "station_name": name, "is_illustrative": True,
        "geometry_status": "osm_with_inferred_access", "distance_status": "estimated",
        "schematic_note": ("OSM outlines and paths with estimated platform access links. Lift availability and accessibility are unverified."
            + (" Platform labels are inferred placeholders, not verified numbers." if inferred_numbers else "")),
        "platform_number_status": "inferred" if inferred_numbers else "osm_tags_unverified",
        "source_urls": ["https://www.openstreetmap.org/copyright"],
        "osm_extract": raw_code, "osm_timestamp": raw.get("osm3s", {}).get("timestamp_osm_base"),
        "svg_viewbox": {"width": 920, "height": 420},
        "default_from_pf": str(pair[0]), "default_to_pf": str(pair[1]),
        "platforms": [str(p) for p in sorted(platforms)],
        "nodes": list(nodes.values()), "edges": edges,
    }
