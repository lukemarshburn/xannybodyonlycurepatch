"""Refit The Only Cure+ prosthesis meshes from the vanilla body to Xanny Body.

Every vertex is described relative to the nearest point of the vanilla limb surface (offset along the
surface normal); the same offset is re-applied on Xanny's limb at the matching spot. The resulting
displacement is faded out for parts far from the skin and smoothed over the mesh, so sockets and
sleeves hug Xanny's arm/leg while hooks, hands and blades move rigidly with them.
"""
import os, re, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Body, TOC, OUT_MEDIA, VANILLA_BODY, xfile

SRC = os.path.join(TOC, "models_X", "Prosthesis")
DST = os.path.join(OUT_MEDIA, "models_X", "Prosthesis")
FADE_NEAR, FADE_FAR = 0.015, 0.06   # metres from the skin: full fit .. rigid
SMOOTH_RADIUS = 0.025
MAX_PULL = 0.012     # cap on any single vertex's pull before smoothing


def closest_on_tris(P, A, B, C):
    """closest points on triangles (A,B,C: (m,3)) for points P (n,3). returns (dist2 (n,m), points (n,m,3))"""
    P = P[:, None, :]
    ab = B - A; ac = C - A; ap = P - A
    d1 = (ab * ap).sum(-1); d2 = (ac * ap).sum(-1)
    bp = P - B; d3 = (ab * bp).sum(-1); d4 = (ac * bp).sum(-1)
    cp = P - C; d5 = (ab * cp).sum(-1); d6 = (ac * cp).sum(-1)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    denom = va + vb + vc; denom = np.where(np.abs(denom) < 1e-20, 1e-20, denom)
    v = vb / denom; w = vc / denom
    res = A + ab * v[..., None] + ac * w[..., None]
    # edge / vertex regions
    def sel(mask, val):
        nonlocal res
        res = np.where(mask[..., None], val, res)
    t_ab = d1 / np.where(np.abs(d1 - d3) < 1e-20, 1e-20, d1 - d3)
    sel((vc <= 0) & (d1 >= 0) & (d3 <= 0), A + ab * t_ab[..., None])
    t_ac = d2 / np.where(np.abs(d2 - d6) < 1e-20, 1e-20, d2 - d6)
    sel((vb <= 0) & (d2 >= 0) & (d6 <= 0), A + ac * t_ac[..., None])
    t_bc = (d4 - d3) / np.where(np.abs((d4 - d3) + (d5 - d6)) < 1e-20, 1e-20, (d4 - d3) + (d5 - d6))
    sel((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), B + (C - B) * t_bc[..., None])
    sel((d1 <= 0) & (d2 <= 0), np.broadcast_to(A, res.shape))
    sel((d3 >= 0) & (d4 <= d3), np.broadcast_to(B, res.shape))
    sel((d6 >= 0) & (d5 <= d6), np.broadcast_to(C, res.shape))
    d = ((res - P) ** 2).sum(-1)
    return d, res


class Surface:
    def __init__(self, V, tris, normals, bones_of_tri):
        self.A, self.B, self.C = V[tris[:, 0]], V[tris[:, 1]], V[tris[:, 2]]
        self.N = normals; self.bones = bones_of_tri

    def query(self, P, allowed):
        m = np.array([b in allowed for b in self.bones])
        A, B, C, N = self.A[m], self.B[m], self.C[m], self.N[m]
        outq = np.zeros_like(P); outn = np.zeros_like(P)
        for s in range(0, len(P), 64):
            d, pts = closest_on_tris(P[s:s + 64], A, B, C)
            j = d.argmin(1)
            outq[s:s + 64] = pts[np.arange(len(j)), j]
            outn[s:s + 64] = N[j]
        return outq, outn


def tri_normals(A, B, C):
    n = np.cross(B - A, C - A); return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def vanilla_surface(gender):
    x = xfile.XMesh(VANILLA_BODY[gender]); V = np.array(x.verts); F = np.array(x.faces)
    W = x.bone_weights(); dom = [max(w, key=w.get) if w else "" for w in W]
    VN = np.array(x.normals)
    n = tri_normals(V[F[:, 0]], V[F[:, 1]], V[F[:, 2]])
    # orient by stored vertex normals
    s = np.sign((n * VN[F].mean(1)).sum(1)); n *= s[:, None]
    return Surface(V, F, n, [dom[f[0]] for f in F])


def xanny_surface(body):
    tris = body.tris
    F = np.array([[c[0] for c in t] for t in tris])
    V = body.V
    n = tri_normals(V[F[:, 0]], V[F[:, 1]], V[F[:, 2]])
    vn = np.array([np.mean([c[2] for c in t], axis=0) for t in tris])
    s = np.sign((n * vn).sum(1)); n *= s[:, None]
    dom = [max(body.W[f[0]], key=body.W[f[0]].get) if body.W[f[0]] else "" for f in F]
    return Surface(V, F, n, dom)


def limb_bones(name):
    side = "L" if "_L_" in name or name.endswith("_L") else "R"
    leg = "Leg" in name
    if leg:
        return {f"Bip01_{side}_Thigh", f"Bip01_{side}_Calf"}
    # hands/feet are always gone when a prosthesis is worn: never let their surface drive the fit
    return {f"Bip01_{side}_UpperArm", f"Bip01_{side}_Forearm", f"Bip01_{side}_Clavicle"}


def refit(path, van, xan, out_path):
    x = xfile.XMesh(path)
    P = np.array(x.verts)
    allowed = limb_bones(os.path.basename(path))
    q, n = van.query(P, allowed)
    h = ((P - q) * n).sum(1)
    tangential = (P - q) - h[:, None] * n
    q2, n2 = xan.query(q, allowed)
    target = q2 + n2 * h[:, None] + tangential
    d = target - P
    dist = np.linalg.norm(P - q, axis=1)
    fade = np.clip((FADE_FAR - dist) / (FADE_FAR - FADE_NEAR), 0, 1)
    d *= fade[:, None]
    mag = np.linalg.norm(d, axis=1, keepdims=True)
    d *= np.minimum(1.0, MAX_PULL / (mag + 1e-12))
    # spatial smoothing; far parts take the displacement of the nearest fitted region so they stay attached
    D = np.zeros_like(d)
    for i in range(len(P)):
        r = np.linalg.norm(P - P[i], axis=1)
        k = np.exp(-(r / SMOOTH_RADIUS) ** 2) * (0.05 + fade)
        D[i] = (k[:, None] * d).sum(0) / k.sum()
    newP = P + D
    x.write(out_path, verts=[tuple(v) for v in newP])
    rebind(out_path, BODY_FOR_REBIND)
    return float(np.linalg.norm(D, axis=1).max()), float(np.linalg.norm(D, axis=1).mean())


BODY_FOR_REBIND = None


def rebind(path, body):
    """Swap each SkinWeights offset matrix for Xanny's own bind pose. The refitted vertices sit on
    Xanny's T-pose body, so they must be skinned with the bind pose that body was skinned with."""
    t = open(path, encoding="utf-8").read()
    def sub(m):
        bone = m.group(1)
        new = body.offset_matrix_text(bone)
        if new is None: return m.group(0)
        block = m.group(0)
        old = re.findall(r"(-?\d+\.\d+(?:,\s*-?\d+\.\d+){15});;", block)
        if not old: return block
        return block.replace(old[-1] + ";;", new + ";;")
    t = re.sub(r'SkinWeights\s*\{\s*"([^"]+)";.*?\}', sub, t, flags=re.S)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)


def main(only=None):
    global BODY_FOR_REBIND
    os.makedirs(DST, exist_ok=True)
    surf = {}; bodies = {}
    for g in ("Female", "Male"):
        bodies[g] = Body(g)
        surf[g] = (vanilla_surface(g), xanny_surface(bodies[g]))
    stats = {}
    for f in sorted(os.listdir(SRC)):
        if not f.endswith(".X") or "_Ground" in f: continue
        if only and only not in f: continue
        stem = f[:-2]
        if not (stem.endswith("_F") or stem.endswith("_M")): continue
        g = "Female" if stem.endswith("_F") else "Male"
        BODY_FOR_REBIND = bodies[g]
        mx, mean = refit(os.path.join(SRC, f), *surf[g], os.path.join(DST, f))
        stats[f] = (round(mx, 4), round(mean, 4))
        print(f"{f:34s} max={mx*1000:5.1f}mm mean={mean*1000:5.1f}mm", flush=True)
    json.dump(stats, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prosthesis_stats.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
