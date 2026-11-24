"""python cap_preview.py out.png  -> stump + wound cap (fresh / healed) on Xanny bodies"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import *
import json
from PIL import Image, ImageDraw
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
M = os.path.join(ROOT, "TheOnlyCurePlusXannyBody", "42", "media")
CUTS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cuts.json")))
SKIN = {"Female": os.path.join(XANNY, "textures", "Body", "XannyBody54", "BodyVariants", "CURRENT_Clean_Tone03_graphite.png"),
        "Male": os.path.join(XANNY, "textures", "Body", "XBMale02", "XBM02_KPC_192_Tone05_Underwear.png")}
CASES = [("ArmStump_Left_ForeArm_Female", [3, 4], "t3", 0.09), ("ArmStump_Left_UpperArm_Male", [3, 4], "t5", 0.11),
         ("Amputation_Left_LowerLeg_Female", [7, 8], "t3", 0.12)]
bodies = {}
tiles = []
for model, masks, tint, rad in CASES:
    g = "Female" if model.endswith("Female") else "Male"
    b = bodies.get(g) or bodies.setdefault(g, Body(g))
    bP, bN, bUV, bF = body_arrays(b); skin = load_tex(SKIN[g])
    st = xfile.XMesh(os.path.join(M, "models_X", "Amputation", model + ".X"))
    cp = xfile.XMesh(os.path.join(M, "models_X", "TOCXanny", "Cap_" + model + ".X"))
    c = np.array(CUTS[model])
    for state in ("fresh", "healed"):
        ctex = load_tex(os.path.join(M, "textures", "TOCXanny", "Caps", f"cap_{state}_{tint}.png"), alpha=True)
        for view in (("left" if "Leg" in model else "top"), "front"):
            R = VIEWS[view]; S = 300; lo = c @ R.T - rad; hi = c @ R.T + rad; sc = S / (2 * rad)
            proj = lambda P: np.stack([((P @ R.T)[:, 0] - lo[0]) * sc, (hi[1] - (P @ R.T)[:, 1]) * sc, (P @ R.T)[:, 2]], 1)
            img = np.ones((S, S, 3), np.float32) * 0.18; zb = np.full((S, S), -1e9)
            L = np.array([0.3, 0.5, 0.8]); L /= np.linalg.norm(L)
            raster(img, zb, proj(bP), bN @ R.T, bUV, bF, skin, L, discard=mask_discarder(masks))
            raster(img, zb, proj(np.array(st.verts)), np.array(st.normals) @ R.T, np.array(st.uvs), np.array(st.faces), skin, L)
            raster(img, zb, proj(np.array(cp.verts)), np.array(cp.normals) @ R.T, np.array(cp.uvs), np.array(cp.faces), ctex, L)
            im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
            ImageDraw.Draw(im).text((4, 4), f"{model.replace('ArmStump_','').replace('Amputation_','')} {state}", fill=(255, 255, 0))
            tiles.append(im)
cols = 4
W = Image.new("RGB", (300 * cols, 300 * ((len(tiles) + cols - 1) // cols)))
for i, t in enumerate(tiles): W.paste(t, (300 * (i % cols), 300 * (i // cols)))
W.save(sys.argv[1]); print(sys.argv[1])
