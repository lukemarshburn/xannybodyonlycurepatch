"""Export stump previews for Blender: python export_blender_preview.py [out_dir]

For each case writes OBJ files (body with the game's masks applied, stump, wound cap) and a manifest;
blender_scene.py (run inside Blender) turns them into a textured scene.
Coordinates: .X files are left-handed (FBX with Z negated); OBJ / Blender are right-handed, so Z is
negated back and face winding reversed.
"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Body, XANNY, OUT_MEDIA, MASK_NAMES, masked, xfile
import make_masks

HERE = os.path.dirname(os.path.abspath(__file__))
SKIN = {"Female": os.path.join(XANNY, "textures", "Body", "XannyBody54", "BodyVariants", "CURRENT_Clean_Tone03_graphite.png"),
        "Male": os.path.join(XANNY, "textures", "Body", "XBMale02", "XBM02_KPC_192_Tone03_Underwear.png")}
CASES = [  # name, gender, stump model, mask ids, cap state
    ("Male forearm (fresh)", "Male", "ArmStump_Left_ForeArm_Male", [3, 4], "fresh"),
    ("Male forearm (healed)", "Male", "ArmStump_Left_ForeArm_Male", [3, 4], "healed"),
    ("Male upper arm (fresh)", "Male", "ArmStump_Left_UpperArm_Male", [3, 4], "fresh"),
    ("Female forearm (fresh)", "Female", "ArmStump_Left_ForeArm_Female", [3, 4], "fresh"),
    ("Female forearm (healed)", "Female", "ArmStump_Left_ForeArm_Female", [3, 4], "healed"),
    ("Male lower leg (fresh)", "Male", "Amputation_Left_LowerLeg_Male", [7, 8], "fresh"),
]


def write_obj(path, P, UV, N, F):
    """P/N in .X space; UV .X (v down). Writes right-handed OBJ (Z negated, winding reversed, v up)."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for p in P: f.write("v %.6f %.6f %.6f\n" % (p[0], p[1], -p[2]))
        for u in UV: f.write("vt %.6f %.6f\n" % (u[0], 1.0 - u[1]))
        for n in N: f.write("vn %.6f %.6f %.6f\n" % (n[0], n[1], -n[2]))
        for a, b, c in F:
            a, b, c = a + 1, b + 1, c + 1
            f.write(f"f {a}/{a}/{a} {c}/{c}/{c} {b}/{b}/{b}\n")


def body_obj(body, mask_arr, path):
    P, UV, N, F = [], [], [], []
    for t in body.tris:
        uvc = np.mean([c[1] for c in t], axis=0)
        if mask_arr is not None and masked(mask_arr, *uvc):
            continue  # hidden by the amputation masks, exactly as the game does
        base = len(P)
        for c in t:
            P.append(body.V[c[0]]); UV.append(c[1]); N.append(c[2])
        corners = [base, base + 1, base + 2]
        F.append(corners[::-1] if body.flip_winding else corners)
    write_obj(path, P, UV, N, F)


def x_obj(path_x, path):
    x = xfile.XMesh(path_x)
    write_obj(path, x.verts, x.uvs, x.normals, x.faces)


def main(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    bodies = {g: Body(g) for g in ("Female", "Male")}
    eff = make_masks.build(bodies)
    manifest = []
    for i, (name, g, model, ids, state) in enumerate(CASES):
        slug = f"case{i}"
        arr = None
        for m in ids:
            a = eff[g][MASK_NAMES[m]]; arr = a if arr is None else (arr | a)
        body_obj(bodies[g], arr, os.path.join(out_dir, slug + "_body.obj"))
        x_obj(os.path.join(OUT_MEDIA, "models_X", "Amputation", model + ".X"), os.path.join(out_dir, slug + "_stump.obj"))
        x_obj(os.path.join(OUT_MEDIA, "models_X", "TOCXanny", "Cap_" + model + ".X"), os.path.join(out_dir, slug + "_cap.obj"))
        manifest.append({"name": name, "slug": slug, "skin": SKIN[g],
                         "cap": os.path.join(OUT_MEDIA, "textures", "TOCXanny", "Caps", f"cap_{state}_t3.png")})
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(len(manifest), "cases ->", out_dir)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "blender_preview"))
