"""Contact sheet of stump previews: python sheet.py out.png [filter]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import *
from build_stumps import stump_models
from PIL import Image, ImageDraw
TEX = {"Female": os.path.join(XANNY, "textures", "Body", "XannyBody54", "BodyVariants", "CURRENT_Clean_Tone03_graphite.png"),
       "Male": os.path.join(XANNY, "textures", "Body", "XBMale02", "XBM02_KPC_192_Tone03_Underwear.png")}
FOCUS = {"Hand": 0.09, "ForeArm": 0.13, "UpperArm": 0.13, "Foot": 0.12, "LowerLeg": 0.2, "UpperLeg": 0.2}
out = sys.argv[1]; flt = sys.argv[2] if len(sys.argv) > 2 else ""
tint = len(sys.argv) > 3
bodies = {g: Body(g) for g in ("Female", "Male")}
import json
CUTS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cuts.json')))
tiles = []
for model, masks, item in stump_models():
    if flt and flt not in model: continue
    g = "Female" if model.endswith("Female") else "Male"
    path = os.path.join(OUT_MEDIA_DIR := os.path.join(os.path.dirname(__file__), "..", "TheOnlyCurePlusXannyBody", "42", "media", "models_X", "Amputation"), model + ".X")
    x = xfile.XMesh(path); V = np.array(x.verts)
    part = item.split("_")[1]
    c = np.array(CUTS[model]) if model in CUTS else V.mean(0); r = FOCUS[part]
    leg = part in ("Foot", "LowerLeg", "UpperLeg")
    views = ["front", "back"] + (["left" if "Left" in model else "right"] if leg else ["top"])
    row = [render(path, masks, TEX[g], v, 260, focus=(c, r), tint=(1, .25, .25) if tint else None, body=bodies[g]) for v in views]
    im = Image.new("RGB", (260 * len(row), 280), (40, 40, 40))
    for i, t in enumerate(row): im.paste(t, (260 * i, 20))
    ImageDraw.Draw(im).text((4, 4), model, fill=(255, 255, 0))
    tiles.append(im)
cols = 2; w = max(t.width for t in tiles); rows = (len(tiles) + cols - 1) // cols
S = Image.new("RGB", (w * cols, 280 * rows), (20, 20, 20))
for i, t in enumerate(tiles): S.paste(t, ((i % cols) * w, (i // cols) * 280))
S.save(out); print(out, len(tiles))
