# Carte de distance à la côte pour la mer de la page web.
# Pour chaque point de la mer : distance (m) au rivage le plus proche (île, îlot, aiguilles rocheuses),
# mesurée au niveau de l'eau. La page s'en sert pour la couleur (hauts-fonds turquoise),
# la transparence près des côtes et l'écume.
#   web/textures/shore_dist.png : niveaux de gris, valeur = sqrt(distance / maxd) (plus de précision près du bord)
#   web/shore.json              : emprise de la carte et distance maximale
# À relancer si le relief de l'île change.
import bpy, bmesh, json, math, os
import numpy as np
from mathutils import Vector

S = dict(half=75.0, n=1024, maxd=20.0, water_z=0.1)
ROOT = os.path.dirname(bpy.data.filepath)
ile = bpy.data.objects["Ile_DQ7"]
n, half, maxd = S["n"], S["half"], S["maxd"]
px = 2 * half / n

# ---------- 1. contour de la côte au niveau de l'eau ----------
# On coupe le maillage de l'île par le plan de l'eau : les arêtes de coupe forment le rivage
# (île, îlot, aiguilles). Le maillage est une coque creuse : la coupe trace aussi un contour
# intérieur, mais il reste caché sous l'île et ne change pas la distance côté mer.
bm = bmesh.new()
bm.from_mesh(ile.data)
bm.transform(ile.matrix_world)
cut = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                             plane_co=(0.0, 0.0, S["water_z"]), plane_no=(0.0, 0.0, 1.0))["geom_cut"]
segs = np.array([[e.verts[0].co.x, e.verts[0].co.y, e.verts[1].co.x, e.verts[1].co.y]
                 for e in cut if isinstance(e, bmesh.types.BMEdge)], np.float64)
bm.free()

# pixels traversés par le contour (échantillonné tous les px/3)
edge = np.zeros((n, n), bool)
for ax, ay, bx, by in segs:
    k = max(2, int(math.hypot(bx - ax, by - ay) / (px / 3)) + 1)
    t = np.linspace(0.0, 1.0, k)
    ii = np.clip(((ax + (bx - ax) * t + half) / px).astype(int), 0, n - 1)
    jj = np.clip(((ay + (by - ay) * t + half) / px).astype(int), 0, n - 1)
    edge[jj, ii] = True

# ---------- 2. distance au rivage ----------
R = int(math.ceil(maxd / px))
ky, kx = np.mgrid[-R:R + 1, -R:R + 1]
K = (np.hypot(kx, ky) * px).astype(np.float32)
dist = np.full((n, n), maxd, np.float32)
for j, i in zip(*np.nonzero(edge)):
    j0, j1, i0, i1 = max(0, j - R), min(n, j + R + 1), max(0, i - R), min(n, i + R + 1)
    sub = dist[j0:j1, i0:i1]
    np.minimum(sub, K[j0 - (j - R):j1 - (j - R), i0 - (i - R):i1 - (i - R)], out=sub)

# ---------- 3. export ----------
v = np.sqrt(np.clip(dist / maxd, 0.0, 1.0)).astype(np.float32)
rgba = np.ones((n, n, 4), np.float32)
rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = v
name = "shore_dist"
if name in bpy.data.images:
    bpy.data.images.remove(bpy.data.images[name])
im = bpy.data.images.new(name, n, n, alpha=False)
im.colorspace_settings.name = "Non-Color"
im.pixels.foreach_set(rgba.ravel())          # rangée 0 = bas de l'image = y minimal
out = os.path.join(ROOT, "web", "textures", "shore_dist.png")
im.filepath_raw = out
im.file_format = "PNG"
im.save()
bpy.data.images.remove(im)
with open(os.path.join(ROOT, "web", "shore.json"), "w") as f:
    json.dump({"x0": -half, "y0": -half, "size": 2 * half, "maxd": maxd, "encoding": "sqrt"}, f)

result = {"segments": len(segs), "edge_px": int(edge.sum()), "px_m": round(px, 3),
          "png_kb": round(os.path.getsize(out) / 1024)}
