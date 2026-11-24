"""Paint the wound-cap textures (polar layout: wound in the centre, fading edge on the outer ring).

Output: media/textures/TOCXanny/Caps/cap_<state>_<tint>.png
  state: fresh | healed      tint: t1..t6 (Xanny skin tones) | zombie
textureChoices index used by the Lua = state_index * 7 + tint_index (t1=0 .. t6=5, zombie=6).
"""
import os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Body, XANNY, OUT_MEDIA
from caps import CAP_R

SIZE = 512
STATES = ["fresh", "healed"]
TINTS = ["t1", "t2", "t3", "t4", "t5", "t6", "zombie"]
OUT = os.path.join(OUT_MEDIA, "textures", "TOCXanny", "Caps")


def skin_colours():
    """mean upper-arm colour of each Xanny tone (+ a zombie decay skin), sampled through the body UVs"""
    body = Body("Female")
    uvs = []
    for t in body.tris:
        w = body.W[t[0][0]]
        if w and max(w, key=w.get) in ("Bip01_L_UpperArm", "Bip01_L_Forearm"):
            uvs.append(np.mean([c[1] for c in t], axis=0))
    uvs = np.array(uvs)
    def sample(path):
        a = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
        h, w = a.shape[:2]
        xs = np.clip((uvs[:, 0] % 1) * w, 0, w - 1).astype(int); ys = np.clip((uvs[:, 1] % 1) * h, 0, h - 1).astype(int)
        return np.median(a[ys, xs], axis=0)
    base = os.path.join(XANNY, "textures", "Body")
    cols = [sample(os.path.join(base, "XannyBody54", "BodyVariants", f"CURRENT_Clean_Tone0{i}_nude.png")) for i in range(1, 7)]
    zdir = os.path.join(base, "XannyDecay57", "F")
    zfile = sorted(os.listdir(zdir))[0]
    cols.append(sample(os.path.join(zdir, zfile)))
    return cols


def noise(rng, size, scales=(4, 8, 16, 32, 64), weights=(0.4, 0.25, 0.15, 0.12, 0.08)):
    out = np.zeros((size, size), np.float32)
    for s, w in zip(scales, weights):
        g = rng.random((s, s)).astype(np.float32)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((size, size), Image.BICUBIC)
        out += w * np.asarray(im, np.float32) / 255
    return (out - out.min()) / (out.max() - out.min() + 1e-9)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def paint(state, skin, zombie, seed):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)
    u = (x + 0.5) / SIZE * 2 - 1; v = (y + 0.5) / SIZE * 2 - 1
    r = np.sqrt(u * u + v * v); th = np.arctan2(v, u)
    n1 = noise(rng, SIZE); n2 = noise(rng, SIZE, (8, 16, 32, 64, 128)); n3 = noise(rng, SIZE, (3, 6, 12, 24, 48))
    skin = np.array(skin, np.float32)
    rgb = np.zeros((SIZE, SIZE, 3), np.float32); alpha = np.zeros((SIZE, SIZE), np.float32)
    cap = r <= CAP_R
    rr = r / CAP_R                       # 0 centre .. 1 rim of the stump end
    edge = CAP_R + 0.02 * (n3 - 0.5)      # ragged wound edge
    if state == "fresh":
        dark = np.array([70, 8, 10] if zombie else [92, 12, 14], np.float32)
        bright = np.array([110, 30, 22] if zombie else [168, 28, 26], np.float32)
        flesh = dark + (bright - dark) * n2[..., None]
        # fat/muscle layer near the rim, a pale bone section in the middle
        fat = np.array([196, 160, 110], np.float32)
        flesh = flesh + (fat - flesh) * (smoothstep(0.80, 0.88, rr) * (1 - smoothstep(0.9, 0.97, rr)) * 0.12 * n1)[..., None]
        bone_r = 0.16 + 0.02 * (n3 - 0.5)
        bone = np.array([222, 210, 184], np.float32) * (0.85 + 0.15 * n1[..., None])
        marrow = np.array([120, 24, 24], np.float32)
        bone_mask = (rr < bone_r).astype(np.float32)
        marrow_mask = (rr < bone_r * 0.45).astype(np.float32)
        flesh = flesh * (1 - bone_mask[..., None]) + bone * bone_mask[..., None]
        flesh = flesh * (1 - marrow_mask[..., None]) + marrow * marrow_mask[..., None]
        # rim: darker clotted blood rather than a pale skin lip (read as a line in game)
        rim = smoothstep(0.90, 1.0, rr)[..., None]
        flesh = flesh * (1 - rim * 0.45)
        rgb[cap] = flesh[cap]; alpha[cap] = 1
        # band: blood smeared and dripping up the limb, transparent where there is none
        band = ~cap
        t = (r - CAP_R) / (1 - CAP_R)    # 0 at the rim .. 1 at the end of the band
        streak = noise(rng, SIZE, (24, 48, 96), (0.5, 0.3, 0.2))
        streaks = np.interp(np.mod(th, 2 * np.pi), np.linspace(0, 2 * np.pi, SIZE), streak[SIZE // 2])
        reach = 0.20 + 0.45 * streaks ** 2     # how far each drip runs (fraction of the short band)
        cover = (1 - smoothstep(reach * 0.6, reach, t)) * (0.75 + 0.25 * n2)
        cover = np.where(t < 0.12, np.maximum(cover, 1 - smoothstep(0.05, 0.12, t)), cover)
        blood = (np.array([80, 6, 8], np.float32) if zombie else np.array([120, 10, 12], np.float32)) * (0.8 + 0.3 * n1[..., None])
        rgb[band] = blood[band]; alpha[band] = np.clip(cover[band], 0, 1)
    else:
        scar = skin * 0.55 + np.array([214, 128, 126], np.float32) * 0.45
        if zombie:
            scar = skin * 0.75 + np.array([120, 70, 70], np.float32) * 0.25
        # puckered scar tissue: radial folds pulled toward a seam across the middle
        folds = 0.5 + 0.5 * np.sin(th * 9 + n1 * 14 + n3 * 8)
        shade = 1 - 0.06 * folds * np.clip(1 - rr, 0, 1) ** 1.5 - 0.10 * np.clip(1 - rr, 0, 1) ** 2 + 0.08 * (n2 - 0.5)
        col = scar * shade[..., None]
        seam = np.exp(-(((v + 0.03 * (n3 - 0.5)) / CAP_R) / 0.05) ** 2) * (1 - smoothstep(0.7, 0.9, rr))
        col = col * (1 - 0.30 * seam[..., None]) + np.array([150, 70, 72], np.float32) * 0.30 * seam[..., None]
        # blend into the skin towards the rim
        lip = smoothstep(0.75, 1.0, rr)[..., None]
        col = col * (1 - lip) + skin * lip
        rgb[cap] = col[cap]; alpha[cap] = 1
        band = ~cap
        t = (r - CAP_R) / (1 - CAP_R)
        red = skin * 0.8 + np.array([200, 110, 110], np.float32) * 0.2
        rgb[band] = red
        alpha[band] = np.clip((1 - smoothstep(0.0, 0.35 + 0.15 * n3, t)) * 0.7, 0, 1)[band]
    alpha[r > 1] = 0
    alpha = np.where(r <= edge, np.maximum(alpha, (r <= CAP_R) * 1.0), alpha)
    img = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8)
    return Image.fromarray(img, "RGBA")


def main():
    os.makedirs(OUT, exist_ok=True)
    cols = skin_colours()
    for si, state in enumerate(STATES):
        for ti, tint in enumerate(TINTS):
            im = paint(state, cols[ti], tint == "zombie", seed=1000 + ti + 31 * si)
            im.save(os.path.join(OUT, f"cap_{state}_{tint}.png"), optimize=True)
    print("tones:", [tuple(int(c) for c in col) for col in cols])
    print(len(STATES) * len(TINTS), "textures in", OUT)


if __name__ == "__main__":
    main()
