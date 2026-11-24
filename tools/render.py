"""Tiny numpy software renderer to preview stumps on the Xanny body (orthographic, z-buffer, textured).

python render.py <stump .X> [skin texture png] [view: front|back|left|right|top] [out.png]
The body is drawn with the stump item's masks applied per pixel, exactly like the game hides
body parts, so gaps or overlaps at the seam show up in the picture.
"""
import os, sys, re
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Body, XANNY, TOC, MASK_NAMES, mask_image, xfile

VIEWS = {  # rotation applied to .X space (x right, y up, z towards camera = front of body)
    "front": np.eye(3),
    "back": np.diag([-1, 1, -1]),
    "left": np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]]),   # look at the character's left side
    "right": np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]]),
    "top": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]]),
}


def load_tex(path, alpha=False):
    return np.asarray(Image.open(path).convert("RGBA" if alpha else "RGB"), dtype=np.float32) / 255.0


def raster(img, zbuf, P, N, UV, faces, tex, light, discard=None, tint=None):
    H, W = zbuf.shape
    th, tw = tex.shape[:2]
    for f in faces:
        p = P[f]; xs, ys = p[:, 0], p[:, 1]
        x0, x1 = int(max(0, np.floor(xs.min()))), int(min(W - 1, np.ceil(xs.max())))
        y0, y1 = int(max(0, np.floor(ys.min()))), int(min(H - 1, np.ceil(ys.max())))
        if x1 < x0 or y1 < y0: continue
        (ax, ay), (bx, by), (cx, cy) = p[0, :2], p[1, :2], p[2, :2]
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12: continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        l0 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / den
        l1 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / den
        l2 = 1 - l0 - l1
        m = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
        if not m.any(): continue
        z = l0 * p[0, 2] + l1 * p[1, 2] + l2 * p[2, 2]
        sub = zbuf[y0:y1 + 1, x0:x1 + 1]
        m &= z > sub
        if not m.any(): continue
        uv = l0[..., None] * UV[f[0]] + l1[..., None] * UV[f[1]] + l2[..., None] * UV[f[2]]
        if discard is not None:
            keep = ~discard(uv)
            m &= keep
            if not m.any(): continue
        tx = np.clip((uv[..., 0] % 1.0) * tw, 0, tw - 1).astype(int)
        ty = np.clip((uv[..., 1] % 1.0) * th, 0, th - 1).astype(int)
        col = tex[ty, tx]
        if col.shape[-1] == 4:   # alpha-tested overlay (like the game's clothing shader)
            m &= col[..., 3] >= 0.5
            if not m.any(): continue
            col = col[..., :3]
        n = l0[..., None] * N[f[0]] + l1[..., None] * N[f[1]] + l2[..., None] * N[f[2]]
        n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
        shade = 0.35 + 0.65 * np.clip(n @ light, 0, 1)
        col = col * shade[..., None]
        if tint is not None: col = col * 0.45 + np.array(tint) * 0.55 * shade[..., None]
        sub[m] = z[m]
        img[y0:y1 + 1, x0:x1 + 1][m] = col[m]


def mask_discarder(masks):
    imgs = [masks] if isinstance(masks, np.ndarray) else [mask_image(MASK_NAMES[m]) for m in masks]
    def f(uv):
        hit = np.zeros(uv.shape[:2], bool)
        for a in imgs:
            h, w = a.shape[:2]
            x = np.clip((uv[..., 0] % 1.0) * w, 0, w - 1).astype(int)
            y = np.clip((uv[..., 1] % 1.0) * h, 0, h - 1).astype(int)
            px = a[y, x]
            hit |= (px if px.ndim == 2 else px[..., -1]) != 0
        return hit
    return f


def body_arrays(body):
    P, N, UV, F = [], [], [], []
    for t in body.tris:
        base = len(P)
        for c in t:
            P.append(body.V[c[0]]); N.append(c[2]); UV.append(c[1])
        F.append([base, base + 1, base + 2])
    return np.array(P), np.array(N, float), np.array(UV, float), np.array(F)


def render(stump_path, masks, tex_path, view="front", size=900, out=None, focus=None, tint=None, body=None):
    gender = "Female" if "Female" in os.path.basename(stump_path) else "Male"
    body = body or Body(gender)
    tex = load_tex(tex_path)
    R = VIEWS[view]
    bP, bN, bUV, bF = body_arrays(body)
    x = xfile.XMesh(stump_path)
    sP = np.array(x.verts); sN = np.array(x.normals); sUV = np.array(x.uvs); sF = np.array(x.faces)
    allp = np.vstack([bP, sP]) @ R.T
    if focus is None:
        lo, hi = allp.min(0), allp.max(0)
    else:
        c = np.array(focus[0]) @ R.T; r = focus[1]
        lo, hi = c - r, c + r
    scale = size / max(hi[0] - lo[0], hi[1] - lo[1])
    def proj(P):
        q = P @ R.T
        return np.stack([(q[:, 0] - lo[0]) * scale, (hi[1] - q[:, 1]) * scale, q[:, 2]], 1)
    H = W = size
    img = np.ones((H, W, 3), np.float32) * 0.18
    zb = np.full((H, W), -1e9)
    light = R @ np.array([0.3, 0.5, 0.8]); light = light / np.linalg.norm(light)
    light = np.array([0.3, 0.5, 0.8]) / np.linalg.norm([0.3, 0.5, 0.8])
    bNv = bN @ R.T; sNv = sN @ R.T
    raster(img, zb, proj(bP), bNv, bUV, bF, tex, light, discard=mask_discarder(masks))
    raster(img, zb, proj(sP), sNv, sUV, sF, tex, light, tint=tint)
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
    if out: im.save(out)
    return im


if __name__ == "__main__":
    stump = sys.argv[1]
    tex = sys.argv[2] if len(sys.argv) > 2 else os.path.join(XANNY, "textures", "Body", "FemaleBody01.png")
    view = sys.argv[3] if len(sys.argv) > 3 else "front"
    out = sys.argv[4] if len(sys.argv) > 4 else "preview.png"
    masks = [int(m) for m in (sys.argv[5].split(",") if len(sys.argv) > 5 else ["3", "4"])]
    render(stump, masks, tex, view, out=out)
