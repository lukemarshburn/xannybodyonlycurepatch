"""Shared paths and body loading for the Xanny Body <-> The Only Cure+ patch tools."""
import os, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fbxread, xfile  # noqa: E402

GAME = os.environ.get("PZ_GAME", r"C:/Program Files (x86)/Steam/steamapps/common/ProjectZomboid")
TOC = os.path.join(ROOT, "TheOnlyCurePlus", "42", "media")
XANNY = os.path.join(ROOT, "XannyBody", "common", "media")
OUT = os.path.join(ROOT, "TheOnlyCurePlusXannyBody")
OUT_MEDIA = os.path.join(OUT, "42", "media")

VANILLA_BODY = {g: os.path.join(GAME, "media", "models_X", "Skinned", g + "Body.x") for g in ("Female", "Male")}
XANNY_BODY = {g: os.path.join(XANNY, "models_X", "Skinned", g + "Body.fbx") for g in ("Female", "Male")}
MASK_DIR = os.path.join(GAME, "media", "textures", "Body", "Masks")
# m_Masks index -> vanilla mask texture (checked against TOC's own stumps by verify_masks())
MASK_NAMES = {3: "LeftArm", 4: "LeftHand", 5: "RightArm", 6: "RightHand",
              7: "LeftLeg", 8: "LeftFoot", 9: "RightLeg", 10: "RightFoot"}


class Body:
    """Xanny body in .X space: per-corner triangles with position/normal/uv/weights."""

    def __init__(self, gender):
        meshes, _ = fbxread.extract_skinned_meshes(XANNY_BODY[gender])
        m = max(meshes, key=lambda mm: len(mm["verts"]))
        V = np.array(m["verts"], float) * np.array([1, 1, -1])  # FBX -> .X: negate Z
        nv = len(V)
        W = {}
        for bone, (idx, w, _t, _tl) in m["clusters"].items():
            for i, ww in zip(idx, w):
                if ww > 0:
                    W.setdefault(i, {})[bone] = W.get(i, {}).get(bone, 0) + ww
        # only clusters that actually skin vertices carry a meaningful bind pose
        self.bind = {b: np.array(c[3]).reshape(4, 4) for b, c in m["clusters"].items()
                     if c[3] and any(w > 0 for w in c[1])}
        uv = m["uv"]; uvi = m["uv_index"]
        nrm = m["normals"]; nmap = m["normal_map"]
        tris = []  # each corner: (vertex_index, uv(u,v .X), normal)
        k = 0
        for poly in m["polys"]:
            corners = []
            for vi in poly:
                u, v = uv[uvi[k] if uvi else k]
                if nmap and nmap[0] == "ByPolygonVertex":
                    n = nrm[nmap[2][k] if (nmap[1] == "IndexToDirect" and nmap[2]) else k]
                else:
                    n = nrm[vi]
                corners.append((vi, (u, 1.0 - v), (n[0], n[1], -n[2])))
                k += 1
            for j in range(1, len(corners) - 1):
                tris.append((corners[0], corners[j], corners[j + 1]))
        self.V = V; self.W = [W.get(i, {}) for i in range(nv)]; self.tris = tris
        self.gender = gender
        # Winding: after negating Z the handedness flips. Decide which corner order gives
        # outward faces by majority vote against the stored normals.
        agree = 0
        for t in tris[::5]:
            p = [V[c[0]] for c in t]
            gn = np.cross(p[1] - p[0], p[2] - p[0])
            agree += np.sign(np.dot(gn, np.mean([c[2] for c in t], axis=0)))
        self.flip_winding = agree < 0

    def offset_matrix(self, bone):
        """.X SkinWeights offset matrix (inverse bind, row-vector, .X space) for this body's own bind pose.
        Xanny's female body is bound to a different bind pose than vanilla's female body, so stumps and
        prostheses must use these, not the vanilla/TOC matrices."""
        if bone not in self.bind:
            return None
        S = np.diag([1.0, 1.0, -1.0, 1.0])
        m = S @ self.bind[bone] @ S
        return np.linalg.inv(m)

    def offset_matrix_text(self, bone):
        m = self.offset_matrix(bone)
        if m is None:
            return None
        return ",".join("%.6f" % (0.0 if abs(v) < 5e-7 else v) for v in m.flatten())

    def joint(self, bone):
        """bind-pose world position of a joint, in .X space"""
        p = self.bind[bone][3, :3].copy(); p[2] = -p[2]
        return p


_mask_cache = {}

def mask_image(name):
    if name not in _mask_cache:
        im = Image.open(os.path.join(MASK_DIR, name + ".png"))
        _mask_cache[name] = np.array(im)
    return _mask_cache[name]


def masked(mask_ids, u, v):
    """True when .X-space uv (u, v) is hidden by any of these masks.
    mask_ids: vanilla mask numbers, or a 2-D bool array (a custom mask in .X uv layout, row = v)."""
    if isinstance(mask_ids, np.ndarray):
        h, w = mask_ids.shape
        return bool(mask_ids[min(h - 1, max(0, int((v % 1.0) * h))), min(w - 1, max(0, int((u % 1.0) * w)))])
    for mid in mask_ids:
        a = mask_image(MASK_NAMES[mid]); h, w = a.shape[:2]
        x = min(w - 1, max(0, int((u % 1.0) * w))); y = min(h - 1, max(0, int((v % 1.0) * h)))
        px = a[y, x]
        if (px if np.ndim(px) == 0 else px[-1]) != 0:
            return True
    return False
