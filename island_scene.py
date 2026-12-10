# Mise en scène de base pour juger la forme : mer, soleil, ciel, caméra, matériaux provisoires.
import bpy, math
from mathutils import Vector

sc = bpy.context.scene
col = bpy.data.collections["Ile"]
ile = bpy.data.objects["Ile_DQ7"]

def nodes_mat(name):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    return m, nt

# ---------- matériau terrain : herbe sur le plat, calcaire beige sur les parois ----------
m, nt = nodes_mat("M_Ile")
N, L = nt.nodes, nt.links
out = N.new("ShaderNodeOutputMaterial"); out.location = (900, 0)
bsdf = N.new("ShaderNodeBsdfPrincipled"); bsdf.location = (600, 0)
attr = N.new("ShaderNodeAttribute"); attr.attribute_name = "cliff"; attr.location = (-600, 300)
geo = N.new("ShaderNodeNewGeometry"); geo.location = (-800, 0)
tc = N.new("ShaderNodeTexCoord"); tc.location = (-1000, -300)

# masque herbe/roche avec bord bruité
nmask = N.new("ShaderNodeTexNoise"); nmask.location = (-600, 50); nmask.inputs["Scale"].default_value = 0.6
L.new(tc.outputs["Object"], nmask.inputs["Vector"])
add = N.new("ShaderNodeMath"); add.operation = "ADD"; add.location = (-400, 250)
L.new(attr.outputs["Fac"], add.inputs[0])
sub = N.new("ShaderNodeMath"); sub.operation = "MULTIPLY_ADD"; sub.location = (-400, 50)
sub.inputs[1].default_value = 0.5; sub.inputs[2].default_value = -0.25
L.new(nmask.outputs["Fac"], sub.inputs[0]); L.new(sub.outputs[0], add.inputs[1])
mr = N.new("ShaderNodeMapRange"); mr.location = (-200, 250)
mr.inputs["From Min"].default_value = 0.25; mr.inputs["From Max"].default_value = 0.45
L.new(add.outputs[0], mr.inputs["Value"])

# roche : bruit étiré verticalement (colonnes) + variation de teinte
mapr = N.new("ShaderNodeMapping"); mapr.location = (-800, -300)
mapr.inputs["Scale"].default_value = (1.0, 1.0, 0.12)
L.new(tc.outputs["Object"], mapr.inputs["Vector"])
nr = N.new("ShaderNodeTexNoise"); nr.location = (-600, -300)
nr.inputs["Scale"].default_value = 1.2; nr.inputs["Detail"].default_value = 8
L.new(mapr.outputs["Vector"], nr.inputs["Vector"])
rr = N.new("ShaderNodeValToRGB"); rr.location = (-400, -300)
rr.color_ramp.elements[0].color = (0.22, 0.16, 0.09, 1)
rr.color_ramp.elements[1].color = (0.58, 0.45, 0.29, 1)
L.new(nr.outputs["Fac"], rr.inputs["Fac"])
ao = N.new("ShaderNodeAmbientOcclusion"); ao.location = (-200, -300)
ao.inputs["Distance"].default_value = 1.5
L.new(rr.outputs["Color"], ao.inputs["Color"])
rock_ao = N.new("ShaderNodeMix"); rock_ao.data_type = "RGBA"; rock_ao.blend_type = "MULTIPLY"
rock_ao.location = (0, -300); rock_ao.inputs["Factor"].default_value = 0.6
L.new(rr.outputs["Color"], rock_ao.inputs["A"])
L.new(ao.outputs["AO"], rock_ao.inputs["B"])

# herbe : vert tendre / vert-jaune
ng = N.new("ShaderNodeTexNoise"); ng.location = (-600, 600); ng.inputs["Scale"].default_value = 0.35
L.new(tc.outputs["Object"], ng.inputs["Vector"])
gr = N.new("ShaderNodeValToRGB"); gr.location = (-400, 600)
gr.color_ramp.elements[0].color = (0.03, 0.10, 0.01, 1)
gr.color_ramp.elements[1].color = (0.17, 0.28, 0.03, 1)
L.new(ng.outputs["Fac"], gr.inputs["Fac"])

mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.location = (300, 200)
L.new(mr.outputs["Result"], mix.inputs["Factor"])
L.new(gr.outputs["Color"], mix.inputs["A"]); L.new(rock_ao.outputs["Result"], mix.inputs["B"])
L.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.9
# relief fin de la roche
bump = N.new("ShaderNodeBump"); bump.location = (300, -200); bump.inputs["Strength"].default_value = 0.4
L.new(nr.outputs["Fac"], bump.inputs["Height"])
L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
L.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
ile.data.materials.clear(); ile.data.materials.append(m)

# ---------- mer ----------
mer = bpy.data.objects.get("Mer")
if not mer:
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
    mer = bpy.context.active_object; mer.name = "Mer"
    for c in mer.users_collection: c.objects.unlink(mer)
    col.objects.link(mer)
mw, nt = nodes_mat("M_Mer")
N, L = nt.nodes, nt.links
out = N.new("ShaderNodeOutputMaterial"); out.location = (600, 0)
b = N.new("ShaderNodeBsdfPrincipled"); b.location = (300, 0)
b.inputs["Base Color"].default_value = (0.0, 0.07, 0.30, 1)
b.inputs["Roughness"].default_value = 0.06
tcw = N.new("ShaderNodeTexCoord"); tcw.location = (-500, -200)
nw = N.new("ShaderNodeTexNoise"); nw.location = (-300, -200); nw.inputs["Scale"].default_value = 1.5
nw.inputs["Detail"].default_value = 4
L.new(tcw.outputs["Object"], nw.inputs["Vector"])
bw = N.new("ShaderNodeBump"); bw.location = (0, -200); bw.inputs["Strength"].default_value = 0.12
L.new(nw.outputs["Fac"], bw.inputs["Height"]); L.new(bw.outputs["Normal"], b.inputs["Normal"])
L.new(b.outputs["BSDF"], out.inputs["Surface"])
mer.data.materials.clear(); mer.data.materials.append(mw)

# ---------- soleil + ciel ----------
sun = bpy.data.objects.get("Light")
sun.data.type = "SUN"
sun.data.energy = 5.0
sun.data.color = (1.0, 0.93, 0.82)
sun.data.angle = math.radians(2.0)
sun.rotation_euler = Vector((1.0, -0.7, -1.0)).to_track_quat("-Z", "Y").to_euler()
w = sc.world
w.use_nodes = True
wn = w.node_tree.nodes
bg = wn.get("Background")
sky = wn.get("Sky Texture") or wn.new("ShaderNodeTexSky")
w.node_tree.links.new(sky.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.2

# ---------- caméra plongeante 3/4 ----------
cam = bpy.data.objects["Camera"]
cam.data.lens = 30
cam.location = (0, -82, 76)
target = Vector((0, 3, 0))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.clip_end = 1000

sc.render.resolution_x = 1600; sc.render.resolution_y = 900
sc.view_settings.view_transform = "AgX"
result = {"ok": True}

# roche texturée des falaises (voir cliff_textures.py)
import os
_ct = os.path.join(os.path.dirname(bpy.data.filepath), "cliff_textures.py")
if os.path.exists(_ct):
    _g = {}; exec(open(_ct).read(), _g); _g["apply_variant"]("marble_cliff_04")
