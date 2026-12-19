"""Render original station wayfinding posters from checked-in OSM extracts.

Usage: python scripts/render_station_posters.py
Requires Pillow. Platform numbering and access information remain unverified.
"""
import math
import re
from pathlib import Path

import json
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "station_maps"
FONT_DIR = Path("C:/Windows/Fonts")
S = 2
W, H = 820, 1040
STATIONS = [
    ("DR", "Dadar", "दादर", "DR / DDR"),
    ("TNA", "Thane", "ठाणे", "TNA"),
    ("PUNE", "Pune Junction", "पुणे जंक्शन", "PUNE"),
    ("MAS", "Chennai Central", "சென்னை சென்ட்ரல்", "MAS"),
    ("KOAA", "Kolkata", "কলকাতা", "KOAA"),
    ("MTJ", "Mathura Junction", "मथुरा जंक्शन", "MTJ"),
    ("NDLS", "New Delhi", "नई दिल्ली", "NDLS"),
    ("NGP", "Nagpur Junction", "नागपूर जंक्शन", "NGP"),
    ("GHY", "Guwahati", "গুৱাহাটী", "GHY"),
]
INK = "#112A46"
MUTED = "#52677d"
GROUND = "#e6e3df"
PLATFORM = "#515a65"
BRIDGE = "#b6aedb"
GOLD = "#f4c746"
PALETTE = ["#175c84", "#a23d76", "#a65416", "#277352", "#5c4d91"]


def font(size, bold=False, local=False):
    names = (["Nirmala.ttc", "NotoSansBengali-Regular.ttf", "NotoSansTamil-Regular.ttf"]
             if local else ["segoeuib.ttf" if bold else "segoeui.ttf", "DejaVuSans.ttf"])
    for name in names:
        for path in (FONT_DIR / name, Path(name)):
            try:
                return ImageFont.truetype(str(path), round(size*S))
            except OSError:
                pass
    return ImageFont.load_default(size=round(size*S))


def numbers(tags):
    ref = tags.get("ref") or tags.get("name", "")
    ref = re.sub(r"(?i)^platforms?\s*(?:number|no\.?\s*)?\s*", "", ref)
    if re.fullmatch(r"\d+[A-Za-z]?(?:\s*[;/,\-]\s*\d+[A-Za-z]?)*", ref):
        return re.split(r"\s*[;/,\-]\s*", ref)
    return []


def render(code, name, local_name, display_code):
    override = OUT / "sources" / f"{code}.json"
    source = override if override.exists() else ROOT / "data" / "osm" / f"{code}.json"
    raw = json.loads(source.read_text(encoding="utf-8"))
    elements = raw["elements"]
    platforms = [e for e in elements if e["type"] == "way"
                 and e.get("tags", {}).get("railway") == "platform" and e.get("geometry")]
    if not platforms:
        raise ValueError(f"No mapped platforms for {code}")
    pp = [p for e in platforms for p in e["geometry"]]
    lat0 = sum(p["lat"] for p in pp)/len(pp)
    lon0 = sum(p["lon"] for p in pp)/len(pp)
    sx = 111320*math.cos(math.radians(lat0))
    def xy(p):
        return ((p["lon"]-lon0)*sx, (lat0-p["lat"])*111320)
    def axis(e):
        pts = [xy(p) for p in e["geometry"]]
        cx,cy = sum(x for x,y in pts)/len(pts),sum(y for x,y in pts)/len(pts)
        xx = sum((x-cx)**2 for x,y in pts)
        yy = sum((y-cy)**2 for x,y in pts)
        cross = sum((x-cx)*(y-cy) for x,y in pts)
        return .5*math.atan2(2*cross,xx-yy), xx+yy
    # Nearby stations can appear in the same extract. Keep outlines aligned
    # with the dominant platform direction for this poster.
    main_angle = max(platforms, key=lambda e: axis(e)[1])
    main_angle = axis(main_angle)[0]
    def aligned(e):
        a = axis(e)[0]
        delta = abs((a-main_angle+math.pi/2) % math.pi-math.pi/2)
        return delta < math.radians(22)
    platforms = [e for e in platforms if aligned(e)]
    # Orient the long axis of the mapped platforms vertically.
    xx = yy = cross = 0
    for e in platforms:
        pts = [xy(p) for p in e["geometry"]]
        cx = sum(p[0] for p in pts)/len(pts)
        cy = sum(p[1] for p in pts)/len(pts)
        xx += sum((x-cx)**2 for x, y in pts)
        yy += sum((y-cy)**2 for x, y in pts)
        cross += sum((x-cx)*(y-cy) for x, y in pts)
    angle = .5*math.atan2(2*cross, xx-yy)
    ux, uy = math.cos(angle), math.sin(angle)
    if uy < 0:
        ux, uy = -ux, -uy
    def rotated(p):
        x, y = xy(p)
        return (uy*x-ux*y, ux*x+uy*y)
    allp = [rotated(p) for p in pp]
    minx, maxx = min(p[0] for p in allp)-35, max(p[0] for p in allp)+35
    miny, maxy = min(p[1] for p in allp)-32, max(p[1] for p in allp)+32
    # Map is drawn in a clipped panel.
    mw, mh = 748, 706
    sy = min((mh-26)/(maxy-miny), (mw-26)/(maxx-minx))
    # Widen the transverse direction for legible platform numbers.
    sx_map = min((mw-42)/(maxx-minx), sy*3.5)
    ox = (mw-(maxx-minx)*sx_map)/2
    oy = (mh-(maxy-miny)*sy)/2
    def screen(p):
        x, y = rotated(p)
        return ((ox+(x-minx)*sx_map)*S, (oy+(y-miny)*sy)*S)
    def seg(a, b, color, width=1):
        md.line([a,b], fill=color, width=max(1, round(width*S)))

    mapimg = Image.new("RGB", (mw*S, mh*S), GROUND)
    md = ImageDraw.Draw(mapimg)
    # Context roads are drawn only when present in the extract.
    for e in elements:
        t = e.get("tags", {})
        if t.get("highway") in {"primary","secondary","tertiary","residential","service","trunk"} and e.get("geometry"):
            pts = [screen(p) for p in e["geometry"]]
            if len(pts)>1:
                md.line(pts, fill="#a7a9aa", width=round(9*S), joint="curve")
                md.line(pts, fill="#c4c5c3", width=round(6*S), joint="curve")
    # Rail guides alongside platform outlines are schematic.
    for e in platforms:
        pts = [rotated(p) for p in e["geometry"]]
        l, r = min(p[0] for p in pts), max(p[0] for p in pts)
        top, bottom = min(p[1] for p in pts), max(p[1] for p in pts)
        def rp(x,y):
            return ((ox+(x-minx)*sx_map)*S, (oy+(y-miny)*sy)*S)
        for x in (l-2.1, r+2.1):
            for dx in (-.55,.55):
                seg(rp(x+dx,top), rp(x+dx,bottom), "#73777b", .65)
            y = top
            while y < bottom:
                seg(rp(x-1.15,y),rp(x+1.15,y),"#85898b",.55)
                y += 2.8
    for e in platforms:
        pts = [screen(p) for p in e["geometry"]]
        if len(pts)>2:
            md.polygon(pts, fill=PLATFORM, outline="#343e49", width=round(1.1*S))
    # Mapped footpaths and steps, with elevated paths emphasized.
    for e in elements:
        t = e.get("tags", {})
        kind = t.get("highway")
        if kind not in {"footway","path","steps","corridor"} or not e.get("geometry"):
            continue
        pts = [screen(p) for p in e["geometry"]]
        if len(pts)<2:
            continue
        elevated = t.get("bridge") not in {None,"no"} or t.get("layer","0") not in {"0","-1","-2"}
        color = BRIDGE if elevated or kind=="steps" else "#939fc0"
        width = 6 if elevated else 3.4
        md.line(pts, fill="#696684", width=round((width+1.5)*S), joint="curve")
        md.line(pts, fill=color, width=round(width*S), joint="curve")
        if kind=="steps":
            for a,b in zip(pts,pts[1:]):
                dx,dy=b[0]-a[0],b[1]-a[1]
                length=math.hypot(dx,dy)
                if not length:
                    continue
                for k in range(1, int(length/(4*S))):
                    x=a[0]+dx*k*4*S/length; y=a[1]+dy*k*4*S/length
                    px=-dy/length*2*S; py=dx/length*2*S
                    md.line([(x-px,y-py),(x+px,y+py)],fill="#66617f",width=max(1,S//2))
    # Lift markers are included only for OSM elevator features.
    for e in elements:
        t=e.get("tags", {})
        if t.get("highway")=="elevator" and "lat" in e:
            x,y=screen(e)
            md.rounded_rectangle((x-5*S,y-5*S,x+5*S,y+5*S),radius=2*S,fill=INK,outline="white",width=S)
            md.text((x,y), "L", font=font(7,True), fill="white", anchor="mm")
    # Platform numbers follow the mapped outlines. Unknown numbers remain unknown.
    used = []
    for e in platforms:
        refs = numbers(e.get("tags", {})) or ["?"]
        pts = [screen(p) for p in e["geometry"]]
        cx = sum(p[0] for p in pts)/len(pts)
        lo,hi = min(p[1] for p in pts),max(p[1] for p in pts)
        cy = lo+(hi-lo)*.72
        for j, ref in enumerate(refs):
            x,y=cx,cy+(j-(len(refs)-1)/2)*22*S
            for shift in (0,22,-22,44,-44,66,-66):
                if all(math.hypot(x-a,y+shift*S-b)>21*S for a,b in used):
                    y+=shift*S
                    break
            used.append((x,y))
            n=int(re.match(r"\d+",ref).group()) if ref!="?" else 0
            color = (PALETTE[1] if n<=7 else PALETTE[2]) if code=="DR" and n else PALETTE[n%len(PALETTE)]
            if ref=="?":
                color=MUTED
            r=9.5*S
            md.ellipse((x-r,y-r,x+r,y+r),fill=color,outline="white",width=round(1.2*S))
            md.text((x,y),ref,font=font(10 if len(ref)==1 else 8,True),fill="white",anchor="mm")

    image=Image.new("RGB",(W*S,H*S),"#f8f7f3")
    d=ImageDraw.Draw(image)
    def box(rect,fill,outline=None,width=1,r=0):
        rect=tuple(round(v*S) for v in rect)
        if r:
            d.rounded_rectangle(rect,radius=round(r*S),fill=fill,outline=outline,width=round(width*S))
        else:
            d.rectangle(rect,fill=fill,outline=outline,width=round(width*S))
    def label(x,y,txt,size,color=INK,bold=False,local=False,anchor="lm"):
        d.text((round(x*S),round(y*S)),txt,font=font(size,bold,local),fill=color,anchor=anchor)
    box((0,0,W,8),INK)
    label(36,29,"FOG MODE  /  STATION MAP",12,MUTED,True)
    label(36,62,name,34,INK,True)
    label(37,104,local_name,20,INK,local=True)
    # Station identifier roundel.
    box((697,20,783,119),"white","#d3d8dc",1,12)
    d.ellipse(tuple(int(v*S) for v in (716,28,765,77)),outline=INK,width=6*S)
    box((706,44,775,61),INK,r=3)
    label(740,53,display_code,11,"white",True,anchor="mm")
    label(740,95,"Station code",10,MUTED,anchor="mm")
    box((36,128,784,150),GOLD,r=4)
    label(47,139,"PLATFORM & PEDESTRIAN LAYOUT",11,INK,True)
    label(771,139,"ILLUSTRATIVE",10,INK,True,anchor="rm")
    image.paste(mapimg,(36*S,159*S))
    box((36,159,784,865),None,"#8a9198",1)
    # North arrow uses the actual rotation of the geographic data.
    nx,ny=ux,-uy
    cx,cy=751*S,185*S
    d.ellipse((cx-14*S,cy-14*S,cx+14*S,cy+14*S),fill="#f8f7f3",outline=INK,width=S)
    tip=(cx+nx*10*S,cy+ny*10*S)
    base=(cx-nx*7*S,cy-ny*7*S)
    d.polygon([tip,(cx-ny*4*S,cy+nx*4*S),base,(cx+ny*4*S,cy-nx*4*S)],fill=INK)
    label(751,207,"N",10,INK,True,anchor="mm")
    box((36,878,784,908),GOLD,r=4)
    label(47,893,"MAP KEY",12,INK,True)
    label(772,893,name+" Railway Station",13,INK,True,anchor="rm")
    legend=[(PLATFORM,"Platform"),(BRIDGE,"Mapped crossing / steps"),("#939fc0","Footpath")]
    for i,(color,txt) in enumerate(legend):
        x=42+i*245
        box((x,920,x+23,935),color,"#777f88",1,3)
        label(x+30,928,txt,12,INK)
    label(40,957,"Source: © OpenStreetMap contributors · openstreetmap.org/copyright",12,MUTED)
    label(40,978,"Platform labels and access may be incomplete. Track guides are schematic.",12,MUTED)
    label(40,999,"Check station signage for current platforms and accessible routes.",12,MUTED)
    label(780,1020,"FOG MODE",10,INK,True,anchor="rm")
    OUT.mkdir(exist_ok=True)
    image.save(OUT / f"{code}_{name.replace(' ','_')}.png", optimize=True)


if __name__ == "__main__":
    for station in STATIONS:
        render(*station)
        print(station[1], "rendered")
