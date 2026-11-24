"""Override Xanny Body's arm masks so they cover the arm only.

On a Xanny character the body is masked with Xanny's own mask folders (XannyBody50/BaseMasks for the
female body, XBMale02/BaseMasks17 for the male one - set by Xanny's head items), and so is clothing painted
on the body. Xanny's LeftArm / RightArm masks also cover a patch of chest and shoulder. When The Only
Cure+ hides an amputated arm (masks 3/4 or 5/6) that patch disappears too - skin AND whatever shirt is
painted there - and the stump had to redraw it with bare skin, cutting a hole in tank tops and T-shirts.

This moves those chest/shoulder pixels out of the arm masks and into the Chest mask. Jackets and jumpers
hide Chest as well as the arm masks, so nothing changes under them; amputations no longer touch the chest.

Writes the overrides into the patch (same paths as Xanny's files) and returns the per-gender masks that
the stump builder needs.
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Body, XANNY, OUT_MEDIA

FOLDERS = {"Female": "XannyBody50/BaseMasks", "Male": "XBMale02/BaseMasks17"}
ARM_BONES = ("UpperArm", "Forearm", "Hand", "Finger")
SIDES = {"LeftArm": "_L_", "RightArm": "_R_"}
SHOULDER_SLACK = -0.012   # metres: arm faces may start this far inside the shoulder joint
PAD = 3   # px of the original mask kept around the arm faces (texture filtering at the seams)


def _load(folder, name):
    return np.asarray(Image.open(os.path.join(XANNY, "textures", folder, name + ".png")).convert("RGBA"))[..., 3] > 0


def _save(arr, folder, name):
    out = np.zeros(arr.shape + (4,), np.uint8); out[..., :3] = 255
    out[arr] = (255, 0, 0, 255)
    path = os.path.join(OUT_MEDIA, "textures", folder, name + ".png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(out, "RGBA").save(path, optimize=True)


def _raster(tris, size):
    img = Image.new("L", (size, size), 0); dr = ImageDraw.Draw(img)
    for t in tris:
        dr.polygon([(c[1][0] * size, c[1][1] * size) for c in t], fill=255)
    return np.array(img) > 0


def _dilate(a, n):
    out = a.copy()
    for _ in range(n):
        o = out.copy()
        o[1:] |= out[:-1]; o[:-1] |= out[1:]; o[:, 1:] |= out[:, :-1]; o[:, :-1] |= out[:, 1:]
        out = o
    return out


def _erode(a, n):
    return ~_dilate(~a, n)


LIMB_MASKS = {  # mask name -> (side tag, bones it may hide)
    "LeftArm": ("_L_", ARM_BONES), "RightArm": ("_R_", ARM_BONES),
    "LeftHand": ("_L_", ARM_BONES), "RightHand": ("_R_", ARM_BONES),
    "LeftLeg": ("_L_", ("Thigh", "Calf", "Foot", "Toe")), "RightLeg": ("_R_", ("Thigh", "Calf", "Foot", "Toe")),
    "LeftFoot": ("_L_", ("Calf", "Foot", "Toe")), "RightFoot": ("_R_", ("Calf", "Foot", "Toe")),
}


def build(bodies=None):
    """-> {gender: {mask_name: bool array}}: the effective (patched) Xanny masks for every name.

    Each limb mask is rebuilt from the body's own faces: the faces Xanny's mask hid that really belong to
    that limb, rasterised so that each pixel belongs to exactly one face. Every hidden pixel then lies inside a face the stump
    redraws, and no neighbouring face is touched (no holes, no stump skin over clothes next to the stump).
    Arm-mask faces on the chest/shoulder move to the Chest mask (jackets hide Chest too); stray faces other
    limb masks hid by uv overlap (bits of head and back under the foot masks) are no longer hidden at all.
    """
    bodies = bodies or {g: Body(g) for g in FOLDERS}
    result = {}
    for gender, folder in FOLDERS.items():
        body = bodies[gender]
        names = [f[:-4] for f in os.listdir(os.path.join(XANNY, "textures", folder)) if f.endswith(".png")]
        masks = {n: _load(folder, n) for n in names}
        size = masks["LeftArm"].shape[0]
        dom = [max(w, key=w.get) if w else "" for w in body.W]
        cents = [np.mean([c[1] for c in t], axis=0) for t in body.tris]
        pos = [np.mean([body.V[c[0]] for c in t], axis=0) for t in body.tris]
        chest = masks["Chest"].copy()
        for name, (side, bones) in LIMB_MASKS.items():
            orig = masks[name]
            s = side.strip("_")
            origin = body.joint(f"Bip01_{s}_UpperArm"); axis = body.joint(f"Bip01_{s}_Hand") - origin
            axis /= np.linalg.norm(axis)
            keep, chest_tris, dropped = [], [], 0
            for t, (u, v), p in zip(body.tris, cents, pos):
                if not orig[min(size - 1, int(v * size)), min(size - 1, int(u * size))]: continue
                d = dom[t[0][0]]
                mine = side in d and any(k in d for k in bones)
                if mine and name.endswith("Arm") and float(np.dot(p - origin, axis)) <= SHOULDER_SLACK:
                    mine = False
                if mine: keep.append(t)
                elif name.endswith("Arm"): chest_tris.append(t)
                else: dropped += 1
            # pixel ownership: the limb's faces first, then every other face reclaims its own pixels, so the
            # mask holds exactly those faces - no 1 px strips of neighbouring faces (holes at the seam) and no
            # unmasked edges left of the removed limb (hairlines in the air)
            keep_ids = {id(t) for t in keep}
            img = Image.new("L", (size, size), 0); dr = ImageDraw.Draw(img)
            for t in keep:
                dr.polygon([(c[1][0] * size, c[1][1] * size) for c in t], fill=255)
            # only faces outside this limb reclaim pixels: the arm/hand (leg/foot) masks are used together, so
            # the edge they share must stay hidden in both or a ring of the removed limb shows as specks
            chain = ARM_BONES if name.endswith(("Arm", "Hand")) else ("Thigh", "Calf", "Foot", "Toe")
            for t in body.tris:
                if id(t) in keep_ids: continue
                d = dom[t[0][0]]
                if side in d and any(k in d for k in chain): continue
                dr.polygon([(c[1][0] * size, c[1][1] * size) for c in t], fill=0)
            new = np.array(img) > 0
            if chest_tris:
                chest |= _raster(chest_tris, size)
            masks[name] = new
            _save(new, folder, name)
            print(f"{gender:6s} {name:9s}: {len(keep):4d} limb faces, {len(chest_tris):3d} to Chest, {dropped:3d} stray dropped")
        masks["Chest"] = chest
        _save(chest, folder, "Chest")
        result[gender] = masks
    return result


if __name__ == "__main__":
    build()
