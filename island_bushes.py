# Buissons légers façon DQ7 : massifs ronds et denses, surtout en haie au bord des falaises.
#   1. texture de touffe : une centaine de petites feuilles composées à partir de la planche « LeafSet04 »
#      de l'arbuste BlenderKit → textures/bush_leaves.png
#   2. 4 formes de buisson : une boule sombre (le cœur) couverte de ~70 cartes de touffe,
#      normales « sphériques » (éclairage doux et rond), environ 460 triangles
#   3. placement : haies au bord des falaises (et de l'îlot), grappes au pied des arbres,
#      le long du chemin et quelques massifs isolés
# Chaque buisson est une copie liée d'une des 4 formes (instances pour le web). Relançable.
import bpy, bmesh, math, random, os
import numpy as np
from mathutils import Vector, Matrix
from mathutils.geometry import interpolate_bezier

B = dict(seed=5, tex=512, leaves=230, cards=70)
rng = random.Random(B["seed"])
ROOT = os.path.dirname(bpy.data.filepath)
ile = bpy.data.objects["Ile_DQ7"]

# ---------- 1. texture de touffe ----------
def leaf_sprites():
    """Les 6 feuilles de la planche (couleur + masque), réduites à 85 × 128 px, pointe vers le haut."""
    N = bpy.data.materials["Material.001"].node_tree.nodes
    col, mask = N["Image Texture"].image, N["Image Texture.003"].image
    def px(im):
        a = np.empty(im.size[0] * im.size[1] * 4, np.float32); im.pixels.foreach_get(a)
        return a.reshape(im.size[1], im.size[0], 4)
    c, m = px(col), px(mask)
    out = []
    for row in range(2):
        for k in range(3):
            y0, x0 = row * 512, k * 341
            rgb = c[y0:y0 + 512, x0:x0 + 340, :3].reshape(128, 4, 85, 4, 3).mean((1, 3))
            a = m[y0:y0 + 512, x0:x0 + 340, 0].reshape(128, 4, 85, 4).mean((1, 3))
            out.append(np.dstack([rgb, a]))
    return out

def bilinear(img, u, v):
    h, w = img.shape[:2]
    u = np.clip(u, 0, w - 1.001); v = np.clip(v, 0, h - 1.001)
    u0, v0 = np.floor(u).astype(int), np.floor(v).astype(int)
    fu, fv = (u - u0)[..., None], (v - v0)[..., None]
    a, b = img[v0, u0], img[v0, u0 + 1]
    c, d = img[v0 + 1, u0], img[v0 + 1, u0 + 1]
    return (a * (1 - fu) + b * fu) * (1 - fv) + (c * (1 - fu) + d * fu) * fv

def make_leaf_texture(path):
    S = B["tex"]
    canvas = np.zeros((S, S, 4), np.float32)
    sprites = leaf_sprites()
    c0 = S / 2
    n = B["leaves"]
    for i in range(n):
        sp = sprites[rng.randrange(len(sprites))]
        r = 0.42 * S * rng.random() ** 0.7
        a = rng.uniform(0, math.tau)
        px, py = c0 + r * math.cos(a), c0 + r * math.sin(a)
        H = rng.uniform(38, 64)                                  # hauteur de la feuille (px)
        k = H / sp.shape[0]
        th = a - math.pi / 2 + rng.uniform(-0.7, 0.7)           # pointe vers l'extérieur de la touffe
        if r < 0.08 * S:
            th = rng.uniform(0, math.tau)
        R = int(H * 0.75) + 2
        x0, x1 = max(0, int(px) - R), min(S, int(px) + R)
        y0, y1 = max(0, int(py) - R), min(S, int(py) + R)
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        ox, oy = xx - px, yy - py
        ct, st = math.cos(-th), math.sin(-th)
        u = (ox * ct - oy * st) / k + sp.shape[1] / 2
        v = (ox * st + oy * ct) / k + sp.shape[0] * 0.45    # pivot vers le milieu de la feuille
        inside = (u >= 0) & (u < sp.shape[1] - 1) & (v >= 0) & (v < sp.shape[0] - 1)
        s = bilinear(sp, u, v); s[~inside] = 0
        # feuilles du fond plus sombres, nuances jaune-vert / vert-bleu
        shade = (0.6 + 0.55 * i / n) * rng.uniform(0.85, 1.12)
        hue = np.array([rng.uniform(0.9, 1.15), 1.0, rng.uniform(0.75, 1.0)], np.float32)
        rgb = np.clip(s[..., :3] * shade * hue, 0, 1)
        al = s[..., 3:4]
        dst = canvas[y0:y1, x0:x1]
        dst[..., :3] = rgb * al + dst[..., :3] * (1 - al)
        dst[..., 3:4] = al + dst[..., 3:4] * (1 - al)
    name = "bush_leaves"
    if name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[name])
    im = bpy.data.images.new(name, S, S, alpha=True)
    im.pixels.foreach_set(canvas.ravel())
    im.filepath_raw = path; im.file_format = "PNG"; im.save()
    bpy.data.images.remove(im)

TEX = os.path.join(ROOT, "textures", "bush_leaves.png")
make_leaf_texture(TEX)

# ---------- matériaux Blender ----------
def bush_materials():
    m = bpy.data.materials.get("M_Buisson") or bpy.data.materials.new("M_Buisson")
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial"); b = N.new("ShaderNodeBsdfPrincipled")
    t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(TEX, check_existing=True); t.image.reload()
    hs = N.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 1.15
    hs.inputs["Value"].default_value = 1.5
    L.new(t.outputs["Color"], hs.inputs["Color"]); L.new(hs.outputs["Color"], b.inputs["Base Color"])
    L.new(t.outputs["Alpha"], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = 0.8
    b.inputs["Specular IOR Level"].default_value = 0.2
    L.new(b.outputs["BSDF"], out.inputs["Surface"])
    m.surface_render_method = "DITHERED"
    c = bpy.data.materials.get("M_BuissonCoeur") or bpy.data.materials.new("M_BuissonCoeur")
    c.use_nodes = True
    c.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.025, 0.06, 0.015, 1)
    c.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    return m, c
MAT_LEAF, MAT_CORE = bush_materials()

# ---------- 2. formes de buisson ----------
def make_bush(name, seed, sx, sy, sz, n_cards, card):
    r = random.Random(seed)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    core = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.78)["verts"]
    for v in core:
        d = v.co.normalized()
        v.co = Vector((d.x * sx, d.y * sy, d.z * sz)) * 0.78 * (1 + 0.08 * math.sin(7 * d.x + seed) * math.cos(5 * d.y))
    core_faces = {f for v in core for f in v.link_faces}
    for f in core_faces:
        f.material_index = 1
    for _ in range(n_cards):
        z = r.uniform(-0.3, 1.0); ph = r.uniform(0, math.tau); q = math.sqrt(1 - z * z)
        d = Vector((q * math.cos(ph), q * math.sin(ph), z))
        c = Vector((d.x * sx, d.y * sy, d.z * sz)) * r.uniform(0.8, 1.02)
        n = (d + Vector((r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1))) * 0.35).normalized()
        t = n.orthogonal().normalized(); bb = n.cross(t)
        a = r.uniform(0, math.tau)
        t2 = t * math.cos(a) + bb * math.sin(a); b2 = n.cross(t2)
        s = card * r.uniform(0.8, 1.2) / 2
        vs = [bm.verts.new(c + (t2 * x + b2 * y) * s) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        f = bm.faces.new(vs); f.material_index = 0
        for loop, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[uvl].uv = uv
    zmin = min(v.co.z for v in bm.verts)
    zfloor = zmin + 0.25 * sz                              # base aplatie, posée à z = 0
    for v in bm.verts:
        v.co.z = max(v.co.z, zfloor) - zfloor
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    me.materials.clear(); me.materials.append(MAT_LEAF); me.materials.append(MAT_CORE)
    for p in me.polygons:
        p.use_smooth = True
    # normales « sphériques » : depuis le centre du buisson, un peu relevées → éclairage rond et doux
    h = max(v.co.z for v in me.vertices)
    ctr = Vector((0, 0, h * 0.35))
    normals = []
    for loop in me.loops:
        p = me.vertices[loop.vertex_index].co
        normals.append(((p - ctr).normalized() + Vector((0, 0, 0.35))).normalized())
    me.normals_split_custom_set(normals)
    return me

SHAPES = [
    make_bush("Buisson_A", 1, 1.0, 1.0, 0.75, B["cards"], 0.62),   # boule ronde
    make_bush("Buisson_B", 2, 1.25, 1.0, 0.62, B["cards"], 0.62),  # massif large et bas
    make_bush("Buisson_C", 3, 0.95, 0.95, 0.95, B["cards"], 0.6),  # plus haut
    make_bush("Buisson_D", 4, 1.1, 0.9, 0.7, B["cards"], 0.66),    # irrégulier
]

# ---------- 3. placement ----------
col = bpy.data.collections.get("Buissons")
if not col:
    col = bpy.data.collections.new("Buissons")
    bpy.data.collections["Vegetation"].children.link(col)
for o in list(col.objects):
    bpy.data.objects.remove(o, do_unlink=True)

def ground(x, y):
    ok, loc, nrm, _ = ile.ray_cast(Vector((x, y, 50)), Vector((0, 0, -1)))
    return (loc, nrm) if ok else (None, None)

def path_lines():
    cv = bpy.data.objects["Chemin"]; mw = cv.matrix_world; lines = []
    for sp in cv.data.splines:
        b = sp.bezier_points; pts = []
        for a, c in zip(b[:-1], b[1:]):
            pts += interpolate_bezier(mw @ a.co, mw @ a.handle_right, mw @ c.handle_left, mw @ c.co, 11)[:-1]
        pts.append(mw @ b[-1].co)
        lines.append([Vector((p.x, p.y)) for p in pts])
    return lines
LINES = path_lines()
SEGS = [(a, b) for ln in LINES for a, b in zip(ln[:-1], ln[1:])]

def dist_path(p):
    best = 1e9
    for a, b in SEGS:
        ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
        best = min(best, (p - (a + ab * t)).length)
    return best

# obstacles : troncs, arbustes, pierres (position, rayon)
OBST = [(o.location.xy.copy(), 1.0) for o in bpy.data.objects if o.name.startswith("Arbre_") and not o.parent]
OBST += [(o.location.xy.copy(), 1.9) for o in bpy.data.objects if o.name.startswith("Arbuste_")]
if "Pierres" in bpy.data.collections:
    OBST += [(o.matrix_world.translation.xy.copy(), 0.8 * o.matrix_world.to_scale().x)
             for o in bpy.data.collections["Pierres"].objects]
placed = []

def valid(p, R):
    c, n = ground(p.x, p.y)
    if c is None or c.z < 2.5 or n.z < 0.75:
        return None
    for k in range(6):
        a = k * math.tau / 6
        q, _ = ground(p.x + 0.6 * R * math.cos(a), p.y + 0.6 * R * math.sin(a))
        if q is None or abs(q.z - c.z) > 0.6:
            return None
    if dist_path(p) < 1.8 + 0.7 * R:
        return None
    if any((p - q).length < rq * 0.8 + R * 0.6 for q, rq in OBST):
        return None
    if any((p - q).length < (R + rq) * 0.5 for q, rq in placed):
        return None
    return c, n

def add_bush(p, D):
    """D = diamètre (m)."""
    R = D / 2
    hit = valid(p, R)
    if hit is None:
        return False
    c, n = hit
    me = rng.choice(SHAPES)
    o = bpy.data.objects.new(f"Buisson_{len(col.objects):03d}", me)
    col.objects.link(o)
    s = R * rng.uniform(0.95, 1.05)
    up = n.lerp(Vector((0, 0, 1)), 0.6).normalized()
    rot = up.to_track_quat("Z", "X").to_matrix().to_4x4() @ Matrix.Rotation(rng.uniform(0, math.tau), 4, "Z")
    o.matrix_world = Matrix.Translation(c - up * 0.12 * s) @ rot @ Matrix.Diagonal((s, s * rng.uniform(0.9, 1.1), s * rng.uniform(0.85, 1.15), 1))
    placed.append((p.copy(), R))
    return True

def lip(center, rmin, rmax, step_deg):
    """Points du bord du plateau vus depuis `center` : (angle, point, direction vers la mer)."""
    pts = []
    for k in range(int(360 / step_deg)):
        a = math.radians(k * step_deg); d = Vector((math.cos(a), math.sin(a)))
        r, last = rmin, None
        while r < rmax:
            q, _ = ground(*(center + d * r))
            if q is None or q.z < 2.0:
                break
            last = r; r += 0.2
        if last is not None and r < rmax:
            pts.append((center + d * last, d))
    return pts

def hedge(center, rmin, rmax, step_deg, seg=(6, 18), gap=(2, 6), size=(1.6, 3.2)):
    pts = lip(center, rmin, rmax, step_deg)
    n_ok, s_acc = 0, 0.0
    on, left = True, rng.uniform(*seg)
    prev = pts[0][0]
    cursor = 0.0
    for p, d in pts:
        step = (p - prev).length; prev = p
        s_acc += step; left -= step
        if left <= 0:
            on = not on; left = rng.uniform(*(seg if on else gap))
        if not on or s_acc < cursor:
            continue
        D = rng.uniform(*size)
        inset = 0.25 + 0.55 * D / 2 + rng.uniform(0, 0.5)
        if add_bush(p - d * inset, D):
            n_ok += 1
            if rng.random() < 0.5:                          # second rang, plus petit, vers l'intérieur
                D2 = D * rng.uniform(0.6, 0.85)
                n_ok += add_bush(p - d * (inset + D * 0.55 + D2 * 0.4) + d.orthogonal() * rng.uniform(-0.6, 0.6), D2)
        cursor = s_acc + D * rng.uniform(0.55, 0.85)        # buissons serrés : la haie est continue
    return n_ok

n_edge = hedge(Vector((0.0, 0.0)), 8, 46, 0.4)
n_islet = hedge(Vector((44.0, 25.0)), 0.5, 9, 3.0, seg=(4, 9), gap=(1, 3), size=(1.1, 2.0))

def cluster(p0, count, spread, size):
    n = 0
    for _ in range(count * 4):
        if n >= count:
            break
        q = p0 + Vector((rng.gauss(0, spread), rng.gauss(0, spread)))
        n += add_bush(q, rng.uniform(*size))
    return n

# au pied des arbres
n_trees = 0
for t in [o for o in bpy.data.objects if o.name.startswith("Arbre_") and not o.parent]:
    for _ in range(rng.randint(2, 4)):
        a = rng.uniform(0, math.tau); r = rng.uniform(2.0, 3.4)
        n_trees += add_bush(t.location.xy + Vector((math.cos(a), math.sin(a))) * r, rng.uniform(1.2, 2.2))

# le long du chemin, juste après la zone d'herbe usée
n_path = 0
for ln in LINES:
    L = sum((b - a).length for a, b in zip(ln[:-1], ln[1:]))
    s = rng.uniform(2, 6)
    while s < L:
        t = s
        for a, b in zip(ln[:-1], ln[1:]):
            seg = (b - a).length
            if t <= seg:
                p0 = a + (b - a) * (t / seg); dd = (b - a).normalized(); break
            t -= seg
        side = rng.choice((-1, 1))
        p = p0 + Vector((-dd.y, dd.x)) * side * rng.uniform(4.0, 5.0)
        n_path += cluster(p, rng.randint(1, 3), 0.8, (1.0, 2.0))
        s += rng.uniform(6, 11)

# quelques massifs isolés dans la prairie
n_free, tries = 0, 0
while n_free < 18 and tries < 300:
    tries += 1
    a = rng.uniform(0, math.tau); r = rng.uniform(4, 22)
    p = Vector((math.cos(a) * r, math.sin(a) * r - 2))
    if dist_path(p) > 6:
        n_free += cluster(p, rng.randint(3, 5), 1.1, (1.0, 2.4))

result = {"bord": n_edge, "ilot": n_islet, "arbres": n_trees, "chemin": n_path, "isoles": n_free,
          "total": len(col.objects), "tris_par_forme": [sum(len(p.vertices) - 2 for p in m.polygons) for m in SHAPES]}
