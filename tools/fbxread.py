"""Minimal binary FBX reader: enough to pull mesh geometry, UVs and skin clusters."""
import struct, zlib

class Node:
    __slots__ = ("name", "props", "children")
    def __init__(self, name, props, children):
        self.name, self.props, self.children = name, props, children
    def find(self, name):
        for c in self.children:
            if c.name == name:
                return c
        return None
    def findall(self, name):
        return [c for c in self.children if c.name == name]
    def __repr__(self):
        return f"Node({self.name!r}, {len(self.props)} props, {len(self.children)} children)"

_ARR = {b"f": ("f", 4), b"d": ("d", 8), b"l": ("q", 8), b"i": ("i", 4), b"b": ("?", 1)}

def _read_prop(buf, pos):
    t = buf[pos:pos + 1]; pos += 1
    if t == b"Y": return struct.unpack_from("<h", buf, pos)[0], pos + 2
    if t == b"C": return bool(buf[pos]), pos + 1
    if t == b"I": return struct.unpack_from("<i", buf, pos)[0], pos + 4
    if t == b"F": return struct.unpack_from("<f", buf, pos)[0], pos + 4
    if t == b"D": return struct.unpack_from("<d", buf, pos)[0], pos + 8
    if t == b"L": return struct.unpack_from("<q", buf, pos)[0], pos + 8
    if t in _ARR:
        n, enc, clen = struct.unpack_from("<III", buf, pos); pos += 12
        raw = buf[pos:pos + clen]; pos += clen
        if enc == 1: raw = zlib.decompress(raw)
        fmt, _ = _ARR[t]
        return list(struct.unpack("<%d%s" % (n, fmt), raw)), pos
    if t in (b"S", b"R"):
        n = struct.unpack_from("<I", buf, pos)[0]; pos += 4
        v = buf[pos:pos + n]; pos += n
        return (v.decode("utf-8", "replace") if t == b"S" else v), pos
    raise ValueError(f"bad prop type {t!r} at {pos}")

def _read_node(buf, pos, wide):
    if wide:
        end, nprops, _plen = struct.unpack_from("<QQQ", buf, pos); pos += 24
    else:
        end, nprops, _plen = struct.unpack_from("<III", buf, pos); pos += 12
    nlen = buf[pos]; pos += 1
    if end == 0:
        return None, pos
    name = buf[pos:pos + nlen].decode("ascii", "replace"); pos += nlen
    props = []
    for _ in range(nprops):
        v, pos = _read_prop(buf, pos); props.append(v)
    children = []
    sentinel = 25 if wide else 13
    while pos < end:
        if end - pos == sentinel and buf[pos:end] == b"\0" * sentinel:
            pos = end; break
        child, pos = _read_node(buf, pos, wide)
        if child is None: break
        children.append(child)
    return Node(name, props, children), end

def load(path):
    buf = open(path, "rb").read()
    assert buf[:18] == b"Kaydara FBX Binary", "not a binary FBX"
    version = struct.unpack_from("<I", buf, 23)[0]
    wide = version >= 7500
    pos, top = 27, []
    while pos < len(buf):
        n, pos = _read_node(buf, pos, wide)
        if n is None: break
        top.append(n)
    return Node("root", [version], top)

def prop70(node):
    """Properties70 -> dict name -> values"""
    out = {}
    p = node.find("Properties70")
    if p:
        for c in p.children:
            out[c.props[0]] = c.props[4:]
    return out

def extract_skinned_meshes(path):
    """Return list of dicts: name, verts[(x,y,z)], polys[[idx..]], uv per polygon-vertex, uv_index,
    normals per polygon-vertex, clusters {bone: (indices, weights, transform, transformLink)}, bone_names,
    plus model global transform info."""
    root = load(path)
    objs = root.find("Objects"); conns = root.find("Connections")
    byid = {}
    for o in objs.children:
        byid[o.props[0]] = o
    parent_of = {}; children_of = {}
    for c in conns.children:
        if c.props[0] in ("OO", "OP"):
            child, par = c.props[1], c.props[2]
            parent_of.setdefault(child, []).append(par)
            children_of.setdefault(par, []).append(child)
    def name_of(o):
        return o.props[1].split("\x00")[0] if isinstance(o.props[1], str) else str(o.props[1])
    meshes = []
    for oid, o in byid.items():
        if o.name != "Geometry" or (len(o.props) > 2 and o.props[2] != "Mesh"):
            continue
        verts = o.find("Vertices").props[0]
        verts = [tuple(verts[i:i + 3]) for i in range(0, len(verts), 3)]
        pvi = o.find("PolygonVertexIndex").props[0]
        polys, cur = [], []
        for v in pvi:
            if v < 0:
                cur.append(~v); polys.append(cur); cur = []
            else:
                cur.append(v)
        uvl = o.find("LayerElementUV")
        uv = uvi = None; uvmap = None
        if uvl:
            uv = uvl.find("UV").props[0]; uv = [tuple(uv[i:i + 2]) for i in range(0, len(uv), 2)]
            ui = uvl.find("UVIndex"); uvi = ui.props[0] if ui else None
            uvmap = (uvl.find("MappingInformationType").props[0], uvl.find("ReferenceInformationType").props[0])
        nl = o.find("LayerElementNormal"); normals = None; nmap = None
        if nl:
            nn = nl.find("Normals").props[0]; normals = [tuple(nn[i:i + 3]) for i in range(0, len(nn), 3)]
            nmap = (nl.find("MappingInformationType").props[0], nl.find("ReferenceInformationType").props[0])
            ni = nl.find("NormalsIndex"); nmap = nmap + ((ni.props[0] if ni else None),)
        clusters = {}
        for did in children_of.get(oid, []):
            d = byid.get(did)
            if d is None or d.name != "Deformer": continue
            for cid in children_of.get(did, []):
                cl = byid.get(cid)
                if cl is None or cl.name != "Deformer": continue
                bone = None
                for bid in children_of.get(cid, []):
                    b = byid.get(bid)
                    if b is not None and b.name == "Model":
                        bone = name_of(b)
                idx = cl.find("Indexes"); w = cl.find("Weights")
                clusters[bone or name_of(cl)] = (
                    idx.props[0] if idx else [], w.props[0] if w else [],
                    cl.find("Transform").props[0] if cl.find("Transform") else None,
                    cl.find("TransformLink").props[0] if cl.find("TransformLink") else None)
        model = None
        for pid in parent_of.get(oid, []):
            m = byid.get(pid)
            if m is not None and m.name == "Model": model = m
        meshes.append(dict(name=name_of(model) if model else name_of(o), verts=verts, polys=polys, uv=uv,
                           uv_index=uvi, uv_map=uvmap, normals=normals, normal_map=nmap, clusters=clusters,
                           model_props=prop70(model) if model else {}))
    gs = prop70(root.find("GlobalSettings")) if root.find("GlobalSettings") else {}
    return meshes, gs

if __name__ == "__main__":
    import sys
    ms, gs = extract_skinned_meshes(sys.argv[1])
    print({k: v for k, v in gs.items() if "Axis" in k or "Scale" in k})
    for m in ms:
        print(m["name"], "verts", len(m["verts"]), "polys", len(m["polys"]), "uvmap", m["uv_map"],
              "nmap", m["normal_map"][:2] if m["normal_map"] else None, "clusters", len(m["clusters"]))
        xs = list(zip(*m["verts"]))
        print("  bbox", [(round(min(a), 3), round(max(a), 3)) for a in xs])
        print("  props", {k: v for k, v in m["model_props"].items() if "Lcl" in k or "Geometric" in k})
        print("  bones", sorted(m["clusters"])[:40])
