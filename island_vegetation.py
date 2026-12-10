# Place 5 arbres (érable BlenderKit « Ahorn tree ») et 5 arbustes (« Shrub ») sur l'île.
# Chaque variante partage la géométrie de l'asset d'origine (copie liée) et change :
# orientation, échelle (légèrement non uniforme) et, pour les arbres, la graine des particules de feuillage.
import bpy, math, random
from mathutils import Vector

rng = random.Random(3)
ile = bpy.data.objects["Ile_DQ7"]
veg = bpy.data.collections["Vegetation"]

# les brindilles instanciées par les particules ne doivent pas apparaître seules
def find_layer(lc, name):
    if lc.name == name:
        return lc
    for c in lc.children:
        r = find_layer(c, name)
        if r:
            return r
lc = find_layer(bpy.context.view_layer.layer_collection, "twigs")
if lc:
    lc.exclude = True

TREE_SRC = bpy.data.objects["Ahorn tree"]
SHRUB_SRC = bpy.data.objects.get("Shrub") or bpy.data.objects["tree.002"]
SHRUB_SRC.name = "Shrub"

# nettoie les variantes d'un passage précédent
for o in [o for o in bpy.data.objects if o.name.startswith(("Arbre_", "Arbuste_"))]:
    bpy.data.objects.remove(o, do_unlink=True)

def ground(x, y):
    ok, loc, nrm, _ = ile.ray_cast(Vector((x, y, 50)), Vector((0, 0, -1)))
    return loc if ok else None

def dup(src, name):
    o = src.copy()  # données partagées
    o.name = name
    for c in src.users_collection:
        c.objects.link(o)
    for ch in src.children:
        k = ch.copy()
        k.name = name + "_" + ch.name
        for c in ch.users_collection:
            c.objects.link(k)
        k.parent = o
        k.hide_render = False
    o.hide_render = False
    return o

def place(o, x, y, s, sink, zmul=1.0):
    p = ground(x, y)
    o.location = (p.x, p.y, p.z - sink)
    o.rotation_euler = (0, 0, rng.uniform(0, math.tau))
    o.scale = (s * rng.uniform(0.92, 1.08), s * rng.uniform(0.92, 1.08), s * zmul * rng.uniform(0.9, 1.1))

# ---------- emplacements le long du chemin ----------
# Chaque végétal est décrit par : branche du chemin, position le long (0 → 1), côté (±1), écart au centre (m), échelle.
# Le script vérifie ensuite l'emplacement (hors chemin, sol plat, loin du bord et des autres végétaux)
# et l'écarte un peu plus si besoin.
from mathutils.geometry import interpolate_bezier

def path_lines():
    cv = bpy.data.objects["Chemin"]; mw = cv.matrix_world
    lines = []
    for sp in cv.data.splines:
        b = sp.bezier_points; pts = []
        for a, c in zip(b[:-1], b[1:]):
            pts += interpolate_bezier(mw @ a.co, mw @ a.handle_right, mw @ c.handle_left, mw @ c.co, 11)[:-1]
        pts.append(mw @ b[-1].co)
        lines.append([Vector((p.x, p.y)) for p in pts])
    return lines

LINES = path_lines()
SEGS = [(a, b) for ln in LINES for a, b in zip(ln[:-1], ln[1:])]
PATH_HALF = 1.1 + 0.7  # demi-largeur + fondu (island_path.py)

def dist_path(p):
    best = 1e9
    for a, b in SEGS:
        ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
        best = min(best, (p - (a + ab * t)).length)
    return best

def at(line, frac):
    """Point et normale (perpendiculaire) à une fraction de la longueur d'une branche."""
    ln = LINES[line]
    lens = [(b - a).length for a, b in zip(ln[:-1], ln[1:])]
    target = frac * sum(lens)
    for (a, b), L in zip(zip(ln[:-1], ln[1:]), lens):
        if target <= L:
            d = (b - a).normalized()
            return a + (b - a) * (target / L), Vector((-d.y, d.x))
        target -= L
    d = (ln[-1] - ln[-2]).normalized()
    return ln[-1], Vector((-d.y, d.x))

def flat_ground(p, r):
    c = ground(p.x, p.y)
    if c is None or c.z < 3.0:
        return False
    for k in range(8):
        a = k * math.tau / 8
        q = ground(p.x + r * math.cos(a), p.y + r * math.sin(a))
        if q is None or abs(q.z - c.z) > 0.6:
            return False
    return True

placed = []
def choose(spec, kind):
    line, frac, side, off, s = spec
    clear, foot, spacing = (2.6, 3.0, 6.5) if kind == "arbre" else (2.4, 2.2, 4.0)
    for df in (0.0, 0.04, -0.04, 0.08, -0.08):   # glisse un peu le long du chemin si besoin
      p0, n = at(line, min(max(frac + df, 0.0), 1.0))
      for extra in (0, 1, 2, 3, 4):
        for sd in (side, -side):
            p = p0 + n * sd * (off + extra)
            if dist_path(p) < PATH_HALF + clear:
                continue
            if not flat_ground(p, foot):
                continue
            if any((p - q).length < max(spacing, sq) for q, sq in placed):
                continue
            placed.append((p, spacing))
            return (p.x, p.y, s)
    raise RuntimeError(f"pas d'emplacement pour {kind} {spec}")

TREE_SPECS = [  # branche, fraction, côté, écart, échelle
    (0, 0.16, -1, 6.5, 0.62), (0, 0.46, +1, 6.5, 0.55), (0, 0.80, +1, 7.0, 0.7),
    (1, 0.70, +1, 6.5, 0.5), (0, 0.32, +1, 9.0, 0.6),
]
SHRUB_SPECS = [
    (0, 0.07, +1, 4.2, 3.2), (0, 0.28, -1, 4.2, 2.8), (0, 0.62, -1, 4.2, 3.6),
    (1, 0.40, -1, 4.2, 3.0), (0, 0.93, -1, 4.2, 3.4),
]
trees = [choose(sp, "arbre") for sp in TREE_SPECS]
shrubs = [choose(sp, "arbuste") for sp in SHRUB_SPECS]

for i, (x, y, s) in enumerate(trees):
    o = dup(TREE_SRC, f"Arbre_{i + 1}")
    place(o, x, y, s, 0.15)
    for k in (o, *o.children):
        k.hide_set(False)
    for k in o.children:
        for ps in k.particle_systems:
            ps.seed = 11 * (i + 1)
for i, (x, y, s) in enumerate(shrubs):
    o = dup(SHRUB_SRC, f"Arbuste_{i + 1}")
    place(o, x, y, s, 0.12, zmul=1.3)
    o.hide_set(False)

# les originaux restent hors champ, cachés : ils servent de source
for o in (TREE_SRC, SHRUB_SRC, *TREE_SRC.children):
    o.hide_set(True)
    o.hide_render = True

# ---------- couleurs du feuillage (rendu Eevee) ----------
# arbres : la photo de feuille est olive/grise et vire au bleu-vert sous le ciel.
# On la réchauffe en amont (le nœud HSV d'origine ne s'applique qu'aux faces arrière)
# et on rend les feuilles moins brillantes (elles reflétaient le ciel).
for m in [m for m in bpy.data.materials if m.name.startswith("palmate")]:
    N, L = m.node_tree.nodes, m.node_tree.links
    src = N["Mix.001"]
    hsv = N.get("HSV_Arbre") or N.new("ShaderNodeHueSaturation")
    hsv.name = "HSV_Arbre"; hsv.location = src.location + Vector((200, -250))
    hsv.inputs["Hue"].default_value = 0.48
    hsv.inputs["Saturation"].default_value = 1.25
    hsv.inputs["Value"].default_value = 1.05
    tint = N.get("Teinte_Arbre") or N.new("ShaderNodeMix")
    tint.name = "Teinte_Arbre"; tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"
    tint.location = hsv.location + Vector((200, 0))
    tint.inputs["Factor"].default_value = 0.45
    tint.inputs["B"].default_value = (0.8, 1.0, 0.55, 1.0)
    # la teinte « automne » de l'asset (brun par feuille) passe en vert sombre
    N["Mix"].inputs["B"].default_value = (0.05, 0.09, 0.02, 1.0)
    L.new(src.outputs["Result"], hsv.inputs["Color"])
    L.new(hsv.outputs["Color"], tint.inputs["A"])
    L.new(tint.outputs["Result"], N["Hue Saturation Value"].inputs["Color"])
    b = N["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.05
    ramp = N["ColorRamp"].color_ramp.elements
    ramp[0].color = (0.7, 0.7, 0.7, 1); ramp[1].color = (0.95, 0.95, 0.95, 1)
    N["Mix Shader"].inputs[0].default_value = 0.8  # 1 = tout Principled, 0 = tout translucide

# arbuste : plus clair, moins translucide (il paraissait noir vu du dessus)
m = bpy.data.materials["Material.001"]
N, L = m.node_tree.nodes, m.node_tree.links
img = N["Image Texture"]
hsv = N.get("HSV_Arbuste") or N.new("ShaderNodeHueSaturation")
hsv.name = "HSV_Arbuste"; hsv.location = img.location + Vector((300, 150))
hsv.inputs["Hue"].default_value = 0.47
hsv.inputs["Saturation"].default_value = 1.2
hsv.inputs["Value"].default_value = 1.7
L.new(img.outputs["Color"], hsv.inputs["Color"])
L.new(hsv.outputs["Color"], N["Principled BSDF"].inputs["Base Color"])
L.new(hsv.outputs["Color"], N["Translucent BSDF"].inputs["Color"])
N["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.2
N["Mix Shader.001"].inputs[0].default_value = 0.25  # 0 = tout Principled

result = {"trees": [tuple(round(v, 1) for v in t[:2]) for t in trees], "shrubs": [tuple(round(v, 1) for v in t[:2]) for t in shrubs]}
