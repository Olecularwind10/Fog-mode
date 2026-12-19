# Station maps and transfer estimates

The demo includes Dadar Central (DR), Dadar Western (DDR), Thane (TNA), Pune (PUNE), Chennai Central (MAS), Kolkata (KOAA), Mathura (MTJ), New Delhi (NDLS), Nagpur (NGP) and Guwahati (GHY). Dadar has two railway codes. Kolkata here means KOAA, the Kolkata terminal. Howrah (HWH) is a separate station.

## Data quality

The graphs in `data/demo_station_graphs.json` are **illustrative**. The importer uses OpenStreetMap platform outlines and pedestrian ways where it can construct a connected example. It infers access links by proximity and estimates distances from geometry. These links can cross barriers or levels that the source does not describe. Accessibility and lift availability are unverified. Do not use the demo for real accessibility or wayfinding decisions.

Raw OSM extracts are in `data/osm/`. The graph's `geometry_status` identifies mapped outlines with inferred access or a simulated fallback. Guwahati's unnumbered outlines may receive placeholder platform labels. Dadar's two codes share a physical reference extract, with separate platform subsets. OSM platform references can be outdated or incomplete.

The [D’source workflow](https://www.dsource.in/tool/wayfinding-signages/map.html) is a visual reference for Dadar and Thane. Its diagrams are not embedded or redistributed here. No Google Maps imagery is included. All stations need verified platform access and accessibility information before operational use.

## Estimation

Each edge stores an estimated distance, an optional extra time and a base `walk_min`. New fixture edges use distance / 1.3 m/s / 60 plus the assumed stairs or lift wait. The existing decision engine applies profile pace, crowd and fog multipliers and navigation offsets. Front, middle and rear are schematic positions. They do not establish the actual coach direction on a train.

The map and Python router read the same JSON. The frontend previews routes locally using the same weighted shortest-path approach. The backend should pass `from_position` and `to_position` to `compute_route` and return those fields with its map response. Trip evaluation must also forward them. Live API integration depends on the backend implementing that contract.

## Updating the data

Run `python scripts/build_demo_station_graphs.py` to regenerate the demo fixtures from the checked-in extracts. The importer is in `scripts/import_osm_station_graphs.py`. The generator supplies a simulated fallback when mapped geometry is insufficient. For verified layouts, replace inferred access links with surveyed connections and record sources and verification dates.

`python scripts/fetch_station_osm.py DR` attempts to download nearby OpenStreetMap features for review. OSM coverage varies. This tool does not infer safe connections or automatically replace the fixtures. Overpass may be unavailable or rate limited. OSM data requires attribution and is subject to the [ODbL](https://www.openstreetmap.org/copyright).
