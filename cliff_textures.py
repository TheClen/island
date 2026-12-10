# Matériaux de terrain avec roche texturée (projection triplanaire « Box »), une variante par texture.
# Herbe et masque herbe/roche identiques au matériau M_Ile ; seule la roche change.
#   apply_variant("rock_0005") / apply_variant("marble_cliff_04") / apply_variant(None) = procédural
import bpy, os

ROOT = os.path.dirname(bpy.data.filepath)
VARIANTS = {
    # TextureCan, CC0 — calcaire gris : on le teinte en beige crème
    "rock_0005": dict(
        color="textures/rock_0005/rock_0005_color_2k.jpg",
        normal="textures/rock_0005/rock_0005_normal_opengl_2k.png",
        rough="textures/rock_0005/rock_0005_roughness_2k.jpg",
        ao="textures/rock_0005/rock_0005_ao_2k.jpg",
        tint=(1.45, 1.15, 0.80), gain=1.0, tile=2.6),
    # Poly Haven, CC0 — calcaire beige stratifié, déjà dans la bonne teinte
    "marble_cliff_04": dict(
        color="textures/marble_cliff_04/marble_cliff_04_diff_2k.jpg",
        normal="textures/marble_cliff_04/marble_cliff_04_nor_gl_2k.jpg",
        rough="textures/marble_cliff_04/marble_cliff_04_rough_2k.jpg",
        ao="textures/marble_cliff_04/marble_cliff_04_ao_2k.jpg",
        tint=(1.0, 0.95, 0.88), gain=1.0, tile=3.5),
}
VSTRETCH = 1.6
GRASS_IMG = "textures/grass004/Grass004_1K-JPG_Color.jpg"  # ambientCG, CC0
GRASS_TILE = 1.6                 # mètres par répétition (comme uGrassTile côté web)
GRASS_TINT = (1.0, 1.22, 0.72)   # comme uGrassTint côté web
PATH_IMG = "textures/gravelly_sand/gravelly_sand_diff_1k.jpg"  # Poly Haven, CC0
PATH_TILE, PATH_SAT, PATH_GAIN = 1.3, 0.5, 1.25                 # comme uPathTile / uPathSat / uPathGain
PATH_TINT = (1.08, 1.02, 0.9)                                   # comme uPathTint  # étire la texture verticalement pour accentuer les colonnes

def img(path, non_color):
    full = os.path.join(ROOT, path)
    im = bpy.data.images.load(full, check_existing=True)
    im.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
    return im

def build(name, v):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    N, L = nt.nodes, nt.links
    def node(t, x, y, **kw):
        n = N.new(t); n.location = (x, y)
        for k, val in kw.items():
            setattr(n, k, val)
        return n

    out = node("ShaderNodeOutputMaterial", 1400, 0)
    bsdf = node("ShaderNodeBsdfPrincipled", 1100, 0)
    tc = node("ShaderNodeTexCoord", -1600, 0)

    # --- masque herbe / roche (comme M_Ile) ---
    attr = node("ShaderNodeAttribute", -800, 700, attribute_name="cliff")
    nmask = node("ShaderNodeTexNoise", -1000, 500); nmask.inputs["Scale"].default_value = 0.6
    L.new(tc.outputs["Object"], nmask.inputs["Vector"])
    madd = node("ShaderNodeMath", -800, 500, operation="MULTIPLY_ADD")
    madd.inputs[1].default_value = 0.5; madd.inputs[2].default_value = -0.25
    L.new(nmask.outputs["Fac"], madd.inputs[0])
    add = node("ShaderNodeMath", -600, 600, operation="ADD")
    L.new(attr.outputs["Fac"], add.inputs[0]); L.new(madd.outputs[0], add.inputs[1])
    mask = node("ShaderNodeMapRange", -400, 600)
    mask.inputs["From Min"].default_value = 0.25; mask.inputs["From Max"].default_value = 0.45
    L.new(add.outputs[0], mask.inputs["Value"])

    # --- herbe : ambientCG « Grass004 » (CC0), même réglages que la page web ---
    gmap = node("ShaderNodeMapping", -1100, 950)
    gmap.inputs["Scale"].default_value = (1 / GRASS_TILE, 1 / GRASS_TILE, 1)
    L.new(tc.outputs["Object"], gmap.inputs["Vector"])
    gtex = node("ShaderNodeTexImage", -900, 950); gtex.image = img(GRASS_IMG, False)
    L.new(gmap.outputs["Vector"], gtex.inputs["Vector"])
    gmac = node("ShaderNodeTexNoise", -900, 700); gmac.inputs["Scale"].default_value = 0.05 * 2
    L.new(tc.outputs["Object"], gmac.inputs["Vector"])
    gmr = node("ShaderNodeMapRange", -700, 700)
    gmr.inputs["To Min"].default_value = 0.78; gmr.inputs["To Max"].default_value = 1.12
    L.new(gmac.outputs["Fac"], gmr.inputs["Value"])
    gt = node("ShaderNodeMix", -600, 950, data_type="RGBA", blend_type="MULTIPLY")
    gt.inputs["Factor"].default_value = 1.0; gt.inputs["B"].default_value = (*GRASS_TINT, 1)
    L.new(gtex.outputs["Color"], gt.inputs["A"])
    gr = node("ShaderNodeMix", -450, 950, data_type="RGBA", blend_type="MULTIPLY")
    gr.inputs["Factor"].default_value = 1.0
    L.new(gt.outputs["Result"], gr.inputs["A"]); L.new(gmr.outputs["Result"], gr.inputs["B"])

    # --- roche texturée : deux échelles mélangées par un bruit (anti-répétition) ---
    t = v["tile"]
    def mapping(x, y, s, rot):
        mp = node("ShaderNodeMapping", x, y)
        mp.inputs["Scale"].default_value = (1 / (t * s), 1 / (t * s), 1 / (t * s * VSTRETCH))
        mp.inputs["Rotation"].default_value = (0, 0, rot)
        L.new(tc.outputs["Object"], mp.inputs["Vector"])
        return mp
    mp1, mp2 = mapping(-1300, -200, 1.0, 0.0), mapping(-1300, -600, 2.7, 0.7)
    def tex(key, mp, x, y, non_color):
        n = node("ShaderNodeTexImage", x, y)
        n.image = img(v[key], non_color); n.projection = "BOX"; n.projection_blend = 0.3
        L.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n
    blend = node("ShaderNodeTexNoise", -1000, -1000); blend.inputs["Scale"].default_value = 0.12
    L.new(tc.outputs["Object"], blend.inputs["Vector"])
    bfac = node("ShaderNodeMapRange", -800, -1000)
    bfac.inputs["From Min"].default_value = 0.4; bfac.inputs["From Max"].default_value = 0.6
    L.new(blend.outputs["Fac"], bfac.inputs["Value"])
    def two_scale(key, y, non_color):
        a = tex(key, mp1, -1000, y, non_color); b = tex(key, mp2, -1000, y - 280, non_color)
        mx = node("ShaderNodeMix", -650, y, data_type="RGBA")
        L.new(bfac.outputs["Result"], mx.inputs["Factor"])
        L.new(a.outputs["Color"], mx.inputs["A"]); L.new(b.outputs["Color"], mx.inputs["B"])
        return mx.outputs["Result"]
    col = two_scale("color", -100, False)
    nrm = two_scale("normal", -1300, True)
    rgh = two_scale("rough", -2000, True)
    ao = tex("ao", mp1, -1000, -2600, True)

    tint = node("ShaderNodeMix", -400, -100, data_type="RGBA", blend_type="MULTIPLY")
    tint.inputs["Factor"].default_value = 1.0
    tint.inputs["B"].default_value = (*v["tint"], 1)
    L.new(col, tint.inputs["A"])
    aom = node("ShaderNodeMix", -200, -100, data_type="RGBA", blend_type="MULTIPLY")
    aom.inputs["Factor"].default_value = 0.7
    L.new(tint.outputs["Result"], aom.inputs["A"]); L.new(ao.outputs["Color"], aom.inputs["B"])
    # variation de teinte à grande échelle + assombrissement au pied
    macro = node("ShaderNodeTexNoise", -600, -400); macro.inputs["Scale"].default_value = 0.08
    L.new(tc.outputs["Object"], macro.inputs["Vector"])
    mr = node("ShaderNodeMapRange", -400, -400)
    mr.inputs["To Min"].default_value = 0.8; mr.inputs["To Max"].default_value = 1.15
    L.new(macro.outputs["Fac"], mr.inputs["Value"])
    sep = node("ShaderNodeSeparateXYZ", -600, -600)
    L.new(tc.outputs["Object"], sep.inputs["Vector"])
    foot = node("ShaderNodeMapRange", -400, -600)
    foot.inputs["From Min"].default_value = -0.5; foot.inputs["From Max"].default_value = 3.0
    foot.inputs["To Min"].default_value = 0.65
    L.new(sep.outputs["Z"], foot.inputs["Value"])
    mul = node("ShaderNodeMath", -200, -500, operation="MULTIPLY")
    L.new(mr.outputs["Result"], mul.inputs[0]); L.new(foot.outputs["Result"], mul.inputs[1])
    rockc = node("ShaderNodeMix", 0, -200, data_type="RGBA", blend_type="MULTIPLY")
    rockc.inputs["Factor"].default_value = 1.0
    L.new(aom.outputs["Result"], rockc.inputs["A"]); L.new(mul.outputs[0], rockc.inputs["B"])

    # --- chemin : Poly Haven « gravelly_sand » (CC0), mêmes réglages que la page web ---
    pattr = node("ShaderNodeAttribute", -400, 1300, attribute_name="chemin")
    pmap = node("ShaderNodeMapping", -1100, 1250)
    pmap.inputs["Scale"].default_value = (1 / PATH_TILE, 1 / PATH_TILE, 1)
    L.new(tc.outputs["Object"], pmap.inputs["Vector"])
    ptex = node("ShaderNodeTexImage", -900, 1250); ptex.image = img(PATH_IMG, False)
    L.new(pmap.outputs["Vector"], ptex.inputs["Vector"])
    psat = node("ShaderNodeHueSaturation", -650, 1250)
    psat.inputs["Saturation"].default_value = PATH_SAT
    L.new(ptex.outputs["Color"], psat.inputs["Color"])
    pathc = node("ShaderNodeMix", -300, 1250, data_type="RGBA", blend_type="MULTIPLY")
    pathc.inputs["Factor"].default_value = 1.0
    pathc.inputs["B"].default_value = tuple(c * PATH_GAIN for c in PATH_TINT) + (1,)
    L.new(psat.outputs["Color"], pathc.inputs["A"])
    # bords irréguliers : touffes d'herbe qui mordent sur la terre
    ne = node("ShaderNodeTexNoise", -600, 1700); ne.inputs["Scale"].default_value = 2.5
    ne.inputs["Detail"].default_value = 4
    L.new(tc.outputs["Object"], ne.inputs["Vector"])
    nadd = node("ShaderNodeMath", -400, 1700, operation="MULTIPLY_ADD")
    nadd.inputs[1].default_value = 0.6; nadd.inputs[2].default_value = -0.3
    L.new(ne.outputs["Fac"], nadd.inputs[0])
    padd = node("ShaderNodeMath", -200, 1500, operation="ADD")
    L.new(pattr.outputs["Fac"], padd.inputs[0]); L.new(nadd.outputs[0], padd.inputs[1])
    pf = node("ShaderNodeMapRange", -100, 1400)
    pf.inputs["From Min"].default_value = 0.35; pf.inputs["From Max"].default_value = 0.75
    L.new(padd.outputs[0], pf.inputs["Value"])
    ground = node("ShaderNodeMix", 0, 1000, data_type="RGBA")
    L.new(pf.outputs["Result"], ground.inputs["Factor"])
    L.new(gr.outputs["Result"], ground.inputs["A"]); L.new(pathc.outputs["Result"], ground.inputs["B"])

    # --- assemblage ---
    base = node("ShaderNodeMix", 600, 300, data_type="RGBA")
    L.new(mask.outputs["Result"], base.inputs["Factor"])
    L.new(ground.outputs["Result"], base.inputs["A"]); L.new(rockc.outputs["Result"], base.inputs["B"])
    L.new(base.outputs["Result"], bsdf.inputs["Base Color"])
    rmix = node("ShaderNodeMix", 600, 0, data_type="FLOAT")
    rmix.inputs["A"].default_value = 0.9
    L.new(mask.outputs["Result"], rmix.inputs["Factor"])
    L.new(rgh, rmix.inputs["B"])
    L.new(rmix.outputs["Result"], bsdf.inputs["Roughness"])
    nmap = node("ShaderNodeNormalMap", 600, -300)
    st = node("ShaderNodeMath", 400, -300, operation="MULTIPLY"); st.inputs[1].default_value = 0.9
    L.new(mask.outputs["Result"], st.inputs[0]); L.new(st.outputs[0], nmap.inputs["Strength"])
    L.new(nrm, nmap.inputs["Color"])
    L.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    L.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m

def apply_variant(key):
    ile = bpy.data.objects["Ile_DQ7"]
    m = bpy.data.materials["M_Ile"] if key is None else build("M_Ile_" + key, VARIANTS[key])
    ile.data.materials.clear(); ile.data.materials.append(m)
    return m.name
