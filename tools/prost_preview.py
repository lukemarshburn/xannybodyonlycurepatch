"""Preview a prosthesis on the Xanny body + stump, original vs refitted: python prost_preview.py out.png model stump masks"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import *
from PIL import Image, ImageDraw
out, model, stump, masks = sys.argv[1], sys.argv[2], sys.argv[3], [int(m) for m in sys.argv[4].split(",")]
g = "Female" if model.endswith("_F") else "Male"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
skin = {"Female": os.path.join(XANNY, "textures", "Body", "XannyBody54", "BodyVariants", "CURRENT_Clean_Tone03_graphite.png"),
        "Male": os.path.join(XANNY, "textures", "Body", "XBMale02", "XBM02_KPC_192_Tone03_Underwear.png")}[g]
ptex = load_tex(os.path.join(TOC, "textures", "Prosthesis", sys.argv[5] + ".png")) if len(sys.argv) > 5 else None
body = Body(g); bP, bN, bUV, bF = body_arrays(body)
st = xfile.XMesh(os.path.join(ROOT, "TheOnlyCurePlusXannyBody", "42", "media", "models_X", "Amputation", stump + ".X"))
tiles = []
for label, path in (("original", os.path.join(TOC, "models_X", "Prosthesis", model + ".X")),
                    ("refit", os.path.join(ROOT, "TheOnlyCurePlusXannyBody", "42", "media", "models_X", "Prosthesis", model + ".X"))):
    pm = xfile.XMesh(path); pP = np.array(pm.verts)
    c = pP.mean(0); r = max(0.08, np.ptp(pP, axis=0).max() * 0.75)
    for view in ("front", "back", "top"):
        R = VIEWS[view]; lo = c @ R.T - r; hi = c @ R.T + r; S = 360; sc = S / (2 * r)
        proj = lambda P: np.stack([((P @ R.T)[:, 0] - lo[0]) * sc, (hi[1] - (P @ R.T)[:, 1]) * sc, (P @ R.T)[:, 2]], 1)
        img = np.ones((S, S, 3), np.float32) * 0.18; zb = np.full((S, S), -1e9)
        L = np.array([0.3, 0.5, 0.8]); L /= np.linalg.norm(L)
        tex = load_tex(skin)
        raster(img, zb, proj(bP), bN @ R.T, bUV, bF, tex, L, discard=mask_discarder(masks))
        raster(img, zb, proj(np.array(st.verts)), np.array(st.normals) @ R.T, np.array(st.uvs), np.array(st.faces), tex, L)
        raster(img, zb, proj(pP), np.array(pm.normals) @ R.T, np.array(pm.uvs), np.array(pm.faces),
               ptex if ptex is not None else tex, L, tint=None if ptex is not None else (0.3, 0.5, 1))
        im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)); ImageDraw.Draw(im).text((4, 4), f"{label} {view}", fill=(255, 255, 0))
        tiles.append(im)
W = Image.new("RGB", (360 * 3, 720)); [W.paste(t, (360 * (i % 3), 360 * (i // 3))) for i, t in enumerate(tiles)]; W.save(out); print(out)
