# Pierres de l'île : 4 formes de rocher procédurales, puis placement.
#   - gros rochers (0,6 → 3,4 m) en groupes au bord du plateau, au-dessus des falaises
#   - petites pierres (8 → 45 cm) autour du chemin, surtout dans la zone d'herbe usée
# Chaque pierre est une copie liée d'une des 4 formes (léger pour le web : instances).
# Relançable : les pierres précédentes sont supprimées.
import bpy, bmesh, math, random, os
from mathutils import Vector, Matrix, Euler, noise
from mathutils.geometry import interpolate_bezier

R = dict(seed=11, n_edge_groups=14, n_path=110, n_path_medium=12)
rng = random.Random(R["seed"])
ROOT = os.path.dirname(bpy.data.filepath)
ile = bpy.data.objects["Ile_DQ7"]

col = bpy.data.collections.get("Pierres")
if not col:
    col = bpy.data.collections.new("Pierres")
    bpy.data.collections["Ile"].children.link(col)
for o in list(col.objects):
    bpy.data.objects.remove(o, do_unlink=True)

# ---------- 1. formes de rocher ----------
def make_rock(name, seed, sx, sy, sz, facet):
    """Icosphère déformée : bruit multi-échelle + facettes, base aplatie posée à z = 0, hauteur ≈ sz."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)   # 1 280 triangles
    off = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
    for v in bm.verts:
        n = v.co.normalized()
        d, amp, f = 0.0, 0.32, 1.1
        for _ in range(4):
            d += amp * noise.noise(n * f + off)
            amp *= 0.5; f *= 2.1
        d -= facet * abs(noise.noise(n * 2.2 + off * 0.7))   # plans de cassure
        p = n * (1.0 + d)
        v.co = Vector((p.x * sx, p.y * sy, p.z * sz))
    zmin = -0.55 * sz                                      # base plate (enterrée)
    for v in bm.verts:
        v.co.z = max(v.co.z, zmin)
    zs = [v.co.z for v in bm.verts]
    h = max(zs) - min(zs)
    for v in bm.verts:
        v.co.z = (v.co.z - min(zs)) / h                    # hauteur 1, base à 0
        v.co.x /= h; v.co.y /= h
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me

SHAPES = [
    make_rock("Rocher_A", 1, 1.3, 1.0, 0.8, 0.25),   # galet allongé
    make_rock("Rocher_B", 2, 1.0, 1.0, 0.95, 0.35),  # bloc rond
    make_rock("Rocher_C", 3, 1.4, 1.2, 0.6, 0.30),   # dalle plate
    make_rock("Rocher_D", 4, 1.1, 0.9, 1.1, 0.45),   # bloc anguleux
]

# matériau : même calcaire que les falaises (Poly Haven « marble_cliff_04 »), plus gris et clair
def rock_material():
    m = bpy.data.materials.get("M_Rocher") or bpy.data.materials.new("M_Rocher")
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial"); b = N.new("ShaderNodeBsdfPrincipled")
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / 1.2, 1 / 1.2, 1 / 1.2)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    def tex(path, nc):
        t = N.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(os.path.join(ROOT, path), check_existing=True)
        t.image.colorspace_settings.name = "Non-Color" if nc else "sRGB"
        t.projection = "BOX"; t.projection_blend = 0.3
        L.new(mp.outputs["Vector"], t.inputs["Vector"])
        return t
    c = tex("textures/marble_cliff_04/marble_cliff_04_diff_2k.jpg", False)
    n = tex("textures/marble_cliff_04/marble_cliff_04_nor_gl_2k.jpg", True)
    r = tex("textures/marble_cliff_04/marble_cliff_04_rough_2k.jpg", True)
    hs = N.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 0.55
    hs.inputs["Value"].default_value = 0.85
    L.new(c.outputs["Color"], hs.inputs["Color"])
    L.new(hs.outputs["Color"], b.inputs["Base Color"])
    L.new(r.outputs["Color"], b.inputs["Roughness"])
    nm = N.new("ShaderNodeNormalMap"); L.new(n.outputs["Color"], nm.inputs["Color"])
    L.new(nm.outputs["Normal"], b.inputs["Normal"])
    L.new(b.outputs["BSDF"], out.inputs["Surface"])
    return m
MAT = rock_material()
for me in SHAPES:
    me.materials.clear(); me.materials.append(MAT)

# ---------- outils de placement ----------
def ground(x, y):
    ok, loc, nrm, _ = ile.ray_cast(Vector((x, y, 50)), Vector((0, 0, -1)))
    return (loc, nrm) if ok else (None, None)

def path_segments():
    cv = bpy.data.objects["Chemin"]; mw = cv.matrix_world
    segs, lines = [], []
    for sp in cv.data.splines:
        b = sp.bezier_points; pts = []
        for a, c in zip(b[:-1], b[1:]):
            pts += interpolate_bezier(mw @ a.co, mw @ a.handle_right, mw @ c.handle_left, mw @ c.co, 11)[:-1]
        pts.append(mw @ b[-1].co)
        ln = [Vector((p.x, p.y)) for p in pts]
        lines.append(ln)
        segs += list(zip(ln[:-1], ln[1:]))
    return segs, lines
SEGS, LINES = path_segments()

def dist_path(p):
    best = 1e9
    for a, b in SEGS:
        ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
        best = min(best, (p - (a + ab * t)).length)
    return best

# végétation existante à éviter (rayon d'exclusion)
AVOID = [(o.location.xy.copy(), 2.6) for o in bpy.data.objects if o.name.startswith("Arbre_") and not o.parent]
AVOID += [(o.location.xy.copy(), 2.2) for o in bpy.data.objects if o.name.startswith("Arbuste_")]
placed = []   # (xy, rayon)

def free(p, r):
    if any((p - q).length < r + rq for q, rq in AVOID):
        return False
    return all((p - q).length > (r + rq) * 0.9 for q, rq in placed)

def on_plateau(p, r):
    """Sol plat sous toute l'empreinte de la pierre."""
    c, n = ground(p.x, p.y)
    if c is None or c.z < 2.5 or n.z < 0.8:
        return None
    for k in range(6):
        a = k * math.tau / 6
        q, _ = ground(p.x + r * math.cos(a), p.y + r * math.sin(a))
        if q is None or abs(q.z - c.z) > 0.5:
            return None
    return c, n

def near_edge(p, reach):
    """Vrai si le plateau s'arrête (falaise) à moins de `reach` mètres."""
    c, _ = ground(p.x, p.y)
    if c is None:
        return True
    for k in range(12):
        a = k * math.tau / 12
        q, _ = ground(p.x + reach * math.cos(a), p.y + reach * math.sin(a))
        if q is None or q.z < c.z - 1.5:
            return True
    return False

def add_rock(p, size, sink=0.22, tilt=10):
    """size = largeur approximative (m)."""
    hit = on_plateau(p, size * 0.4)
    if hit is None:
        return False
    c, n = hit
    shape = rng.choice(SHAPES)
    o = bpy.data.objects.new(f"Pierre_{len(col.objects):03d}", shape)
    col.objects.link(o)
    s = size / 1.6                                     # une forme fait ~1,6 de large pour 1 de haut
    h = s * rng.uniform(0.75, 1.15)
    up = n.lerp(Vector((0, 0, 1)), 0.5).normalized()   # à moitié incliné comme le sol
    rot = up.to_track_quat("Z", "X").to_matrix().to_4x4()
    rot = rot @ Matrix.Rotation(rng.uniform(0, math.tau), 4, "Z")
    rot = rot @ Euler((math.radians(rng.uniform(-tilt, tilt)), math.radians(rng.uniform(-tilt, tilt)), 0)).to_matrix().to_4x4()
    o.matrix_world = Matrix.Translation(c - up * (sink * h)) @ rot @ Matrix.Diagonal((s, s * rng.uniform(0.8, 1.1), h, 1))
    placed.append((p.copy(), size * 0.5))
    return True

# ---------- 2. gros rochers en bord d'île ----------
n_big = 0
tries = 0
groups = 0
while groups < R["n_edge_groups"] and tries < 4000:
    tries += 1
    a = rng.uniform(0, math.tau); r = rng.uniform(18, 33)
    p = Vector((math.cos(a) * r / 0.92, math.sin(a) * r / 1.06))
    size = rng.uniform(1.8, 3.4)
    if dist_path(p) < 3.5 + size * 0.5 or not free(p, size * 0.5):
        continue
    if not near_edge(p, size * 0.5 + 1.6) or near_edge(p, size * 0.45):
        continue
    if not add_rock(p, size):
        continue
    groups += 1; n_big += 1
    # 1 à 3 rochers plus petits autour (groupe naturel)
    for _ in range(rng.randint(1, 3)):
        for _t in range(12):
            q = p + Vector((rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized() * rng.uniform(size * 0.6, size * 1.3)
            s2 = size * rng.uniform(0.3, 0.6)
            if dist_path(q) > 3.0 + s2 * 0.5 and free(q, s2 * 0.5) and not near_edge(q, s2 * 0.45) and add_rock(q, s2):
                n_big += 1
                break

# ---------- 3. petites pierres autour du chemin ----------
def along(line, frac):
    ln = LINES[line]
    lens = [(b - a).length for a, b in zip(ln[:-1], ln[1:])]
    t = frac * sum(lens)
    for (a, b), L in zip(zip(ln[:-1], ln[1:]), lens):
        if t <= L:
            d = (b - a).normalized()
            return a + (b - a) * (t / L), Vector((-d.y, d.x))
        t -= L
    d = (ln[-1] - ln[-2]).normalized()
    return ln[-1], Vector((-d.y, d.x))

def scatter_path(n, smin, smax, dmin, dmax, sink):
    k, tries = 0, 0
    total = [sum((b - a).length for a, b in zip(ln[:-1], ln[1:])) for ln in LINES]
    while k < n and tries < n * 40:
        tries += 1
        line = 0 if rng.random() < total[0] / sum(total) else 1
        p0, nrm = along(line, rng.random())
        d = rng.triangular(dmin, dmax, (dmin + dmax) * 0.55)   # surtout dans la zone d'herbe usée
        p = p0 + nrm * rng.choice((-1, 1)) * d
        size = smin + (smax - smin) * rng.random() ** 2.2      # beaucoup de petites, peu de moyennes
        if not free(p, size * 0.5) or near_edge(p, 1.5):
            continue
        if add_rock(p, size, sink=sink, tilt=20):
            k += 1
    return k

n_small = scatter_path(R["n_path"], 0.08, 0.45, 0.3, 3.4, 0.3)
n_med = scatter_path(R["n_path_medium"], 0.5, 0.9, 1.8, 3.6, 0.25)

result = {"gros": n_big, "petites": n_small, "moyennes": n_med, "total": len(col.objects),
          "tris_par_forme": [sum(len(p.vertices) - 2 for p in m.polygons) for m in SHAPES]}
