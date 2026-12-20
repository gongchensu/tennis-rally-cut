"""Bind tennis-scoreboard/1 to cut IDs, then draw reusable transparent overlays."""
import glob
import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def bind(data, blocks, warmup=0, preview=False):
    if data.get("format") != "tennis-scoreboard/1":
        raise ValueError("Use scoreboard.py from tennis-match-analysis")
    names = data.get("names")
    if not isinstance(names, list) or len(names) != 2 or not all(
            isinstance(n, str) and n.strip() for n in names):
        raise ValueError("Two player names required")
    points = data["points"]
    if not 0 <= warmup < len(blocks) or not points:
        raise ValueError("Check warmup count and match length")
    ids = [key for key, count in blocks[warmup:]]
    if ids != [p["point"] for p in points] or len(set(ids)) != len(ids):
        raise ValueError("Score IDs must match non-warmup cut IDs exactly, in order")
    if not preview and (data.get("preview") or any(p["provisional"] for p in points)):
        raise ValueError("Provisional scores require --score-preview")
    for p in points:
        if (p["server"] not in ("A", "B", "") or len(p["games"]) != 2
                or len(p["score"]) != 2 or p["winner"] not in ("A", "B")):
            raise ValueError("Malformed score at #" + p["point"])
    return [None] * warmup + points


def choose_font(filename):
    if filename:
        return str(filename)
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/AssetsV2/*Font*/*/AssetData/PingFang.ttc",
        "C:/Windows/Fonts/msyh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK*.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf", "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for pattern in candidates:
        found = sorted(glob.glob(pattern))
        if found:
            return found[0]
    raise ValueError("Provide a local TTF, OTF or TTC file with --score-font")


def draw_card(names, point, previous, font, width, height, done=False):
    """Display the pre-serve score. At most two previous sets accompany the current one."""
    accent = "#DBFA6B"
    navy = "#102238"
    white = "#F6FBFF"
    scale = 3
    columns = previous[-2:] + [(point["set"], point["games_after" if done else "games"])]
    w = 204 + 78 * (len(columns) + 1)
    h = 148
    image = Image.new("RGBA", (scale*w, scale*h), navy)
    draw = ImageDraw.Draw(image)

    def box(x, y, right, bottom, color):
        draw.rectangle(tuple(v*scale for v in (x, y, right, bottom)), fill=color)

    def text(x, y, label, size, limit, color=white, left=False):
        label = str(label)
        while size >= 12:
            face = ImageFont.truetype(font, size*scale)
            l, t, r, b = draw.textbbox((0, 0), label, font=face)
            if r-l <= limit*scale:
                draw.text((scale*x-(l if left else (l+r)/2), scale*y-(b+t)/2),
                          label, fill=color, font=face)
                return
            size -= 1
        raise ValueError("Shorten scoreboard label: " + label)

    box(0, 0, w, 36, "#203953")
    box(w-78, 36, w, h, accent)
    box(0, 91, w, 92, "#617388")
    game = "TB" if point["tiebreak"] else "G"+str(point["game"])
    text(12, 18, "END" if done else game, 20, 60, left=True)
    text(128, 18, "#"+point["point"], 20, 136)
    pending = point.get("uncertain_before") or (done and point.get("provisional"))
    text(w-39, 18, ("SET" if done else "PTS") + ("*" if pending else ""), 19, 70, accent)
    for j, (label, games) in enumerate(columns):
        x = 204 + 78*j
        box(x, 36, x+1, h, "#425267")
        text(x+39, 18, "S"+str(label), 19, 73)
        for i, n in enumerate(games):
            text(x+39, 64+56*i, n, 35, 69, white if j==len(columns)-1 else "#AEC1DA")
    for i, name in enumerate(names):
        y = 64 + i*56
        box(0, y-16, 5, y+16, ("#FFA5C2", accent)[i])
        text(16, y, name, 30, 143, left=True)
        if not done and point["server"] == "AB"[i]:
            draw.ellipse(tuple(n*scale for n in (169,y-9,187,y+9)), fill=accent)
        score = ("W" if point["winner"] == "AB"[i] else "-") if done else point["score"][i]
        text(w-39, y, score, 37, 70, navy)
    ratio = min(width/1920, height/1080)
    if ratio <= 0:
        raise ValueError("Unknown video dimensions")
    image = image.resize((max(2,round(w*ratio)), max(2,round(h*ratio))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def prepare(args, src, blocks, root):
    import cv2
    data = json.loads(args.scoreboard.read_text(encoding="utf-8-sig"))
    points = bind(data, blocks, args.warmup, args.score_preview)
    font = choose_font(args.score_font)
    cap = cv2.VideoCapture(str(src))
    width, height = int(cap.get(3)), int(cap.get(4))
    cap.release()
    previous, overlays = [], []

    def save(p, done=False):
        png = draw_card(data["names"], p, previous, font, width, height, done)
        digest = hashlib.sha256(png).hexdigest()
        path = root / ("score-" + digest + ".png")
        if not path.exists() or path.read_bytes() != png:
            path.write_bytes(png)
        return path, digest

    for p, (_, count) in zip(points, blocks):
        if p is None:
            overlays.extend([None] * count)
            continue
        normal = save(p)
        overlays.extend([(normal, None)] * count)
        if p["set_end"]:
            if args.score_tail:
                overlays[-1] = (normal, save(p, True))
            previous.append((p["set"], p["games_after"]))
    return overlays
