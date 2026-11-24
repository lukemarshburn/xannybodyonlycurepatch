"""Wound caps: a thin overlay worn on top of each stump that carries the fresh/healed wound look.

The stump itself keeps the character's skin texture (so it matches Xanny Body exactly); the cap is a
separate mesh hovering just off the stump end, like Xanny's own tattoo layers, with its own texture:
  * the domed end of the stump  -> polar UVs, wound in the middle of the texture
  * a short band up the limb    -> outer ring of the texture, fading to transparent
"""
import os
import numpy as np

OFFSET = 0.0008     # metres off the skin (Xanny's tattoo layers sit 0.63 mm off)
BAND = 0.012        # how far up the limb the wound edge reaches
CAP_R = 0.6         # texture radius (0..1) where the stump end meets the band
RIM_OVERHANG = 0.0015  # metres the wound disc reaches past the stump's rim
BAND_RADIUS = 1.6   # band only on faces within this many cut-radii of the limb axis


def _basis(axis):
    up = np.array([0.0, 1.0, 0.0]) if abs(axis[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(axis, up); e1 /= np.linalg.norm(e1)
    e2 = np.cross(axis, e1)
    return e1, e2


def _lerp(a, b, t):
    pa, pb = a[0], b[0]
    w = {k: a[3].get(k, 0) * (1 - t) + b[3].get(k, 0) * t for k in set(a[3]) | set(b[3])}
    return (pa + (pb - pa) * t, tuple(np.array(a[1]) + (np.array(b[1]) - np.array(a[1])) * t),
            np.array(a[2]) + (np.array(b[2]) - np.array(a[2])) * t, w)


def _clip_keep_above(tris, f, level):
    """keep the part of each triangle where f(pos) >= level"""
    out = []
    for t in tris:
        d = [f(c[0]) - level for c in t]
        if all(x >= 0 for x in d): out.append(list(t)); continue
        if all(x < 0 for x in d): continue
        poly = []
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]; da, db = d[i], d[(i + 1) % 3]
            if da >= 0: poly.append(a)
            if (da >= 0) != (db >= 0): poly.append(_lerp(a, b, da / (da - db)))
        for j in range(1, len(poly) - 1):
            out.append([poly[0], poly[j], poly[j + 1]])
    return out


def build_cap(out_tris, cap_tris, origin, axis, cut):
    """-> list of triangles of free vertices (pos, uv, normal, weights) for the overlay mesh"""
    if not cap_tris:
        return []
    depth = lambda p: float(np.dot(p - origin, axis))
    loop = np.array([c[0] for t in cap_tris for c in t[:2]])
    centre = loop.mean(0) - axis * np.dot(loop.mean(0) - origin, axis) + axis * cut
    radius = float(np.mean(np.linalg.norm((loop - centre) - np.outer((loop - centre) @ axis, axis), axis=1)))
    e1, e2 = _basis(axis)

    def polar(p, r):
        v = p - centre; v = v - axis * np.dot(v, axis)
        a = np.arctan2(np.dot(v, e2), np.dot(v, e1))
        return (0.5 + 0.5 * r * np.cos(a), 0.5 + 0.5 * r * np.sin(a))

    # skin normal of every stump vertex on the cut, so the cap rim is lifted exactly like the band's first
    # ring and they share the same points (no gap for the stump's own skin to show through as a pale line)
    key = lambda p: tuple(np.round(p, 5))
    skin_n = {}
    for t in out_tris:
        for c in t:
            if abs(depth(c[0]) - cut) < 1e-5:
                n = np.array(c[2], float); skin_n.setdefault(key(c[0]), []).append(n / (np.linalg.norm(n) + 1e-9))
    def lift(c):
        ns = skin_n.get(key(c[0]))
        if ns:
            n = np.sum(ns, axis=0)
        else:
            v = c[0] - centre; n = v - axis * np.dot(v, axis)
        n = n / (np.linalg.norm(n) + 1e-9)
        return c[0] + n * OFFSET

    out = []
    # 1. stump end (the fan built for the stump)
    for t in cap_tris:
        a, b, apex = t
        tri = []
        for c in (a, b):
            # reach a little past the stump's rim so its skin-coloured end never peeks out at the edge
            r = c[0] - centre; r = r - axis * np.dot(r, axis); r = r / (np.linalg.norm(r) + 1e-9)
            tri.append((lift(c) + r * RIM_OVERHANG, polar(c[0], CAP_R), np.array(c[2]), c[3]))
        uv_apex = (0.5, 0.5)
        tri.append((apex[0] + axis * OFFSET, uv_apex, np.array(apex[2]), apex[3]))
        out.append(tri)
    # 2. band: stump surface just above the cut, near the limb only
    def radial(p):
        v = p - centre; v = v - axis * np.dot(v, axis); return float(np.linalg.norm(v))
    near = [t for t in out_tris if all(radial(c[0]) <= radius * BAND_RADIUS for c in t)]
    band = _clip_keep_above(near, depth, cut - BAND)
    for t in band:
        tri = []
        for c in t:
            p = c[0]; n = np.array(c[2]); n = n / (np.linalg.norm(n) + 1e-9)
            r = CAP_R + (1 - CAP_R) * min(1.0, max(0.0, (cut - depth(p)) / BAND))
            q = lift(c) if abs(depth(p) - cut) < 1e-5 else p + n * OFFSET
            tri.append((q, polar(p, r), n, c[3]))
        out.append(tri)
    return out
