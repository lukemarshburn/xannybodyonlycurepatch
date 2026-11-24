"""Reader/writer for the text DirectX .X skinned meshes used by Project Zomboid.

Only the parts we need are parsed (vertex positions, faces, normals, UVs, skin weights);
everything else in the file is kept verbatim so a rewritten file stays identical apart from
the edited blocks.
"""
import re

_NUM = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")

def _block_end(text, start):
    """index just past the '}' closing the block whose '{' is at/after start"""
    i = text.index("{", start); depth = 0
    while True:
        c = text[i]
        if c == "{": depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0: return i + 1
        i += 1

class XMesh:
    def __init__(self, path):
        self.path = path
        self.text = open(path, encoding="utf-8", errors="replace").read()
        t = self.text
        m = None
        for mm in re.finditer(r"\n\s*Mesh\s+([^\s{]*)\s*\{", t):
            m = mm; break
        if m is None: raise ValueError("no Mesh in " + path)
        self.mesh_name = m.group(1)
        self.mesh_start = m.start() + 1
        self.mesh_end = _block_end(t, m.start())
        body = t[m.end():self.mesh_end]
        # --- header: vertices then faces (before first sub-block)
        first_sub = re.search(r"\n\s*[A-Za-z]+\s*[^\s{]*\s*\{", body)
        head = body[:first_sub.start()] if first_sub else body
        nums = _NUM.findall(head)
        p = 0
        nv = int(nums[p]); p += 1
        self.verts = [tuple(float(nums[p + 3 * i + k]) for k in range(3)) for i in range(nv)]; p += 3 * nv
        nf = int(nums[p]); p += 1
        self.faces = []
        for _ in range(nf):
            k = int(nums[p]); p += 1
            self.faces.append([int(x) for x in nums[p:p + k]]); p += k
        self.vert_span = self._span(m.end(), "verts", nv)
        self.sub = {}
        for sm in re.finditer(r"\n(\s*)(MeshNormals|MeshTextureCoords|SkinWeights|XSkinMeshHeader|MeshMaterialList|VertexDuplicationIndices)\b[^{]*\{", body):
            s = m.end() + sm.start() + 1
            e = _block_end(t, m.end() + sm.start())
            self.sub.setdefault(sm.group(2), []).append((s, e))
        # normals
        self.normals = None; self.normal_faces = None
        if "MeshNormals" in self.sub:
            s, e = self.sub["MeshNormals"][0]
            nums = _NUM.findall(t[t.index("{", s) + 1:e])
            n = int(nums[0])
            self.normals = [tuple(float(nums[1 + 3 * i + k]) for k in range(3)) for i in range(n)]
            q = 1 + 3 * n; nfn = int(nums[q]); q += 1; self.normal_faces = []
            for _ in range(nfn):
                k = int(nums[q]); q += 1; self.normal_faces.append([int(x) for x in nums[q:q + k]]); q += k
        self.uvs = None
        if "MeshTextureCoords" in self.sub:
            s, e = self.sub["MeshTextureCoords"][0]
            nums = _NUM.findall(t[t.index("{", s) + 1:e])
            n = int(nums[0]); self.uvs = [(float(nums[1 + 2 * i]), float(nums[2 + 2 * i])) for i in range(n)]
        self.skin = {}
        for s, e in self.sub.get("SkinWeights", []):
            inner = t[t.index("{", s) + 1:e - 1]
            bone = re.search(r'"([^"]*)"', inner).group(1)
            rest = inner[inner.index('"' + bone + '"') + len(bone) + 2:]
            nums = _NUM.findall(rest)
            n = int(nums[0])
            idx = [int(x) for x in nums[1:1 + n]]
            w = [float(x) for x in nums[1 + n:1 + 2 * n]]
            self.skin[bone] = (idx, w)

    def _span(self, start, what, n):
        # span of the vertex-position list: from first number after count to the ';' ending it
        t = self.text
        mm = re.compile(r"\s*(\d+)\s*;").match(t, start)
        s = mm.end()
        # n entries of 'x;y;z;' separated by ',' and ended by ';'
        pos = s
        for i in range(n):
            for k in range(3):
                nm = _NUM.search(t, pos); pos = t.index(";", nm.end()) + 1
            # separator
            sep = re.compile(r"\s*[,;]").match(t, pos); pos = sep.end()
        return (s, pos)

    def bone_weights(self):
        """per-vertex dict bone->weight"""
        out = [dict() for _ in self.verts]
        for b, (idx, w) in self.skin.items():
            for i, ww in zip(idx, w):
                if ww > 0: out[i][b] = out[i].get(b, 0) + ww
        return out

    def write(self, path, verts=None, normals=None, uvs=None):
        """Write a copy replacing vertex positions (and optionally normals / uvs)."""
        t = self.text
        edits = []
        if verts is not None:
            assert len(verts) == len(self.verts)
            s, e = self.vert_span
            body = ",\n".join("  %.6f;%.6f;%.6f;" % v for v in verts) + ";"
            edits.append((s, e, "\n" + body))
        if normals is not None and self.normals is not None:
            assert len(normals) == len(self.normals)
            s, e = self.sub["MeshNormals"][0]
            ob = t.index("{", s) + 1
            mm = re.compile(r"\s*(\d+)\s*;").match(t, ob)
            pos = mm.end()
            for i in range(len(self.normals)):
                for k in range(3):
                    nm = _NUM.search(t, pos); pos = t.index(";", nm.end()) + 1
                pos = re.compile(r"\s*[,;]").match(t, pos).end()
            body = ",\n".join("   %.6f;%.6f;%.6f;" % n for n in normals) + ";"
            edits.append((mm.end(), pos, "\n" + body))
        if uvs is not None and self.uvs is not None:
            assert len(uvs) == len(self.uvs)
            s, e = self.sub["MeshTextureCoords"][0]
            ob = t.index("{", s) + 1
            mm = re.compile(r"\s*(\d+)\s*;").match(t, ob)
            pos = mm.end()
            for i in range(len(self.uvs)):
                for k in range(2):
                    nm = _NUM.search(t, pos); pos = t.index(";", nm.end()) + 1
                pos = re.compile(r"\s*[,;]").match(t, pos).end()
            body = ",\n".join("   %.6f;%.6f;" % u for u in uvs) + ";"
            edits.append((mm.end(), pos, "\n" + body))
        for s, e, rep in sorted(edits, reverse=True):
            t = t[:s] + rep + t[e:]
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(t)

if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        x = XMesh(p)
        xs = list(zip(*x.verts))
        print(p.split("/")[-1], x.mesh_name, "v", len(x.verts), "f", len(x.faces), "n", len(x.normals or []),
              "uv", len(x.uvs or []), "bones", sorted(x.skin),
              "bbox", [(round(min(a), 3), round(max(a), 3)) for a in xs])
