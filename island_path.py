# Chemin de terre sur le plateau.
# Le tracé est la courbe « Chemin » (modifiable dans Blender : déplacer ses points puis relancer ce script).
# Le script :
#   1. crée la courbe si elle n'existe pas (deux branches en Y),
#   2. calcule pour chaque sommet de l'île un masque « chemin » (0 → 1) avec des bords irréguliers,
#   3. creuse légèrement le terrain sous le chemin (relançable : l'ancien creusement est annulé d'abord),
#   4. écrit le tracé échantillonné dans web/path.json pour la page web.
import bpy, json, math, os
import numpy as np
from mathutils import Vector, noise
from mathutils.geometry import interpolate_bezier

P = dict(width=2.2, feather=0.7, edge_noise=0.35, depth=0.12, steps=10)
ROOT = os.path.dirname(bpy.data.filepath)
ile = bpy.data.objects["Ile_DQ7"]

# ---------- 1. courbe éditable ----------
BRANCHES = [
    # bord sud → centre → montée sur le gradin
    [(11, -24), (5, -15), (-2, -6), (2, 3), (-4, 11), (-10, 13), (-15, 10)],
    # embranchement vers le belvédère nord-est, face à l'îlot
    [(2, 3), (8, 13), (16, 17), (23, 17)],
]
cv = bpy.data.objects.get("Chemin")
if not cv:
    cu = bpy.data.curves.new("Chemin", "CURVE"); cu.dimensions = "3D"
    for pts in BRANCHES:
        sp = cu.splines.new("BEZIER"); sp.bezier_points.add(len(pts) - 1)
        for bp, (x, y) in zip(sp.bezier_points, pts):
            bp.co = (x, y, 8.0)
            bp.handle_left_type = bp.handle_right_type = "AUTO"
    cv = bpy.data.objects.new("Chemin", cu)
    bpy.data.collections["Ile"].objects.link(cv)
    cv.hide_render = True

def sample(curve_obj, steps):
    """Polylignes 2D (x, y) en coordonnées monde, une par spline."""
    mw = curve_obj.matrix_world
    lines = []
    for sp in curve_obj.data.splines:
        bps = sp.bezier_points
        pts = []
        for a, b in zip(bps[:-1], bps[1:]):
            seg = interpolate_bezier(mw @ a.co, mw @ a.handle_right, mw @ b.handle_left, mw @ b.co, steps + 1)
            pts += seg[:-1]
        pts.append(mw @ bps[-1].co)
        lines.append([(p.x, p.y) for p in pts])
    return lines

lines = sample(cv, P["steps"])
segs = np.array([(a[0], a[1], b[0], b[1]) for ln in lines for a, b in zip(ln[:-1], ln[1:])], np.float64)

# ---------- 2. masque ----------
me = ile.data
n = len(me.vertices)
co = np.empty(n * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)

# annule le creusement précédent
if "chemin_dz" in me.attributes:
    dz = np.empty(n); me.attributes["chemin_dz"].data.foreach_get("value", dz)
    co[:, 2] += dz

x, y = co[:, 0], co[:, 1]
d = np.full(n, 1e9)
for ax, ay, bx, by in segs:
    vx, vy = bx - ax, by - ay
    t = np.clip(((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy), 0, 1)
    d = np.minimum(d, np.hypot(x - (ax + t * vx), y - (ay + t * vy)))

half = P["width"] / 2
near = np.nonzero(d < half + P["feather"] + P["edge_noise"] + 0.5)[0]
mask = np.zeros(n)
cliff = np.empty(n); me.attributes["cliff"].data.foreach_get("value", cliff)
for i in near:
    e = P["edge_noise"] * noise.noise(Vector((x[i] * 0.9, y[i] * 0.9, 2.7)))
    t = (d[i] - (half + e)) / P["feather"]
    t = min(max(t, 0.0), 1.0)
    mask[i] = 1.0 - t * t * (3 - 2 * t)
mask *= np.clip(1.0 - cliff * 2.0, 0, 1)   # jamais sur les parois

# ---------- 3. creusement ----------
dz = P["depth"] * mask
co[:, 2] -= dz
me.vertices.foreach_set("co", co.ravel())
for name, data in (("chemin", mask), ("chemin_dz", dz)):
    a = me.attributes.get(name) or me.attributes.new(name, "FLOAT", "POINT")
    a.data.foreach_set("value", data.astype(np.float32))
me.update()

# ---------- 4. tracé pour le web (coordonnées three.js : x, z = -y) ----------
os.makedirs(os.path.join(ROOT, "web"), exist_ok=True)
with open(os.path.join(ROOT, "web", "path.json"), "w") as f:
    json.dump({"width": P["width"], "feather": P["feather"], "edgeNoise": P["edge_noise"],
               "segments": [[round(ax, 3), round(-ay, 3), round(bx, 3), round(-by, 3)] for ax, ay, bx, by in segs]}, f)

result = {"segments": len(segs), "verts_on_path": int((mask > 0.5).sum()), "length_m": round(float(np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1]).sum()), 1)}
