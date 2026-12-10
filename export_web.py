# Export web de l'île : construit une scène « Web » allégée (sans toucher à la scène principale)
# puis l'exporte en web/ile.glb.
#  - terrain décimé, couleurs cuites en couleurs de sommets (les nœuds procéduraux ne passent pas en glTF)
#  - feuillage des arbres : les particules deviennent des instances GPU (EXT_mesh_gpu_instancing),
#    sous-échantillonnées et agrandies pour garder la densité
#  - matériaux simplifiés compatibles glTF, corrections de couleur cuites dans les textures
import bpy, math, os
import numpy as np
from mathutils import Vector, Matrix, noise

OUT = os.path.join(os.path.dirname(bpy.data.filepath), "web", "ile.glb")
W = dict(terrain_ratio=0.12, trunk_ratio=0.15, twig_keep=8, twig_grow=1.75,
         tex_max=512, webp_quality=80)  # textures des végétaux : 512 px max, encodées en WebP

src_scene = bpy.data.scenes["Scene"]
dg = bpy.context.evaluated_depsgraph_get()

# ---------- scène d'export propre ----------
old = bpy.data.scenes.get("Web")
if old:
    for o in list(old.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.scenes.remove(old)
web = bpy.data.scenes.new("Web")
for m in [m for m in bpy.data.meshes if m.name.startswith("Web_") and m.users == 0]:
    bpy.data.meshes.remove(m)

def link(o):
    web.collection.objects.link(o)
    return o

def principled(name, color=(0.5, 0.5, 0.5), rough=0.8):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    return m, nt, b

def tex(nt, img, non_color=False):
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
    return t

def decimated(obj, ratio, name):
    tmp = obj.copy(); tmp.data = obj.data
    src_scene.collection.objects.link(tmp)
    tmp.modifiers.clear()
    d = tmp.modifiers.new("dec", "DECIMATE"); d.ratio = ratio
    dgl = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dgl))
    bpy.data.objects.remove(tmp, do_unlink=True)
    me.name = name
    return me

def smooth(x, a, b):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)

# ---------- terrain ----------
ile = bpy.data.objects["Ile_DQ7"]
tme = decimated(ile, W["terrain_ratio"], "Web_Terrain")
ca = tme.color_attributes.new("Col", "BYTE_COLOR", "POINT")
cliff = tme.attributes["cliff"].data
grass_a, grass_b = Vector((0.03, 0.10, 0.01)), Vector((0.17, 0.28, 0.03))
# RGB = couleur de l'herbe, alpha = masque roche (0 herbe, 1 falaise).
# La roche elle-même est texturée dans le navigateur (shader triplanaire, web/textures/).
for v in tme.vertices:
    x, y, z = v.co
    ng = 0.5 + 0.5 * noise.noise(Vector((x * 0.35, y * 0.35, 0.7)))
    ng += 0.15 * noise.noise(Vector((x * 2.0, y * 2.0, 1.3)))
    grass = grass_a.lerp(grass_b, min(max(ng, 0), 1))
    m = cliff[v.index].value + 0.5 * (0.5 + 0.5 * noise.noise(Vector((x * 0.6, y * 0.6, z * 0.6)))) - 0.25
    ca.data[v.index].color = (grass.x, grass.y, grass.z, smooth(m, 0.25, 0.45))
mat_t, nt, b = principled("Web_Terrain", rough=0.92)
attr = nt.nodes.new("ShaderNodeVertexColor"); attr.layer_name = "Col"
nt.links.new(attr.outputs["Color"], b.inputs["Base Color"])
# relier l'alpha force l'exporteur à écrire COLOR_0 en RGBA (le masque roche) ;
# la page web remet ce matériau en opaque
nt.links.new(attr.outputs["Alpha"], b.inputs["Alpha"])
tme.materials.clear(); tme.materials.append(mat_t)
for p in tme.polygons:
    p.use_smooth = True
link(bpy.data.objects.new("Terrain", tme))

# ---------- textures corrigées ----------
def img_pixels(img):
    a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(-1, 4)

def new_img(name, px, w, h, non_color=False):
    """Image intégrée au GLB, réduite à W['tex_max'] px de côté au plus."""
    im = bpy.data.images.get(name)
    if im:
        bpy.data.images.remove(im)
    im = bpy.data.images.new(name, w, h, alpha=True)
    if non_color:
        im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(px.ravel())
    k = W["tex_max"] / max(w, h)
    if k < 1:
        im.scale(max(1, round(w * k)), max(1, round(h * k)))
    im.file_format = "PNG"
    im.pack()
    return im

def grade(rgb, sat, gain, tint=None, tint_f=0.0):
    lum = (rgb * np.array([0.2126, 0.7152, 0.0722])).sum(1, keepdims=True)
    out = lum + (rgb - lum) * sat
    if tint is not None:
        out = out * (1 - tint_f + tint_f * np.array(tint))
    return np.clip(out * gain, 0, 1)

# feuille d'érable : même correction que dans Blender (plus chaud, plus saturé)
pal = bpy.data.materials["palmate.006"].node_tree.nodes["Image Texture"].image
px = img_pixels(pal)
px[:, :3] = grade(px[:, :3], 1.35, 1.05, (0.8, 1.0, 0.55), 0.45)
leaf_img = new_img("Web_Leaf", px, *pal.size)

# feuilles de l'arbuste : couleur + masque fusionnés en RGBA, éclaircies
sm = bpy.data.materials["Material.001"].node_tree.nodes
col_img, mask_img = sm["Image Texture"].image, sm["Image Texture.003"].image
pc, pm = img_pixels(col_img), img_pixels(mask_img)
pc[:, :3] = grade(pc[:, :3], 1.2, 1.6)
pc[:, 3] = pm[:, 0]
shrub_img = new_img("Web_ShrubLeaf", pc, *col_img.size)

# ---------- matériaux web ----------
mat_leaf, nt, b = principled("Web_Leaf", rough=0.85)
t = tex(nt, leaf_img); nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
mat_twig, *_ = principled("Web_Twig", (0.16, 0.11, 0.075), 0.9)

mat_sleaf, nt, b = principled("Web_ShrubLeaf", rough=0.8)
t = tex(nt, shrub_img)
nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
mat_sleaf.surface_render_method = "DITHERED"
mat_sbranch, *_ = principled("Web_ShrubBranch", (0.2, 0.09, 0.05), 0.9)

bark = bpy.data.materials["Ahorn tree"].node_tree.nodes
mat_bark, nt, b = principled("Web_Bark", rough=0.85)
# écorce : les troncs sont vus de loin et en partie cachés par le feuillage → copies réduites
bd, bn = bark["Image Texture.001"].image, bark["Image Texture.004"].image
bark_d = new_img("Web_Bark_Color", img_pixels(bd), *bd.size)
bark_n = new_img("Web_Bark_Normal", img_pixels(bn), *bn.size, non_color=True)
t = tex(nt, bark_d); nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
tn = tex(nt, bark_n)
nm = nt.nodes.new("ShaderNodeNormalMap")
nt.links.new(tn.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])

def remat(me, mapping):
    for i, m in enumerate(me.materials):
        me.materials[i] = mapping.get(m.name, m) if m else m

# ---------- maillages partagés ----------
twig = bpy.data.objects["tree"]
twig_me = twig.data.copy(); twig_me.name = "Web_Twig"
remat(twig_me, {"twig": mat_twig, "palmate.006": mat_leaf})
trunk_me = decimated(bpy.data.objects["Ahorn tree"], W["trunk_ratio"], "Web_Trunk")
remat(trunk_me, {"Ahorn tree": mat_bark})
shrub_me = bpy.data.objects["Shrub"].data.copy(); shrub_me.name = "Web_Shrub"
remat(shrub_me, {"pine procedural": mat_sbranch, "Material.001": mat_sleaf})

# ---------- arbres ----------
n_twigs = 0
grow = Matrix.Scale(W["twig_grow"], 4)
for tree in [o for o in src_scene.objects if o.name.startswith("Arbre_") and not o.parent]:
    trunk = link(bpy.data.objects.new(tree.name, trunk_me))
    trunk.matrix_world = tree.matrix_world.copy()
    leafs = tree.name + "_leafs"
    holder = link(bpy.data.objects.new(tree.name + "_feuillage", None))
    k = 0
    for inst in dg.object_instances:
        if inst.is_instance and inst.parent and inst.parent.original.name == leafs:
            k += 1
            if k % W["twig_keep"]:
                continue
            o = link(bpy.data.objects.new(f"{tree.name}_t{k}", twig_me))
            o.matrix_world = inst.matrix_world @ grow
            o.parent = holder
            o.matrix_parent_inverse = holder.matrix_world.inverted()
            n_twigs += 1

# ---------- arbustes ----------
for sh in [o for o in src_scene.objects if o.name.startswith("Arbuste_")]:
    o = link(bpy.data.objects.new(sh.name, shrub_me))
    o.matrix_world = sh.matrix_world.copy()

# ---------- pierres (island_rocks.py) : une forme = un maillage partagé, instancié sous une empty ----------
mat_rock, *_ = principled("Web_Rock", (0.6, 0.58, 0.55), 0.85)  # texturé dans la page (triplanaire)
n_rocks = 0
pierres = bpy.data.collections.get("Pierres")
if pierres:
    shapes = {}
    for o in pierres.objects:
        if o.data.name not in shapes:
            me = o.data.copy(); me.name = "Web_" + o.data.name
            me.materials.clear(); me.materials.append(mat_rock)
            holder = link(bpy.data.objects.new("Pierres_" + o.data.name, None))
            shapes[o.data.name] = (me, holder)
        me, holder = shapes[o.data.name]
        r = link(bpy.data.objects.new("W_" + o.name, me))
        r.matrix_world = o.matrix_world.copy()
        r.parent = holder
        r.matrix_parent_inverse = holder.matrix_world.inverted()
        n_rocks += 1

# ---------- buissons (island_bushes.py) : 4 formes instanciées, cartes de touffe de feuilles ----------
n_bushes = 0
buissons = bpy.data.collections.get("Buissons")
if buissons:
    bimg = bpy.data.images.load(os.path.join(os.path.dirname(bpy.data.filepath), "textures", "bush_leaves.png"), check_existing=True)
    px = img_pixels(bimg)
    px[:, :3] = grade(px[:, :3], 1.15, 1.5)          # mêmes réglages que M_Buisson dans Blender
    bush_img = new_img("Web_Bush", px, *bimg.size)
    mat_bush, nt, b = principled("Web_Bush", rough=0.8)
    t = tex(nt, bush_img)
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    mat_bcore, *_ = principled("Web_BushCore", (0.025, 0.06, 0.015), 0.9)
    shapes = {}
    for o in buissons.objects:
        if o.data.name not in shapes:
            me = o.data.copy(); me.name = "Web_" + o.data.name
            remat(me, {"M_Buisson": mat_bush, "M_BuissonCoeur": mat_bcore})
            holder = link(bpy.data.objects.new("Buissons_" + o.data.name, None))
            shapes[o.data.name] = (me, holder)
        me, holder = shapes[o.data.name]
        r = link(bpy.data.objects.new("W_" + o.name, me))
        r.matrix_world = o.matrix_world.copy()
        r.parent = holder
        r.matrix_parent_inverse = holder.matrix_world.inverted()
        n_bushes += 1

# ---------- export ----------
os.makedirs(os.path.dirname(OUT), exist_ok=True)
win = bpy.context.window
prev = win.scene
win.scene = web
try:
    bpy.ops.export_scene.gltf(
        filepath=OUT, export_format="GLB", use_active_scene=True,
        export_gpu_instances=True, export_apply=True,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
        export_image_format="WEBP", export_image_quality=W["webp_quality"],
        export_lights=False, export_cameras=False,
        export_attributes=False,
    )
finally:
    win.scene = prev
# numéro de version lu par la page : force le rechargement des fichiers après chaque export
import json, time
with open(os.path.join(os.path.dirname(OUT), "assets.json"), "w") as f:
    json.dump({"v": int(time.time())}, f)
result = {"glb_mb": round(os.path.getsize(OUT) / 1e6, 2), "twigs": n_twigs, "rocks": n_rocks, "bushes": n_bushes,
          "terrain_tris": sum(len(p.vertices) - 2 for p in tme.polygons),
          "trunk_tris": sum(len(p.vertices) - 2 for p in trunk_me.polygons)}
