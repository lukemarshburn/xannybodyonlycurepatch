"""python seam_preview.py out.png -> body with the patched Xanny masks + stump (plain and red-tinted)"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import *
import make_masks
from PIL import Image, ImageDraw
M = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "TheOnlyCurePlusXannyBody", "42", "media")
bodies = {g: Body(g) for g in ("Female", "Male")}
eff = make_masks.build(bodies)
SK = {"Female": os.path.join(XANNY, "textures", "Body", "XannyBody54", "BodyVariants", "CURRENT_Clean_Tone03_graphite.png"),
      "Male": os.path.join(XANNY, "textures", "Body", "XBMale02", "XBM02_KPC_192_Tone03_Underwear.png")}
cases = [("ArmStump_Left_ForeArm_Male", ["LeftArm", "LeftHand"], "Male", "Bip01_L_UpperArm"),
         ("ArmStump_Left_UpperArm_Male", ["LeftArm", "LeftHand"], "Male", "Bip01_L_UpperArm"),
         ("ArmStump_Left_ForeArm_Female", ["LeftArm", "LeftHand"], "Female", "Bip01_L_UpperArm"),
         ("Amputation_Left_LowerLeg_Male", ["LeftLeg", "LeftFoot"], "Male", "Bip01_L_Calf"),
         ("Amputation_Left_Foot_Female", ["LeftFoot"], "Female", "Bip01_L_Foot")]
tiles = []
for model, names, g, jn in cases:
    b = bodies[g]; bP, bN, bUV, bF = body_arrays(b); skin = load_tex(SK[g])
    mk = eff[g][names[0]]
    for n in names[1:]: mk = mk | eff[g][n]
    st = xfile.XMesh(os.path.join(M, "models_X", "Amputation", model + ".X")); jt = b.joint(jn)
    for tint in (None, (1, .25, .25)):
        for view in ("front", "back"):
            R = VIEWS[view]; S = 300; rad = 0.16 if "Arm" in jn else 0.12
            c = jt + (np.array([0.04, -0.05, 0]) if "Arm" in jn else 0)
            lo = c @ R.T - rad; hi = c @ R.T + rad; sc = S / (2 * rad)
            proj = lambda P: np.stack([((P @ R.T)[:, 0] - lo[0]) * sc, (hi[1] - (P @ R.T)[:, 1]) * sc, (P @ R.T)[:, 2]], 1)
            img = np.ones((S, S, 3), np.float32) * 0.18; zb = np.full((S, S), -1e9)
            L = np.array([0.3, 0.5, 0.8]); L /= np.linalg.norm(L)
            raster(img, zb, proj(bP), bN @ R.T, bUV, bF, skin, L, discard=mask_discarder(mk))
            raster(img, zb, proj(np.array(st.verts)), np.array(st.normals) @ R.T, np.array(st.uvs), np.array(st.faces), skin, L, tint=tint)
            im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
            ImageDraw.Draw(im).text((4, 4), model.split("_", 1)[1] + (" stump red" if tint else ""), fill=(255, 255, 0))
            tiles.append(im)
W = Image.new("RGB", (1200, 300 * len(cases)))
for i, t in enumerate(tiles): W.paste(t, (300 * (i % 4), 300 * (i // 4)))
W.save(sys.argv[1]); print(sys.argv[1])
