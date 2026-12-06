"""Step 4 (eyes half): make an A/B sheet for a blind judge.

    python tools/blind_sheet.py renders/views/q_front.png reference.jpg --out judge/round1

Puts our render and the reference side by side at the same height, labelled only
"A" and "B" in a random order. The answer goes to key.json next to the sheet:
give the judge the sheet only, never the key.
"""
import argparse
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ours")
    ap.add_argument("reference")
    ap.add_argument("--out", default="judge/round1")
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    imgs = {"ours": Image.open(a.ours).convert("RGB"), "reference": Image.open(a.reference).convert("RGB")}
    order = ["ours", "reference"]
    rnd.shuffle(order)
    scaled = []
    for k in order:
        im = imgs[k]
        w = int(im.width * a.height / im.height)
        scaled.append(im.resize((w, a.height), Image.LANCZOS))
    gap = 24
    sheet = Image.new("RGB", (sum(i.width for i in scaled) + gap * 3, a.height + 90), (18, 18, 20))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 48)
    except OSError:
        font = ImageFont.load_default()
    x = gap
    for label, im in zip("AB", scaled):
        sheet.paste(im, (x, 70))
        draw.text((x, 10), label, fill=(240, 240, 240), font=font)
        x += im.width + gap
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sheet.save(out / "sheet.png")
    (out / "key.json").write_text(json.dumps({"A": order[0], "B": order[1]}, indent=1))
    print(f"Wrote {out / 'sheet.png'} (give this to the judge) and {out / 'key.json'} (keep this back)")


if __name__ == "__main__":
    main()
