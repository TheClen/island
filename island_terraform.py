# Terraformation d'une île à falaises façon DQ7 Reimagined.
# Exécuter dans Blender : exec(open("island_terraform.py").read())
# 1. champ de hauteur 2D (numpy) -> 2. volume fermé + remesh voxel
# 3. déplacement 3D des parois (colonnes verticales, strates, renflements)
import bpy, bmesh, math
import numpy as np
from mathutils import Vector, noise

P = dict(
    seed=7,
    res=0.15,        # pas de la grille du champ de hauteur (m)
    floor=-2.5,      # fond marin
    top=4.2,         # hauteur moyenne du plateau
    cliff_w=1.1,     # largeur horizontale de la paroi (plus petit = plus vertical)
    terrace=2.0,     # hauteur du gradin supérieur
    talus=0.55,       # hauteur de l'éboulis au pied des falaises
    block=2.0,       # taille des blocs de roche
    voxel=0.14,      # taille de voxel du remesh
    radius=30.0,     # rayon moyen de l'île principale
    name="Ile_DQ7",
)

# ---------- bruit 2D vectorisé ----------
_rng = np.random.default_rng(P["seed"])
_perm = _rng.permutation(256)
_perm = np.concatenate([_perm, _perm])
_vals = _rng.random(256) * 2.0 - 1.0

def vnoise(x, y):
    xi = np.floor(x).astype(np.int64); yi = np.floor(y).astype(np.int64)
    xf = x - xi; yf = y - yi
    u = xf * xf * (3 - 2 * xf); v = yf * yf * (3 - 2 * yf)
    def h(i, j):
        return _vals[_perm[(_perm[i & 255] + j) & 255]]
    a = h(xi, yi); b = h(xi + 1, yi); c = h(xi, yi + 1); d = h(xi + 1, yi + 1)
    return (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v

def fbm(x, y, octaves=5, offset=0.0):
    total = np.zeros_like(x); amp = 1.0; norm = 0.0; f = 1.0
    for o in range(octaves):
        total += amp * vnoise(x * f + offset + o * 17.3, y * f - offset + o * 31.7)
        norm += amp; amp *= 0.5; f *= 2.0
    return total / norm

def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)

def bezier(p0, p1, p2, n):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * np.array(p0) + 2 * (1 - t) * t * np.array(p1) + t ** 2 * np.array(p2)

def dist_curve(X, Y, pts):
    d = np.full(X.shape, 1e9); idx = np.zeros(X.shape, np.int64)
    for i, (px, py) in enumerate(pts):
        di = (X - px) ** 2 + (Y - py) ** 2
        m = di < d; d[m] = di[m]; idx[m] = i
    return np.sqrt(d), idx / (len(pts) - 1)

# ---------- champ de hauteur ----------
def heightfield(X, Y):
    fl, top = P["floor"], P["top"]
    # île principale : disque légèrement ovale, côte découpée par le bruit
    R = P["radius"]
    m_main = np.hypot(X * 0.92, Y * 1.06) - R + 4.5 * fbm(X * 0.03, Y * 0.03, 2, 21.0) + 3.0 * fbm(X * 0.05, Y * 0.05, 4) \
        + 1.6 * fbm(X * 0.14, Y * 0.14, 3, 4.0) + 0.7 * fbm(X * 0.4, Y * 0.4, 3, 5.0)

    H = top + 1.1 * fbm(X * 0.07, Y * 0.07, 3, 3.0) + 0.8 * smoothstep(30, -30, X) \
        + 0.15 * fbm(X * 0.5, Y * 0.5, 3, 7.0)
    s_main = smoothstep(0, P["cliff_w"], -m_main)
    # gradin supérieur : paroi rocheuse côté mer, pente herbeuse côté intérieur
    m_ter = np.hypot((X + 14) * 0.8, Y - 9) - (6.0 + 2.5 * fbm(X * 0.15, Y * 0.15, 3, 11.0))
    w_ter = 0.8 + 5.0 * smoothstep(-2, 6, X + 14)
    s_ter = smoothstep(0, w_ter, -m_ter)
    z = fl + (H - fl) * s_main + P["terrace"] * s_ter * s_main
    # éboulis / banquette rocheuse au pied
    tal = P["talus"] * (0.6 + 0.4 * fbm(X * 0.4, Y * 0.4, 3, 13.0))
    z = np.maximum(z, fl + (tal - fl) * smoothstep(-1.6, 0.2, -m_main))

    m_all = m_main.copy()
    # îlot + aiguilles rocheuses
    for (cx, cy, r, h, w) in [(44, 25, 5.0, 3.4, 0.9), (-8, -34, 1.6, 3.0, 0.5),
                              (40, -14, 1.2, 2.0, 0.4), (-40, 12, 1.0, 1.4, 0.4),
                              (-30, -26, 0.9, 1.8, 0.35)]:
        m = np.hypot(X - cx, Y - cy) - (r + 0.35 * r * fbm(X * 0.5, Y * 0.5, 3, cx))
        hh = h + 0.3 * fbm(X * 0.3, Y * 0.3, 2, cy)
        z = np.maximum(z, fl + (hh - fl) * smoothstep(0, w, -m))
        m_all = np.minimum(m_all, m)
    return z, m_all

# ---------- construction ----------
for o in [o for o in bpy.data.objects if o.name.startswith(P["name"])]:
    bpy.data.objects.remove(o, do_unlink=True)

col = bpy.data.collections.get("Ile") or bpy.data.collections.new("Ile")
if col.name not in bpy.context.scene.collection.children:
    bpy.context.scene.collection.children.link(col)

X0, X1, Y0, Y1 = -52.0, 52.0, -44.0, 44.0
nx = int((X1 - X0) / P["res"]); ny = int((Y1 - Y0) / P["res"])
xs = np.linspace(X0, X1, nx + 1); ys = np.linspace(Y0, Y1, ny + 1)
X, Y = np.meshgrid(xs, ys)
Z, M = heightfield(X, Y)

bm = bmesh.new()
keep = M < 2.5  # on ne garde que les abords des terres
vid = -np.ones(X.shape, np.int64)
verts = []
for j, i in zip(*np.nonzero(keep)):
    vid[j, i] = len(verts)
    verts.append(bm.verts.new((X[j, i], Y[j, i], Z[j, i])))
k00 = keep[:-1, :-1] & keep[:-1, 1:] & keep[1:, 1:] & keep[1:, :-1]
for j, i in zip(*np.nonzero(k00)):
    bm.faces.new((verts[vid[j, i]], verts[vid[j, i + 1]], verts[vid[j + 1, i + 1]], verts[vid[j + 1, i]]))
me = bpy.data.meshes.new(P["name"] + "_hf")
bm.to_mesh(me); bm.free()
hf = bpy.data.objects.new(P["name"] + "_hf", me)
col.objects.link(hf)

# volume fermé puis remesh uniforme
sol = hf.modifiers.new("solid", "SOLIDIFY"); sol.thickness = 1.5; sol.offset = -1; sol.use_rim = True
rem = hf.modifiers.new("remesh", "REMESH"); rem.mode = "VOXEL"; rem.voxel_size = P["voxel"]
dg = bpy.context.evaluated_depsgraph_get()
me2 = bpy.data.meshes.new_from_object(hf.evaluated_get(dg))
bpy.data.objects.remove(hf, do_unlink=True); bpy.data.meshes.remove(me)

# on supprime le dessous immergé (jamais visible)
bm = bmesh.new(); bm.from_mesh(me2)
bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < P["floor"] + 0.4], context="VERTS")
bm.normal_update()

# ---------- sculpture des parois ----------
cliff_layer = bm.verts.layers.float.new("cliff")
for v in bm.verts:
    x, y, z = v.co
    nz = v.normal.z
    c = min(max((0.8 - nz) / 0.5, 0.0), 1.0); c = c * c * (3 - 2 * c)
    v[cliff_layer] = c
    if c > 0.0:
        nh = Vector((v.normal.x, v.normal.y, 0.0))
        if nh.length > 1e-4:
            nh.normalize()
            # blocs : cellules de Voronoï aplaties, chacune décalée d'une quantité propre
            b = P["block"]
            q = Vector((x / b, y / b, z / (b * 1.4)))
            dists, pts = noise.voronoi(q, distance_metric="DISTANCE", exponent=2.5)
            cell = noise.noise(pts[0] * 3.731 + Vector((5.2, 1.3, 7.7)))
            crack = 1.0 - min(max((dists[1] - dists[0]) / 0.25, 0.0), 1.0)
            # strates horizontales : chaque banc a son propre retrait
            band = math.floor((z + 0.5 * noise.noise(Vector((x * 0.15, y * 0.15, 0.0)))) / 1.1)
            bank = noise.noise(Vector((band * 1.618, 0.37, 4.2)))
            cols = 1.0 - abs(noise.noise(Vector((x * 1.1, y * 1.1, z * 0.18))))
            fine = noise.noise(Vector((x * 3.0, y * 3.0, z * 1.5)))
            big = noise.noise(Vector((x * 0.2, y * 0.2, z * 0.25)))
            disp = c * (0.45 * cell - 0.07 * crack + 0.22 * bank + 0.22 * cols * cols
                        + 0.06 * fine + 0.5 * big)
            v.co += nh * disp
    # éboulis au ras de l'eau : galets arrondis
    low = min(max((1.5 - z) / 0.7, 0.0), 1.0)
    if low > 0.0:
        dists, pts = noise.voronoi(Vector((x, y, z * 1.5)) / 0.7, distance_metric="DISTANCE")
        boulder = 1.0 - min(dists[0] / 0.8, 1.0)
        v.co += v.normal * low * (1.0 - 0.5 * c) * 0.8 * boulder * boulder
        v[cliff_layer] = max(c, low)
    if c < 1.0:
        v.co.z += (1.0 - c) * 0.07 * noise.noise(Vector((x * 1.6, y * 1.6, 3.3)))

bm.to_mesh(me2); bm.free()
me2.name = P["name"]
for p in me2.polygons:
    p.use_smooth = True
ob = bpy.data.objects.new(P["name"], me2)
col.objects.link(ob)
result = {"verts": len(me2.vertices), "faces": len(me2.polygons)}
