"""Build The Only Cure+ stump meshes cut from Xanny Body's own body meshes.

For every TOC stump model:
  1. take the Xanny body faces the stump item's masks hide (plus one ring of overlap so no seam shows),
  2. clip them with a plane across the limb at the depth where TOC's own stump ends,
  3. close the cut with a slightly domed cap,
  4. write a skinned .X that reuses TOC's file (skeleton frames, material) around the new mesh.

The stump keeps Xanny's body UVs, so it is drawn with the character's own skin texture.
"""
import os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import caps
from common import Body, TOC, OUT_MEDIA, VANILLA_BODY, MASK_NAMES, masked, xfile

AMP_XML = os.path.join(TOC, "clothing", "clothingItems")
AMP_MODELS = os.path.join(TOC, "models_X", "Amputation")

LIMB_AXIS = {  # side -> (root joint, tip joint) by limb group
    ("Left", "arm"): ("Bip01_L_UpperArm", "Bip01_L_Hand"),
    ("Right", "arm"): ("Bip01_R_UpperArm", "Bip01_R_Hand"),
    ("Left", "leg"): ("Bip01_L_Thigh", "Bip01_L_Foot"),
    ("Right", "leg"): ("Bip01_R_Thigh", "Bip01_R_Foot"),
}
DOME = 0.35      # cap bulge as a fraction of the cut radius
OVERLAP_RINGS = 0   # visible body around the stump may carry painted clothes: never redraw it


def stump_models():
    """yield (model_name, masks)"""
    for f in sorted(os.listdir(AMP_XML)):
        if not f.startswith("Amputation_"): continue
        t = open(os.path.join(AMP_XML, f), encoding="utf-8").read()
        masks = [int(x) for x in re.findall(r"<m_Masks>(\d+)</m_Masks>", t)]
        for mdl in re.findall(r"<m_(?:Alt)?(?:Male|Female)Model>Amputation.([^<]+)</", t):
            yield mdl, masks, f[:-4]


def lerp_corner(a, b, t, V, W):
    """interpolate two corners -> new free vertex (pos, uv, normal, weights)"""
    pa, pb = V[a[0]], V[b[0]]
    pos = pa + (pb - pa) * t
    uv = tuple(np.array(a[1]) + (np.array(b[1]) - np.array(a[1])) * t)
    n = np.array(a[2]) + (np.array(b[2]) - np.array(a[2])) * t
    wa, wb = W[a[0]], W[b[0]]
    w = {k: wa.get(k, 0) * (1 - t) + wb.get(k, 0) * t for k in set(wa) | set(wb)}
    return (pos, uv, n, w)


def build(body, masks, axis_root, axis_tip, cut_depth):
    V, W = body.V, body.W
    origin = body.joint(axis_root)
    axis = body.joint(axis_tip) - origin; axis /= np.linalg.norm(axis)
    depth = lambda p: float(np.dot(p - origin, axis))

    # --- 1. faces under the masks, then one ring of neighbours (welded by position)
    key = lambda vi: tuple(np.round(V[vi], 4))
    tri_in = []
    for t in body.tris:
        uvc = np.mean([c[1] for c in t], axis=0)
        # the patched masks are built from whole faces (shrunk 1 px): a face is hidden iff its centre is
        tri_in.append(masked(masks, *uvc))
    tri_in = np.array(tri_in)
    for _ in range(OVERLAP_RINGS):
        keys = {key(c[0]) for t, i in zip(body.tris, tri_in) if i for c in t}
        tri_in = np.array([i or any(key(c[0]) in keys for c in t) for t, i in zip(body.tris, tri_in)])

    # only keep the part on the body side of the limb root band (don't spill onto the far side of the torso)
    out_tris = []   # list of 3 "free vertices" (pos, uv, normal, weights)
    cut_segments = []
    plane = cut_depth
    for t, inside in zip(body.tris, tri_in):
        if not inside: continue
        d = [depth(V[c[0]]) - plane for c in t]
        if all(x > 0 for x in d):
            continue  # entirely past the cut: removed with the limb
        corners = [(V[c[0]], c[1], np.array(c[2]), W[c[0]]) for c in t]
        if all(x <= 0 for x in d):
            out_tris.append(corners); continue
        # clip polygon against plane (keep d<=0)
        poly = []; seg = []
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]; da, db = d[i], d[(i + 1) % 3]
            if da <= 0: poly.append(corners[i])
            if (da <= 0) != (db <= 0):
                nv = lerp_corner(a, b, da / (da - db), V, W)
                poly.append(nv); seg.append(nv)
        for j in range(1, len(poly) - 1):
            out_tris.append([poly[0], poly[j], poly[j + 1]])
        if len(seg) == 2: cut_segments.append(seg)

    # --- 2b. skirt: the game blends masks into a smaller, filtered texture, so where the stump meets
    # visible body the body loses a sliver wider than the face edge and a hairline gap shows ("lines drawn
    # on the arm"). Push the stump's open edges (not the cut) a few mm outward along the skin and a hair
    # off it, so the stump always overlaps the body there instead of meeting it exactly.
    out_tris = out_tris + _skirt_faces(body, tri_in, out_tris, depth, plane)

    # --- 3. cap: fan per cut segment towards the domed centre of its loop
    cap_tris = []
    if cut_segments:
        pts = np.array([s[0][0] for s in cut_segments] + [s[1][0] for s in cut_segments])
        # group segments into loops by connectivity (several loops would mean the plane cut two
        # pieces, e.g. fingers; fan each loop to its own centre)
        groups = [_close_chain(g) for g in _loops(cut_segments)]
        for g in groups:
            gp = np.array([p for s in g for p in (s[0][0], s[1][0])])
            centre = gp.mean(0)
            radius = np.linalg.norm(gp - centre, axis=1).mean()
            apex = centre + axis * radius * DOME
            wsum = {}
            for s in g:
                for v in s:
                    for k, x in v[3].items(): wsum[k] = wsum.get(k, 0) + x
            tot = sum(wsum.values()); wc = {k: x / tot for k, x in wsum.items()}
            for a, b in g:
                uvm = tuple((np.array(a[1]) + np.array(b[1])) / 2)
                ca = (a[0], a[1], _cap_normal(a[0], centre, axis), a[3])
                cb = (b[0], b[1], _cap_normal(b[0], centre, axis), b[3])
                cc = (apex, uvm, axis.copy(), wc)
                tri = [cb, ca, cc]
                gn = np.cross(tri[1][0] - tri[0][0], tri[2][0] - tri[0][0])
                if np.dot(gn, axis) < 0: tri = [ca, cb, cc]
                cap_tris.append(tri)
    return out_tris, cap_tris, axis


SKIRT = 0.009      # metres past the masked area along the skin: the game blends the body texture at 256 px (~3.8 mm per texel on Xanny), so mask edges blur by a texel or more
SKIRT_LIFT = 0.0003  # and off the skin, so the overlap always draws the stump (no z-fighting)


def _lerp_free(a, b, t):
    w = {k: a[3].get(k, 0) * (1 - t) + b[3].get(k, 0) * t for k in set(a[3]) | set(b[3])}
    return (a[0] + (b[0] - a[0]) * t, tuple(np.array(a[1]) + (np.array(b[1]) - np.array(a[1])) * t),
            np.array(a[2]) + (np.array(b[2]) - np.array(a[2])) * t, w)


def _clip_below(tri, vals, level):
    """keep the part of a triangle (free vertices) where vals <= level"""
    d = [v - level for v in vals]
    if all(x <= 0 for x in d): return [tri]
    if all(x > 0 for x in d): return []
    poly = []
    for i in range(3):
        a, b = tri[i], tri[(i + 1) % 3]; da, db = d[i], d[(i + 1) % 3]
        if da <= 0: poly.append(a)
        if (da <= 0) != (db <= 0): poly.append(_lerp_free(a, b, da / (da - db)))
    return [[poly[0], poly[j], poly[j + 1]] for j in range(1, len(poly) - 1)]


def _seg_dist(P, A, B):
    """distance from points P (n,3) to the nearest of segments A-B (m,3)"""
    AB = B - A; L2 = (AB * AB).sum(1); L2[L2 < 1e-18] = 1e-18
    out = np.full(len(P), 1e9)
    for s in range(0, len(P), 256):
        p = P[s:s + 256][:, None, :]
        t = np.clip(((p - A) * AB).sum(-1) / L2, 0, 1)
        q = A + AB * t[..., None]
        out[s:s + 256] = np.sqrt(((p - q) ** 2).sum(-1)).min(1)
    return out


def _skirt_faces(body, tri_in, tris, depth, plane):
    """the visible body faces right around the stump's open edge (not the cut), clipped to a band SKIRT
    wide and lifted SKIRT_LIFT off the skin. They are real body faces with the body's own uvs, so the
    overlap shows exactly the skin underneath while covering the blurred mask edge."""
    k = lambda p: tuple(np.round(p, 5))
    edges = {}
    for t in tris:
        for i in range(3):
            a, b = t[i][0], t[(i + 1) % 3][0]
            edges.setdefault(tuple(sorted((k(a), k(b)))), []).append((a, b))
    segs = [uses[0] for e, uses in edges.items() if len(uses) == 1
            and not (abs(depth(uses[0][0]) - plane) < 1e-5 and abs(depth(uses[0][1]) - plane) < 1e-5)]
    if not segs: return []
    A = np.array([s[0] for s in segs]); B = np.array([s[1] for s in segs])
    lo, hi = np.minimum(A, B).min(0) - 0.05, np.maximum(A, B).max(0) + 0.05
    V = body.V; out = []
    for t, inside in zip(body.tris, tri_in):
        if inside: continue
        P = np.array([V[c[0]] for c in t])
        if (P < lo).all(0).any() or (P > hi).all(0).any(): continue
        dist = _seg_dist(P, A, B)
        if dist.min() > SKIRT: continue
        free = [(V[c[0]], c[1], np.array(c[2]), body.W[c[0]]) for c in t]
        for piece in _clip_below(free, list(dist), SKIRT):
            for piece2 in _clip_below(piece, [depth(c[0]) for c in piece], plane):
                lifted = []
                for (p, uv, n, w) in piece2:
                    nn = np.array(n, float); nn /= (np.linalg.norm(nn) + 1e-12)
                    lifted.append((p + nn * SKIRT_LIFT, uv, n, w))
                out.append(lifted)
    return out


def _cap_normal(p, centre, axis):
    r = p - centre; r = r - axis * np.dot(r, axis)
    n = axis * 0.6 + (r / (np.linalg.norm(r) + 1e-9)) * 0.4
    return n / np.linalg.norm(n)


def _close_chain(segs):
    """A cut ring can be open: near the shoulder the plane also crosses armpit faces that belong to the
    (visible) torso, so the masked part of the cross-section is a C, not an O. Bridge the two loose ends
    so the cap fans over the whole disc instead of leaving a wedge open."""
    k = lambda p: tuple(np.round(p, 4))
    count, ends = {}, {}
    for s in segs:
        for v in s:
            count[k(v[0])] = count.get(k(v[0]), 0) + 1; ends[k(v[0])] = v
    loose = [ends[key] for key, n in count.items() if n == 1]
    if len(loose) == 2:
        return segs + [(loose[0], loose[1])]
    return segs


def _loops(segs):
    """union-find segments sharing an endpoint"""
    parent = list(range(len(segs)))
    def find(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    ends = {}
    for i, s in enumerate(segs):
        for v in s:
            k = tuple(np.round(v[0], 4))
            if k in ends: parent[find(i)] = find(ends[k])
            else: ends[k] = i
    groups = {}
    for i in range(len(segs)): groups.setdefault(find(i), []).append(segs[i])
    return [g for g in groups.values() if len(g) >= 3]


def to_mesh(tris, flip):
    """weld identical free vertices; return arrays"""
    verts, uvs, norms, weights, faces = [], [], [], [], []
    index = {}
    for t in tris:
        f = []
        for (p, uv, n, w) in t:
            k = (round(p[0], 6), round(p[1], 6), round(p[2], 6), round(uv[0], 6), round(uv[1], 6),
                 round(n[0], 3), round(n[1], 3), round(n[2], 3))
            if k not in index:
                index[k] = len(verts)
                # the game skins with at most 4 bones per vertex: keep the strongest 4
                w = dict(sorted(((b, x) for b, x in w.items() if x > 1e-4), key=lambda kv: -kv[1])[:4])
                tw = sum(w.values()) or 1.0
                verts.append(p); uvs.append(uv); norms.append(n / (np.linalg.norm(n) + 1e-9))
                weights.append({b: x / tw for b, x in w.items()})
            f.append(index[k])
        if len(set(f)) < 3: continue
        faces.append(f[::-1] if flip else f)
    return verts, uvs, norms, weights, faces


def offset_matrices(template_path, body=None):
    """bone -> SkinWeights offset matrix text: Xanny's own bind pose first (its female body is bound
    differently from vanilla's), then TOC's file, then the vanilla body for bones Xanny doesn't skin"""
    mats = {}
    if body is not None:
        for bone in body.bind:
            mats[bone] = body.offset_matrix_text(bone)
    for p in (template_path,) + tuple(VANILLA_BODY.values()):
        t = open(p, encoding="utf-8").read()
        for m in re.finditer(r'SkinWeights\s*\{\s*"([^"]+)";(.*?)\}', t, re.S):
            bone = m.group(1)
            if bone in mats: continue
            mat = re.findall(r"(-?\d+\.\d+(?:,-?\d+\.\d+){15});;", m.group(2))
            if mat: mats[bone] = mat[-1]
    return mats


def mesh_text(name, material, verts, uvs, norms, weights, faces, mats):
    L = [f" Mesh {name} {{", f"  {len(verts)};"]
    L.append(",\n".join("  %.6f;%.6f;%.6f;" % tuple(v) for v in verts) + ";")
    L.append(f"  {len(faces)};")
    L.append(",\n".join("  3;%d,%d,%d;" % tuple(f) for f in faces) + ";")
    L += ["", "  MeshNormals {", f"   {len(norms)};"]
    L.append(",\n".join("   %.6f;%.6f;%.6f;" % tuple(n) for n in norms) + ";")
    L.append(f"   {len(faces)};")
    L.append(",\n".join("   3;%d,%d,%d;" % tuple(f) for f in faces) + ";")
    L += ["  }", "", "  MeshMaterialList {", "   1;", f"   {len(faces)};"]
    L.append(",\n".join("   0" for _ in faces) + ";")
    L += [f"   {{ {material} }}", "  }", "", "  MeshTextureCoords c1 {", f"   {len(uvs)};"]
    L.append(",\n".join("   %.6f;%.6f;" % tuple(u) for u in uvs) + ";")
    L.append("  }")
    bones = {}
    for i, w in enumerate(weights):
        for b, x in w.items(): bones.setdefault(b, []).append((i, x))
    bones = {b: l for b, l in bones.items() if b in mats}
    maxv = max((len(w) for w in weights), default=1)
    maxf = max((len({b for i in f for b in weights[i]}) for f in faces), default=1)
    L += ["", "  XSkinMeshHeader {", f"   {maxv};", f"   {maxf};", f"   {len(bones)};", "  }"]
    for b, l in sorted(bones.items()):
        L += ["", "  SkinWeights {", f'   "{b}";', f"   {len(l)};"]
        L.append(",\n".join(f"   {i}" for i, _ in l) + ";")
        L.append(",\n".join("   %.6f" % x for _, x in l) + ";")
        L.append(f"   {mats[b]};;")
        L.append("  }")
    L.append(" }")
    return "\n".join(L)


def write_x(template_path, out_path, verts, uvs, norms, weights, faces, body=None, name=None):
    x = xfile.XMesh(template_path)
    t = x.text
    if name and name != x.mesh_name:
        # rename the mesh and its frame so the file stands on its own
        t = t.replace("Frame " + x.mesh_name + " {", "Frame " + name + " {")
        x = _Renamed(x, t, name)
    material = re.search(r"\{\s*([^\s{}]+)\s*\}\s*\}\s*\n\s*MeshTextureCoords", t)
    material = material.group(1) if material else re.search(r"Material\s+(\S+)\s*\{", t).group(1)
    mats = offset_matrices(template_path, body)
    t = x.text
    new = mesh_text(x.mesh_name, material, verts, uvs, norms, weights, faces, mats)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(t[:x.mesh_start] + new + t[x.mesh_end:])


class _Renamed:
    """re-locate the Mesh block after renaming text in a template"""
    def __init__(self, x, text, name):
        import re as _re
        m = _re.search(r"\n\s*Mesh\s+" + _re.escape(x.mesh_name) + r"\s*\{", text)
        self.text = text; self.mesh_name = name
        self.mesh_start = m.start() + 1
        self.mesh_end = xfile._block_end(text, m.start())


def write_tris(template_path, out_path, tris, body, name=None):
    """weld, fix winding to agree with normals, and write a skinned .X"""
    verts, uvs, norms, weights, faces = to_mesh(tris, False)
    Vn = np.array(verts); Nn = np.array(norms); fixed = []
    for f in faces:
        gn = np.cross(Vn[f[1]] - Vn[f[0]], Vn[f[2]] - Vn[f[0]])
        fixed.append(f if np.dot(gn, Nn[f].mean(0)) >= 0 else f[::-1])
    write_x(template_path, out_path, verts, uvs, norms, weights, fixed, body, name)
    return len(verts), len(fixed)


def vanilla_extent(model, root, tip, body):
    x = xfile.XMesh(os.path.join(AMP_MODELS, model + ".X"))
    origin = body.joint(root); axis = body.joint(tip) - origin; axis /= np.linalg.norm(axis)
    return float(np.max((np.array(x.verts) - origin) @ axis))


CUTS = {}


def masked_min_depth(body, masks, root, tip):
    """smallest depth along the limb of masked faces that belong to the limb's own far bones"""
    origin = body.joint(root); axis = body.joint(tip) - origin; axis /= np.linalg.norm(axis)
    side = "_L_" if "_L_" in tip else "_R_"
    best = 1e9
    for t in body.tris:
        w = body.W[t[0][0]]
        if not w: continue
        b = max(w, key=w.get)
        if side not in b or not any(k in b for k in ("Foot", "Toe", "Hand", "Finger", "Calf", "Forearm")): continue
        uvc = np.mean([c[1] for c in t], axis=0)
        if masked(masks, *uvc):
            best = min(best, min(float(np.dot(body.V[c[0]] - origin, axis)) for c in t))
    return best


def model_info(model):
    gender = "Female" if model.endswith("Female") else "Male"
    side = "Left" if "Left" in model else "Right"
    group = "arm" if model.startswith("ArmStump") else "leg"
    return gender, side, group


def hidden_tris(tris, cap):
    """a single near-zero triangle tucked inside the stump end: the cap's 'nothing' alternative model,
    used while a sleeve, trouser leg or prosthesis covers the stump"""
    ring = [c for t in cap for c in t[:2]] or [c for t in tris for c in t]
    centre = np.mean([c[0] for c in ring], axis=0)
    src = min(ring, key=lambda c: np.linalg.norm(c[0] - centre))
    n = np.array(src[2]); n = n / (np.linalg.norm(n) + 1e-9)
    p = centre - n * 0.005
    off = [np.array([0, 0, 0]), np.array([1e-5, 0, 0]), np.array([0, 1e-5, 0])]
    return [[(p + o, (0.5, 0.5), n, src[3]) for o in off]]


def main(only=None):
    bodies = {g: Body(g) for g in ("Female", "Male")}
    # the masks the game actually applies to a Xanny body: Xanny's own folders, with the patch's arm masks
    # (chest moved out - see make_masks.py)
    import make_masks
    effective = make_masks.build(bodies)
    def item_mask(gender, mask_ids):
        arr = None
        for m in mask_ids:
            a = effective[gender][MASK_NAMES[m]]
            arr = a if arr is None else (arr | a)
        return arr
    out_dir = os.path.join(OUT_MEDIA, "models_X", "Amputation")
    report = []
    for model, masks, item in stump_models():
        if only and only not in model: continue
        gender, side, group = model_info(model)
        root, tip = LIMB_AXIS[(side, group)]
        body = bodies[gender]
        masks = item_mask(gender, masks)
        cut = vanilla_extent(model, root, tip, body) * 0.97
        tris, cap, axis = build(body, masks, root, tip, cut)
        if not cap:
            # the mask ends before TOC's cut depth (e.g. Xanny's female foot): cut just inside the mask edge
            cut = masked_min_depth(body, masks, root, tip) + 0.006
            tris, cap, axis = build(body, masks, root, tip, cut)
        template = os.path.join(AMP_MODELS, model + ".X")
        nv, nf = write_tris(template, os.path.join(out_dir, model + ".X"), tris + cap, body)
        # wound cap overlay (separate item, own texture) + its empty alternative model; only for the main
        # stump models - under a prosthesis the cap uses the empty model anyway
        cf = 0
        if "Prost" not in model:
          cap_tris = caps.build_cap(tris, cap, body.joint(root), axis, cut)
          cv, cf = write_tris(template, os.path.join(OUT_MEDIA, "models_X", "TOCXanny", "Cap_" + model + ".X"),
                              cap_tris, body, name="Cap_" + model)
          write_tris(template, os.path.join(OUT_MEDIA, "models_X", "TOCXanny", "CapHidden_" + model + ".X"),
                     hidden_tris(tris, cap), body, name="CapHidden_" + model)
        CUTS[model] = (body.joint(root) + axis * cut).tolist()
        report.append(f"{model:38s} cut={cut:.3f} verts={nv:5d} faces={nf:5d} cap={len(cap)} capmesh={cf}")
        print(report[-1], flush=True)
    import json
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cuts.json"), "w") as f:
        json.dump(CUTS, f, indent=1)
    return report


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
