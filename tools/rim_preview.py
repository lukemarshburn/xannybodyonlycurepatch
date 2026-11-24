"""python rim_preview.py out.png [model] -> stump end close-up, fresh and healed, two angles"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import *
import make_masks
from PIL import Image
M = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "TheOnlyCurePlusXannyBody", "42", "media")
CUTS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cuts.json")))
model = sys.argv[2] if len(sys.argv) > 2 else "ArmStump_Left_ForeArm_Male"
g = "Female" if model.endswith("Female") else "Male"
bodies = {"Male": Body("Male"), "Female": Body("Female")}; eff = make_masks.build(bodies)
b = bodies[g]; bP, bN, bUV, bF = body_arrays(b)
skin = load_tex(os.path.join(XANNY, "textures", "Body", "XBMale02", "XBM02_KPC_192_Tone03_Underwear.png") if g == "Male"
                else os.path.join(XANNY, "textures", "Body", "XannyBody54", "BodyVariants", "CURRENT_Clean_Tone03_graphite.png"))
names = ["LeftArm", "LeftHand"] if "Arm" in model else ["LeftLeg", "LeftFoot"]
mk = eff[g][names[0]] | eff[g][names[1]]
st = xfile.XMesh(os.path.join(M, "models_X", "Amputation", model + ".X"))
cp = xfile.XMesh(os.path.join(M, "models_X", "TOCXanny", "Cap_" + model + ".X")); c = np.array(CUTS[model])
tiles = []
for state in ("fresh", "healed"):
    ct = load_tex(os.path.join(M, "textures", "TOCXanny", "Caps", f"cap_{state}_t3.png"), alpha=True)
    for a in (35, 90):
        R0 = VIEWS["left"]; r = np.radians(a)
        Ry = np.array([[np.cos(r), 0, np.sin(r)], [0, 1, 0], [-np.sin(r), 0, np.cos(r)]]); R = Ry @ R0
        S = 360; rad = 0.06; lo = c @ R.T - rad; hi = c @ R.T + rad; sc = S / (2 * rad)
        proj = lambda P: np.stack([((P @ R.T)[:, 0] - lo[0]) * sc, (hi[1] - (P @ R.T)[:, 1]) * sc, (P @ R.T)[:, 2]], 1)
        img = np.ones((S, S, 3), np.float32) * 0.18; zb = np.full((S, S), -1e9)
        L = np.array([0.5, 0.5, 0.7]); L /= np.linalg.norm(L)
        raster(img, zb, proj(bP), bN @ R.T, bUV, bF, skin, L, discard=mask_discarder(mk))
        raster(img, zb, proj(np.array(st.verts)), np.array(st.normals) @ R.T, np.array(st.uvs), np.array(st.faces), skin, L)
        raster(img, zb, proj(np.array(cp.verts)), np.array(cp.normals) @ R.T, np.array(cp.uvs), np.array(cp.faces), ct, L)
        tiles.append(Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)))
W = Image.new("RGB", (1440, 360)); [W.paste(t, (360 * i, 0)) for i, t in enumerate(tiles)]
W.save(sys.argv[1]); print(sys.argv[1])
