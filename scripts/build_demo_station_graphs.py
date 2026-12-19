"""Build routing fixtures from OSM extracts, with illustrative fallbacks.

Platform access links, distances and accessibility require verification.
D'source diagrams are referenced for context and are not redistributed.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = "https://www.dsource.in/tool/wayfinding-signages/map.html"
# Code, name, sample platforms, assumed distance between platform rows (m).
STATIONS = [
    ("DR", "Dadar Central", list(range(8, 15)), 19),
    ("DDR", "Dadar Western", list(range(1, 8)), 19),
    ("TNA", "Thane", list(range(1, 7)), 17),
    ("PUNE", "Pune Junction", list(range(1, 7)), 18),
    ("MAS", "Chennai Central", list(range(1, 7)), 20),
    ("KOAA", "Kolkata", list(range(1, 7)), 18),
    ("MTJ", "Mathura Junction", list(range(1, 7)), 16),
    ("NDLS", "New Delhi", list(range(1, 17)), 20),
    ("NGP", "Nagpur Junction", list(range(1, 7)), 18),
    ("GHY", "Guwahati", list(range(1, 7)), 17),
]


def make_graph(code, name, platforms, spacing):
    nodes, edges = [], []
    # Compress rows in the drawing; coordinates are schematic, never metres.
    ys = {p: round(45 + i * 340 / max(1, len(platforms) - 1), 2)
          for i, p in enumerate(platforms)}
    def node(id, label, kind, x, y, platform=None):
        item = {"id": id, "label": label, "type": kind, "x": x, "y": y}
        if platform is not None:
            item["platform"] = str(platform)
        nodes.append(item)

    def edge(a, b, distance, free, kind, wait=0):
        edges.append({
            "id": f"{code}_E{len(edges)}", "source": a, "target": b,
            "distance_m": distance, "extra_min": wait,
            "walk_min": round(distance / 1.3 / 60 + wait, 4),
            "step_free": free, "crowd_factor": 1.0, "kind": kind,
            "estimated": True,
        })

    for p in platforms:
        y = ys[p]
        for suffix, x, label, kind in [
            ("FRONT", 75, "Front", "platform_position"),
            ("STAIRS", 265, "Stairs", "stairs"),
            ("", 460, "Middle", "platform"),
            ("LIFT", 665, "Lift", "lift"),
            ("REAR", 845, "Rear", "platform_position"),
        ]:
            nid = f"PF{p}" + (f"_{suffix}" if suffix else "")
            node(nid, f"PF {p} · {label}", kind, x, y, p)
        edge(f"PF{p}_FRONT", f"PF{p}_STAIRS", 55, True, "platform_walk")
        edge(f"PF{p}_STAIRS", f"PF{p}", 55, True, "platform_walk")
        edge(f"PF{p}", f"PF{p}_LIFT", 55, True, "platform_walk")
        edge(f"PF{p}_LIFT", f"PF{p}_REAR", 55, True, "platform_walk")
    for a, b in zip(platforms, platforms[1:]):
        edge(f"PF{a}_STAIRS", f"PF{b}_STAIRS", spacing, False, "stairs", .35)
        edge(f"PF{a}_LIFT", f"PF{b}_LIFT", spacing + 8, True, "lift", .65)
    return {
        "station_code": code, "station_name": name, "is_illustrative": True,
        "schematic_note": "Simulated connections and distances. Verify signage and lift availability on site.",
        "source_urls": [REFERENCE] if code in {"DR", "DDR", "TNA"} else [],
        "geometry_status": "simulated", "distance_status": "assumed",
        "default_from_pf": str(platforms[0] if code == "DR" else 2),
        "default_to_pf": str(platforms[-1] if code == "DR" else 6),
        "svg_viewbox": {"width": 920, "height": 420},
        "platforms": [str(p) for p in platforms], "nodes": nodes, "edges": edges,
    }


def existing_new_delhi_graph():
    """Keep the team's NDLS topology and add assumed coach-position spurs."""
    legacy = json.loads((ROOT / "data" / "stations.json").read_text(encoding="utf-8"))
    graph = next(s for s in legacy["stations"] if s["station_code"] == "NDLS")
    graph["geometry_status"] = "existing_illustrative"
    graph["distance_status"] = "assumed"
    graph["source_urls"] = []
    for edge in graph["edges"]:
        edge["distance_m"] = round(edge["walk_min"] * 78, 1)
        edge["estimated"] = True
    for platform in [n for n in graph["nodes"] if n["type"] == "platform"]:
        for suffix, dx in (("FRONT", -90), ("REAR", 90)):
            nid = platform["id"] + "_" + suffix
            graph["nodes"].append({
                "id": nid, "label": platform["label"] + " · " + suffix.title(),
                "type": "platform_position", "platform": platform["platform"],
                "x": platform["x"] + dx, "y": platform["y"],
            })
            graph["edges"].append({
                "id": "NDLS_POS_" + nid, "source": platform["id"], "target": nid,
                "walk_min": round(45 / 78, 4), "distance_m": 45, "step_free": True,
                "crowd_factor": 1.0, "kind": "platform_walk", "estimated": True,
            })
    return graph


if __name__ == "__main__":
    from import_osm_station_graphs import build_osm_graph
    graphs = []
    for args in STATIONS:
        mapped = build_osm_graph(args[0], args[1], args[2])
        graph = mapped or (existing_new_delhi_graph() if args[0] == "NDLS" else make_graph(*args))
        print(args[0], graph["geometry_status"])
        graphs.append(graph)
    output = {"schema_version": "1.0", "is_illustrative": True,
              "note": "OSM outlines where available; platform access and accessibility are unverified.",
              "stations": graphs}
    (ROOT / "data" / "demo_station_graphs.json").write_text(
        json.dumps(output, indent=2) + "\n", encoding="utf-8")
