import os
# SlipCurve photoreal symbol pilot: procedural models, studio rig, Cycles render.
# Units: 1 Blender unit = 1 inch. Every product dimension comes from specs.json (sourced or measured).
# Constants in this file are rendering choices (bevel radius, samples, light rig), not product data.
# Usage: blender -b --factory-startup -P build.py -- <symbol-key> <still|turn> <outdir> [frame list e.g. 0,1,5]
# Round 2: finish presets (plastic SSS/sheen/coat, painted-steel orange peel, plated/brushed metal, galvanised spangle),
# larger soft key/fill/rim/top rig, floor contact shadow, AgX, slight still-only depth of field. All rig values are
# rendering choices recorded in specs.json "_rig2" (NOT SOURCED product data).
import bpy, bmesh, json, math, sys, os, time
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
KEY, MODE, OUT = argv[0], argv[1], argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
ALL = json.load(open(os.path.join(HERE, "specs.json")))
SPEC = ALL[KEY]; RIG = ALL["_rig2"]  # round 2 "richer studio" rig; round 1 is build_r1.py + _rig
D = SPEC["dims"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
ROOT = bpy.data.objects.new("ROOT", None); scn.collection.objects.link(ROOT)

# ---------------------------------------------------------------- materials
FIN = RIG["finishes"]
FINISH_OF = {"nylon_white": "plastic", "handle_dark": "plastic", "steel_zinc": "plated", "ansi49_enamel": "enamel",
             "paint_white": "enamel", "reflector_white": "enamel_matte", "galvanized": "galv", "acrylic_diffuser": "frosted",
             "ink": "none", "contact_shadow": "none", "led_green": "none"}

def mat(name, c):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; p = nt.nodes["Principled BSDF"]
    fin = dict(FIN.get(c.get("finish", FINISH_OF.get(name, "")), {}))
    rough = c.get("rough", 0.4)
    p.inputs["Base Color"].default_value = (*c["rgb"], 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = c.get("metal", 0.0)
    p.inputs["Coat Weight"].default_value = c.get("coat", fin.get("coat", 0.0))
    p.inputs["Coat Roughness"].default_value = fin.get("coat_rough", 0.08)
    if fin.get("sss"):
        p.inputs["Subsurface Weight"].default_value = fin["sss"]
        p.inputs["Subsurface Radius"].default_value = (1.0, 0.9, 0.75)
        p.inputs["Subsurface Scale"].default_value = fin["sss_scale"]
    if fin.get("sheen"):
        p.inputs["Sheen Weight"].default_value = fin["sheen"]; p.inputs["Sheen Roughness"].default_value = 0.4
    if fin.get("aniso"):
        p.inputs["Anisotropic"].default_value = fin["aniso"]
    if c.get("sss"):
        p.inputs["Subsurface Weight"].default_value = c["sss"]
        p.inputs["Subsurface Radius"].default_value = (0.06, 0.06, 0.05)
    if c.get("trans", fin.get("trans")):
        p.inputs["Transmission Weight"].default_value = c.get("trans", fin.get("trans"))
    nrm = None
    if RIG.get("micro_bevel") and MODE != "turn" and FINISH_OF.get(name) != "none":  # turntables (320 px) skip it for speed  # shader micro-bevel so every edge catches a highlight
        bv = nt.nodes.new("ShaderNodeBevel"); bv.inputs["Radius"].default_value = RIG["micro_bevel"]; bv.samples = 6
        nrm = bv.outputs["Normal"]; nt.links.new(nrm, p.inputs["Normal"])
    if c.get("emit"):
        p.inputs["Emission Color"].default_value = (*c["emit"], 1)
        p.inputs["Emission Strength"].default_value = c.get("emit_str", 1.0)
    nz_amt = c.get("noise", fin.get("noise", 0.0))
    if nz_amt:  # micro-variation: orange peel, moulding texture, brushing (stretched noise) or spangle (voronoi)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        if fin.get("spangle"):
            nz = nt.nodes.new("ShaderNodeTexVoronoi"); nz.inputs["Scale"].default_value = fin["spangle"]; out = nz.outputs["Distance"]
        else:
            nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Detail"].default_value = 6; out = nz.outputs["Fac"]
            nz.inputs["Scale"].default_value = c.get("noise_scale", fin.get("noise_scale", 3.0))
        vec = tc.outputs["Object"]
        if fin.get("brush"):  # stretch along one axis for brushed streaks
            mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1, 1, fin["brush"])
            nt.links.new(vec, mp.inputs["Vector"]); vec = mp.outputs["Vector"]
        nt.links.new(vec, nz.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = max(rough - nz_amt, 0); mr.inputs["To Max"].default_value = rough + nz_amt
        nt.links.new(out, mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], p.inputs["Roughness"])
        bm = nt.nodes.new("ShaderNodeBump"); bm.inputs["Strength"].default_value = fin.get("bump", nz_amt * 0.5)
        bm.inputs["Distance"].default_value = 0.002
        nt.links.new(out, bm.inputs["Height"]); nt.links.new(bm.outputs["Normal"], p.inputs["Normal"])
        if nrm is not None: nt.links.new(nrm, bm.inputs["Normal"])
    return m

def M(key): return mat(key, SPEC["materials"][key])

# ---------------------------------------------------------------- geometry helpers
def link(ob, parent=None):
    scn.collection.objects.link(ob); ob.parent = parent or ROOT; return ob

def smooth(ob):
    if ob.type != "MESH": return
    for p in ob.data.polygons: p.use_smooth = True
    try: ob.data.set_sharp_from_angle(angle=math.radians(35))
    except Exception: pass

def add_bevel(ob, width, seg=3):
    b = ob.modifiers.new("bev", "BEVEL"); b.width = width; b.segments = seg; b.limit_method = "ANGLE"
    b.harden_normals = True
    return b

def box(name, sx, sy, sz, loc=(0, 0, 0), m=None, bevel=0.0, seg=3, parent=None):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0); bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me), parent); ob.location = loc
    if m: ob.data.materials.append(m)
    if bevel > 0: add_bevel(ob, bevel, seg)
    smooth(ob); return ob

def cyl(name, r, depth, loc=(0, 0, 0), rot=(0, 0, 0), m=None, verts=48, bevel=0.0, parent=None):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=depth)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me), parent); ob.location = loc; ob.rotation_euler = rot
    if m: ob.data.materials.append(m)
    if bevel > 0: add_bevel(ob, bevel)
    smooth(ob); return ob

def cut(target, cutter):
    """Boolean difference placed before any bevel so the bevel rounds the cut edges too."""
    md = target.modifiers.new("cut_" + cutter.name, "BOOLEAN"); md.operation = "DIFFERENCE"
    md.object = cutter; md.solver = "EXACT"
    cutter.hide_render = True; cutter.hide_viewport = True
    bi = target.modifiers.find("bev")
    if bi >= 0:
        target.modifiers.move(target.modifiers.find(md.name), bi)
    return md

def prism(name, outline, depth, loc=(0, 0, 0), m=None, bevel=0.0, parent=None):
    """Extrude a closed outline drawn in XZ along Y by depth, centred on y=0."""
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    fr = [bm.verts.new((x, -depth / 2, z)) for x, z in outline]
    bk = [bm.verts.new((x, depth / 2, z)) for x, z in outline]
    n = len(outline)
    bm.faces.new(fr[::-1]); bm.faces.new(bk)
    for i in range(n):
        j = (i + 1) % n; bm.faces.new((fr[i], fr[j], bk[j], bk[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me), parent); ob.location = loc
    if m: ob.data.materials.append(m)
    if bevel > 0: add_bevel(ob, bevel)
    smooth(ob); return ob

def rrect(w, h, r, n=8):
    pts = []
    for cx, cz, a0 in ((w/2-r, h/2-r, 0), (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180), (w/2-r, -h/2+r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n); pts.append((cx + r*math.cos(a), cz + r*math.sin(a)))
    return pts

def dface(w, h, n=24):
    """Duplex face outline: circle of diameter w clipped flat at z = +/- h/2."""
    R = w / 2; a = math.asin(min(h/2/R, 0.999))
    pts = [(R*math.cos(-a + 2*a*i/n), R*math.sin(-a + 2*a*i/n)) for i in range(n + 1)]
    pts += [(R*math.cos(math.pi - a + 2*a*i/n), R*math.sin(math.pi - a + 2*a*i/n)) for i in range(n + 1)]
    return pts

def text(name, s, size, loc, m, depth=0.004, rot=(math.radians(90), 0, 0), parent=None):
    cu = bpy.data.curves.new(name, "FONT"); cu.body = s; cu.size = size; cu.extrude = depth
    cu.align_x = "CENTER"; cu.align_y = "CENTER"
    ob = link(bpy.data.objects.new(name, cu), parent); ob.location = loc; ob.rotation_euler = rot
    ob.data.materials.append(m); return ob

def screw(name, loc, dia, head_h, m, slot="slot", parent=None):
    h = cyl(name, dia/2, head_h, loc=loc, rot=(math.radians(90), 0, 0), m=m, verts=40, bevel=head_h*0.45, parent=parent)
    sw = dia * 0.16
    sl = ((dia*0.82, sw), (sw, dia*0.82)) if slot == "cross" else ((dia*0.82, sw),)
    for k, (sx, sz) in enumerate(sl):
        cut(h, box(name + "_slot%d" % k, sx, head_h*1.2, sz, loc=(loc[0], loc[1] - head_h*0.55, loc[2]), parent=parent))
    return h

# ---------------------------------------------------------------- products
def wallplate(P, holes_z, openings, plate_m, screw_m):
    """1-gang plate, front face at y=-t, back at y=0, moulded as a shell."""
    W, H, T = P["w"], P["h"], P["t"]
    pl = box("plate", W, T, H, loc=(0, -T/2, 0), m=plate_m, bevel=P["edge_r"], seg=5)
    cut(pl, box("plate_back", W - 2*P["shell"], T, H - 2*P["shell"], loc=(0, -T/2 + P["shell"], 0)))
    for i, o in enumerate(openings):
        cut(pl, prism("open%d" % i, o["outline"], T*4, loc=(o["x"], -T/2, o["z"])))
    for i, z in enumerate(holes_z):
        cut(pl, cyl("hole%d" % i, P["screw_hole"]/2, T*4, loc=(0, -T/2, z), rot=(math.radians(90), 0, 0)))
        screw("pscrew%d" % i, (0, -T - P["screw_head_h"]/2 + 0.012, z), P["screw_head"], P["screw_head_h"], screw_m)
    return pl

def strap(S, m):
    st = box("strap", S["w"], S["t"], S["len"], loc=(0, S["t"]/2 + 0.002, 0), m=m, bevel=0.01, seg=2)
    for i, z in enumerate((S["hole_spacing"]/2, -S["hole_spacing"]/2)):
        cut(st, cyl("sh%d" % i, 0.08, 0.2, loc=(0, 0, z), rot=(math.radians(90), 0, 0)))
    return st

def nema515(prefix, cx, cz, ground_up, depth):
    """NEMA 5-15R openings: slot sizes and spacing measured from the GFNT1 1:1 drawing."""
    s = SPEC["nema515"]; out = []
    sg = 1 if ground_up else -1
    for nm, dx, h in (("hot", -s["pitch"]/2, s["hot_h"]), ("neu", s["pitch"]/2, s["neu_h"])):
        out.append(box(prefix + nm, s["slot_w"], depth, h, loc=(cx + dx, 0, cz)))
    gw = s["gnd_w"]; gz = cz + sg*s["gnd_dz"]
    out.append(box(prefix + "g1", gw, depth, gw*0.55, loc=(cx, 0, gz + sg*gw*0.22)))
    out.append(cyl(prefix + "g2", gw/2, depth, loc=(cx, 0, gz), rot=(math.radians(90), 0, 0)))
    return out

def build_recep():
    P, S, F, B = D["plate"], D["strap"], D["face"], D["body"]
    W = M("nylon_white"); ST = M("steel_zinc"); DK = M("contact_shadow")
    fz = F["centre_dz"]
    ops = [{"x": 0, "z": z, "outline": dface(F["w"] + 2*P["clear"], F["h"] + 2*P["clear"])} for z in (fz, -fz)]
    wallplate(P, [0.0], ops, W, W)
    strap(S, ST)
    box("body", B["w"], B["depth"], B["h"], loc=(0, S["t"] + B["depth"]/2, 0), m=W, bevel=0.06)
    for k, z in enumerate((fz, -fz)):
        dep = F["proud"] + 0.1
        f = prism("face%d" % k, dface(F["w"], F["h"]), dep, loc=(0, -F["proud"] + dep/2, z), m=W, bevel=0.02)
        for c in nema515("f%d_" % k, 0, z + F["slot_dz"], ground_up=False, depth=0.36):
            c.location.y = -F["proud"]; cut(f, c)
        box("cav%d" % k, F["w"]*0.8, 0.02, F["h"]*0.8, loc=(0, -F["proud"] + 0.17, z), m=DK)
    for sx in (-1, 1):
        for z in (fz*0.6, -fz*0.6):
            cyl("term%d%.1f" % (sx, z), 0.15, 0.06, loc=(sx*(B["w"]/2 + 0.03), S["t"] + 0.25, z),
                rot=(0, math.radians(90), 0), m=ST, bevel=0.015)

def build_gfci():
    P, S, F, B = D["plate"], D["strap"], D["face"], D["body"]
    W = M("nylon_white"); ST = M("steel_zinc"); DK = M("contact_shadow"); INK = M("ink")
    ops = [{"x": 0, "z": 0, "outline": rrect(F["w"] + 2*P["clear"], F["h"] + 2*P["clear"], 0.04)}]
    wallplate(P, [P["screw_spacing"]/2, -P["screw_spacing"]/2], ops, W, W)
    strap(S, ST)
    box("body", B["w"], B["depth"], B["h"], loc=(0, S["t"] + B["depth"]/2, 0), m=W, bevel=0.08)
    dep = F["proud"] + 0.3
    f = prism("face", rrect(F["w"], F["h"], 0.05), dep, loc=(0, -F["proud"] + dep/2, 0), m=W, bevel=0.02)
    for zc in (F["upper_slots_dz"], F["lower_slots_dz"]):
        for c in nema515("g%.2f" % zc, 0, zc, ground_up=True, depth=0.36):
            c.location.y = -F["proud"]; cut(f, c)
        box("cav%.2f" % zc, F["w"]*0.7, 0.02, 0.9, loc=(0, -F["proud"] + 0.15, zc + 0.2), m=DK)
    for nm in ("test", "reset"):
        b = F[nm]
        cut(f, box("bc_" + nm, b["w"] + 0.03, 0.5, b["h"] + 0.03, loc=(0, -F["proud"], b["dz"])))
        box("btn_" + nm, b["w"], 0.12, b["h"], loc=(0, -F["proud"] + 0.05, b["dz"]), m=W, bevel=0.025)
        text("t_" + nm, nm.upper(), b["h"]*0.5, (0, -F["proud"] - 0.0125, b["dz"]), INK, depth=0.002)
    led = F["led"]
    box("led", led["s"], 0.02, led["s"], loc=(led["dx"], -F["proud"] - 0.004, led["dz"]), m=M("led_green"), bevel=0.004)

def build_switch():
    P, S, T, FR = D["plate"], D["strap"], D["toggle"], D["frame"]
    W = M("nylon_white"); ST = M("steel_zinc"); INK = M("ink")
    o = P["opening"]
    wallplate(P, [P["screw_spacing"]/2, -P["screw_spacing"]/2], [{"x": 0, "z": 0, "outline": rrect(o["w"], o["h"], 0.03)}], W, W)
    strap(S, ST)
    box("frame", FR["w"], FR["depth"], FR["h"], loc=(0, S["t"] + FR["depth"]/2, 0), m=W, bevel=0.05)
    box("bush", o["w"] - 0.03, 0.24, o["h"] - 0.03, loc=(0, 0.0, 0), m=W, bevel=0.02)
    piv = bpy.data.objects.new("pivot", None); link(piv); piv.location = (0, -0.1, 0)
    piv.rotation_euler = (math.radians(T["tilt_deg"]), 0, 0)  # lever toward -Y, tipped down (OFF)
    L = T["len"]
    outline = [(-T["w_root"]/2, 0), (T["w_root"]/2, 0), (T["w_tip"]/2, -L), (-T["w_tip"]/2, -L)]
    lv = prism("lever", outline, T["thick"], m=W, bevel=0.03, parent=piv)
    lv.rotation_euler = (math.radians(-90), 0, 0)
    if T.get("marking", "OFF"): text("off", T.get("marking", "OFF"), T["w_tip"]*0.42, (0, -L*0.62, -T["thick"]/2 - 0.0035), INK, depth=0.002,
         rot=(math.radians(180), 0, 0), parent=piv)

def build_discf():
    E = D["encl"]; G = M("ansi49_enamel"); DG = M("handle_dark"); GV = M("steel_zinc")
    w, h, d = E["w"], E["h"], E["d"]
    bx = box("encl", w, d, h, loc=(0, d/2, 0), m=G, bevel=0.09, seg=4)
    cut(bx, box("seam", w + 0.4, 0.03, h + 0.4, loc=(0, E["cover_t"], 0)))
    for i, x in enumerate(E["ko_x"]):
        for zf in (h/2, -h/2):
            for r, dep in ((E["ko_d"][1]/2, 0.035), (E["ko_d"][0]/2, 0.07)):
                cut(bx, cyl("ko%d%.0f%.2f" % (i, zf, r), r + 0.02, dep, loc=(x, E.get("ko_y", d/2), zf)))
                cut(bx, cyl("ki%d%.0f%.2f" % (i, zf, r), r, dep*2.4, loc=(x, E.get("ko_y", d/2), zf)))
    H = E["handle"]
    cyl("hub", H["hub_r"], 0.3, loc=(w/2 + 0.12, H.get("y", d*0.45), H["z"]), rot=(0, math.radians(90), 0), m=DG, bevel=0.04)
    piv = bpy.data.objects.new("hpiv", None); link(piv); piv.location = (w/2 + 0.22, H.get("y", d*0.45), H["z"])
    piv.rotation_euler = (math.radians(H["angle_deg"]), 0, 0)
    box("lever", 0.3, 0.42, H["len"], loc=(0, 0, -H["len"]/2), m=DG, bevel=0.08, parent=piv)
    for z in (h/2 - 1.0, -h/2 + 1.0):
        cyl("hinge%.0f" % z, 0.12, 0.9, loc=(-w/2 - 0.02, E["cover_t"], z), m=G, bevel=0.03)
    hs = box("hasp", 0.12, 0.8, 0.9, loc=(w/2 + 0.08, 0.45, H["z"] + 1.5), m=G, bevel=0.03)
    for k in (0, 1):
        cut(hs, cyl("hh%d" % k, E["hasp_hole"]/2, 0.4, loc=(w/2 + 0.08, 0.25 + 0.38*k, H["z"] + 1.62), rot=(0, math.radians(90), 0)))

def build_panel():
    B, C = D["box"], D["cover"]; G = M("ansi49_enamel"); GV = M("galvanized"); DG = M("handle_dark"); ST = M("steel_zinc")
    box("mh_box", B["w"], B["d"], B["h"], loc=(0, C["t"] + B["d"]/2, 0), m=GV, bevel=0.06)
    cv = box("nc_cover", C["w"], C["t"], C["h"], loc=(0, C["t"]/2, 0), m=G, bevel=0.03)
    dr = C["door"]
    cut(cv, box("door_gap", dr["w"] + 0.12, C["t"]*0.6, dr["h"] + 0.12, loc=(0, -C["t"]*0.2 + 0.0, dr["dz"])))
    box("door", dr["w"], C["t"], dr["h"], loc=(0, -C["t"]*0.15, dr["dz"]), m=G, bevel=0.04)
    L = dr["latch"]
    lx = dr["w"]/2 - L["dx_from_edge"]; lz = dr["dz"] + dr["h"]/2 - L["dz_from_top"]
    box("latch", L["w"], 0.12, L["h"], loc=(lx, -C["t"]*0.65 - 0.02, lz), m=DG, bevel=0.04)
    cyl("lockcyl", 0.18, 0.1, loc=(lx, -C["t"]*0.65 - 0.1, lz + L["h"]*0.25), rot=(math.radians(90), 0, 0), m=ST, bevel=0.02)

def build_troffer():
    T = D["housing"]; W = M("paint_white"); DIF = M("acrylic_diffuser"); RF = M("reflector_white")
    L, Wd, Dp, fl = T["l"], T["w"], T["d"], T["flange"]
    frame = box("flange", Wd, 0.06, L, loc=(0, 0.03, 0), m=W, bevel=0.02)
    cut(frame, box("fl_in", Wd - 2*fl, 1, L - 2*fl))
    bw = T["basket_w"]; rd = T["refl_depth"]
    hb = rd + 0.03; ht = Dp - hb  # housing back pan sits behind the reflectors
    box("housing", Wd - 0.2, ht, L - 0.2, loc=(0, hb + ht/2, 0), m=W, bevel=0.1)
    for sx in (-1, 1):
        box("side%d" % sx, 0.05, Dp - 0.06, L - 0.2, loc=(sx*(Wd/2 - 0.12), 0.06 + (Dp - 0.06)/2, 0), m=W)
        box("endw%d" % sx, Wd - 0.2, Dp - 0.06, 0.05, loc=(0, 0.06 + (Dp - 0.06)/2, sx*(L/2 - 0.12)), m=W)
    bw = T["basket_w"]; rd = T["refl_depth"]; n = 24
    bm = bmesh.new(); me = bpy.data.meshes.new("refl")
    for side in (-1, 1):
        prof = [(side*(bw/2 + i/n*(Wd/2 - fl - bw/2)), 0.03 + rd*(1 - i/n)**1.6) for i in range(n + 1)]
        va = [bm.verts.new((x, y, L/2 - fl)) for x, y in prof]
        vb = [bm.verts.new((x, y, -(L/2 - fl))) for x, y in prof]
        for i in range(n): bm.faces.new((va[i], va[i+1], vb[i+1], vb[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    rf = link(bpy.data.objects.new("refl", me)); rf.data.materials.append(RF); smooth(rf)
    rf.modifiers.new("sol", "SOLIDIFY").thickness = 0.04
    for s in (1, -1):
        box("end%d" % s, Wd - 2*fl, rd, 0.06, loc=(0, 0.03 + rd/2, s*(L/2 - fl - 0.03)), m=RF)
    bk = cyl("basket", bw/2, L - 2*fl - 0.12, loc=(0, rd + 0.03 - bw*0.05, 0), m=DIF, verts=64)
    bk.scale = (1, T["basket_bulge"] / (bw/2), 1)

def build_sqbox():
    """4 in square drawn steel box, open face toward the camera (-Y), bottom against the wall (+Y)."""
    B = D["box"]; GV = M("galvanized"); ST = M("steel_zinc")
    w, dep, t, r = B["w"], B["depth_inside"], B["wall"], B["corner_r"]
    bx = prism("sqbox", rrect(w, w, r), dep + t, loc=(0, (dep + t)/2, 0), m=GV)
    cut(bx, prism("sqbox_in", rrect(w - 2*t, w - 2*t, max(r - t, 0.01)), dep*2, loc=(0, 0, 0)))
    def ko(name, d, loc, rot):  # knockout drawn as its stamped outline: a thin through-slot ring
        cut(bx, cyl(name + "o", d/2, t*6, loc=loc, rot=rot))
        cyl(name + "i", d/2 - B["ko_slot"], t, loc=loc, rot=rot, m=GV, verts=48)
    for i, (x, z, d) in enumerate(B["bottom_kos"]):
        ko("kb%d" % i, d, (x, dep + t/2, z), (math.radians(90), 0, 0))
    for i, (x, z) in enumerate(B["bottom_holes"]):
        cut(bx, cyl("mh%d" % i, B["hole_d"]/2, t*6, loc=(x, dep + t/2, z), rot=(math.radians(90), 0, 0)))
    for side in range(4):  # same knockout row on all four walls
        a = side * math.pi / 2
        for j, (u, d) in enumerate(B["side_kos"]):
            px, pz = (w/2 - t/2) * math.cos(a), (w/2 - t/2) * math.sin(a)
            tx, tz = -math.sin(a) * u, math.cos(a) * u
            ko("ks%d%d" % (side, j), d, (px + tx, B["side_ko_y"], pz + tz), (0, math.radians(90) - a, 0))
    for p_ in bx.data.polygons: p_.use_smooth = False  # flat sheet steel: smooth shading over boolean n-gons shows waves
    sp = B["screw_square"] / 2
    for k, (sx, sz) in enumerate(((sp, sp), (-sp, -sp))):  # two pre-installed 8-32 screws on opposite corners
        box("ear%d" % k, B["ear"], t, B["ear"], loc=(sx, B["ear_y"], sz), m=GV, bevel=0.02)
        cyl("shank%d" % k, B["screw_d"]/2, B["screw_raise"] + 0.05, loc=(sx, B["ear_y"] - (B["screw_raise"] + 0.05)/2, sz),
            rot=(math.radians(90), 0, 0), m=ST, verts=24)
        screw("bscrew%d" % k, (sx, -B["screw_raise"], sz), B["screw_head"], B["screw_head_h"], ST, slot="cross")

def circ(d, n=48):
    return [(d/2*math.cos(2*math.pi*i/n), d/2*math.sin(2*math.pi*i/n)) for i in range(n)]

def build_recep2():
    """Receptacles in a 1- or 2-gang plate: any number of devices (dims.device_x), each with round (single) or
    duplex faces. Plate holes and openings come from the plate drawing, device colour from dims.device.mat."""
    P, DV = D["plate"], D["device"]
    PL = M(P.get("mat", "nylon_white"))
    W = M(DV.get("mat", "nylon_white"))
    ST = M("steel_zinc")
    DK = M("contact_shadow")
    T = P["t"]
    pl = box("plate", P["w"], T, P["h"], loc=(0, -T/2, 0), m=PL, bevel=P["edge_r"], seg=5)
    cut(pl, box("plate_back", P["w"] - 2*P["shell"], T, P["h"] - 2*P["shell"], loc=(0, -T/2 + P["shell"], 0)))
    for i, o in enumerate(P["openings"]):
        ol = circ(o["w"]) if o["shape"] == "round" else dface(o["w"], o["h"])
        cut(pl, prism("open%d" % i, ol, T*4, loc=(o["x"], -T/2, o["z"])))
    for i, (x, z) in enumerate(P["holes"]):
        cut(pl, cyl("hole%d" % i, P["screw_hole"]/2, T*4, loc=(x, -T/2, z), rot=(math.radians(90), 0, 0)))
        screw("pscrew%d" % i, (x, -T - P["screw_head_h"]/2 + 0.012, z), P["screw_head"], P["screw_head_h"], PL)
    S, B = DV["strap"], DV["body"]
    for n, x in enumerate(D["device_x"]):
        st = box("strap%d" % n, S["w"], S["t"], S["len"], loc=(x, S["t"]/2 + 0.002, 0), m=ST, bevel=0.01, seg=2)
        for i, zh in enumerate((S["hole_spacing"]/2, -S["hole_spacing"]/2)):
            cut(st, cyl("sh%d_%d" % (n, i), 0.08, 0.2, loc=(x, 0, zh), rot=(math.radians(90), 0, 0)))
        box("body%d" % n, B["w"], B["depth"], B["h"], loc=(x, S["t"] + B["depth"]/2, 0), m=W, bevel=0.06)
        for k, F in enumerate(DV["faces"]):
            z = F["dz"]
            dep = F["proud"] + 0.1
            ol = circ(F["w"]) if F["shape"] == "round" else dface(F["w"], F["h"])
            f = prism("face%d_%d" % (n, k), ol, dep, loc=(x, -F["proud"] + dep/2, z), m=W, bevel=0.02)
            for c in nema515("f%d%d_" % (n, k), x, z + F["slot_dz"], ground_up=F["ground_up"], depth=0.36):
                c.location.y = -F["proud"]
                cut(f, c)
            box("cav%d_%d" % (n, k), F["w"]*0.8, 0.02, F.get("h", F["w"])*0.8, loc=(x, -F["proud"] + 0.17, z), m=DK)

def build_dataport():
    """QuickPort style wallplate: flat face inside a sloped border, square port openings, snap-in jacks behind them."""
    P, J = D["plate"], D["jack"]
    PL = M("nylon_white")
    JW = M(J.get("mat", "nylon_white"))
    DK = M("contact_shadow")
    w, h, t, fw, fh = P["w"], P["h"], P["t"], P["face_w"], P["face_h"]
    me = bpy.data.meshes.new("plate")
    bm = bmesh.new()
    bk = [bm.verts.new((sx*w/2, 0, sz*h/2)) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    fr = [bm.verts.new((sx*fw/2, -t, sz*fh/2)) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    bm.faces.new(bk)
    bm.faces.new(fr[::-1])
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((bk[i], fr[i], fr[j], bk[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    pl = link(bpy.data.objects.new("plate", me))
    pl.data.materials.append(PL)
    add_bevel(pl, P["edge_r"], 3)
    smooth(pl)
    cut(pl, box("plate_back", w - 2*P["shell"], t, h - 2*P["shell"], loc=(0, -t/2 + P["shell"], 0)))
    for i, (x, z) in enumerate(P["ports"]):
        cut(pl, box("open%d" % i, P["open_w"], t*4, P["open_h"], loc=(x, -t/2, z)))
    for i, z in enumerate(P["holes_z"]):
        cut(pl, cyl("hole%d" % i, P["screw_hole"]/2, t*4, loc=(0, -t/2, z), rot=(math.radians(90), 0, 0)))
        screw("pscrew%d" % i, (0, -t - P["screw_head_h"]/2 + 0.012, z), P["screw_head"], P["screw_head_h"], PL)
    yf = -t + J["recess"]
    for n, (x, z) in enumerate(P["ports"]):
        jb = box("jack%d" % n, J["w"], J["depth"], J["h"], loc=(x, yf + J["depth"]/2, z), m=JW, bevel=0.015, seg=2)
        for k, (cw, ctop, cbot) in enumerate(J["port"]):
            cut(jb, box("port%d_%d" % (n, k), cw, 0.6, ctop - cbot, loc=(x, yf, z + (ctop + cbot)/2)))
        cw, ctop, cbot = J["port"][0]
        box("pcav%d" % n, cw, 0.02, ctop - cbot, loc=(x, yf + J["cavity"], z + (ctop + cbot)/2), m=DK)

def build_scbox():
    """Screw cover box: welded steel body, flat lift-off cover with corner screws, back mounting holes."""
    B = D["box"]
    G = M(B.get("mat", "ansi61_powder"))
    ST = M("steel_zinc")
    w, h, d, ct = B["w"], B["h"], B["d"], B["cover_t"]
    bd = d - ct
    bx = box("body", w, bd, h, loc=(0, ct + bd/2, 0), m=G, bevel=0.03, seg=2)
    for i, (x, z) in enumerate(B["back_holes"]):
        cut(bx, cyl("bh%d" % i, B["hole_d"]/2, 0.3, loc=(x, d, z), rot=(math.radians(90), 0, 0)))
    box("cover", w - 2*B["cover_inset"], ct, h - 2*B["cover_inset"], loc=(0, ct/2 - B["gap"], 0), m=G, bevel=0.02, seg=2)
    for i, (x, z) in enumerate(B["screws"]):
        screw("cscrew%d" % i, (x, -B["gap"] - B["screw_head_h"]/2 + 0.01, z), B["screw_head"], B["screw_head_h"], ST)

def build_wafer():
    """Wafer downlight: round trim with lens toward the camera (-Y), finned body behind the ceiling line (y = 0)."""
    W = D["wafer"]
    PW = M("paint_white")
    DIF = M("acrylic_diffuser")
    r90 = (math.radians(90), 0, 0)
    tr = cyl("trim", W["trim_d"]/2, W["trim_t"], loc=(0, -W["trim_t"]/2, 0), rot=r90, m=PW, verts=96, bevel=W["trim_edge"])
    cut(tr, cyl("lens_seat", W["aperture"]/2, W["trim_t"], loc=(0, -W["trim_t"], 0), rot=r90))
    cyl("lens", W["aperture"]/2, W["lens_t"], loc=(0, -W["trim_t"] + W["lens_t"]/2 + W["lens_recess"], 0), rot=r90, m=DIF, verts=96)
    cyl("body", W["body_d"]/2, W["body_h"], loc=(0, W["body_h"]/2, 0), rot=r90, m=PW, verts=96, bevel=0.03)


def sqloft(name, prof, rc, m, thick, cap=False, n=4):
    """Square loft: prof is a list of (half size, y) rings, each a rounded square (corner radius rc, clipped to the
    ring), joined in order and given sheet thickness. cap closes the last ring with a flat face."""
    me = bpy.data.meshes.new(name); bm = bmesh.new(); rings = []
    for h, y in prof:
        r_ = min(rc, h * 0.9) if h > 0 else 0.001
        rings.append([bm.verts.new((x, y, z)) for x, z in rrect(2*max(h, 0.002), 2*max(h, 0.002), r_, n)])
    k = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        for i in range(k):
            j = (i + 1) % k; bm.faces.new((a[i], a[j], b[j], b[i]))
    if cap: bm.faces.new(rings[-1])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me)); ob.data.materials.append(m); smooth(ob)
    sd = ob.modifiers.new("sol", "SOLIDIFY"); sd.thickness = thick; sd.offset = 1.0
    return ob

def bell(lip_h, lip_y, top_h, top_y, steps=14):
    """Cone flare: nearly flat at the lip, steep near the top (x linear, y quadratic in t)."""
    return [(lip_h + (top_h - lip_h)*t, lip_y + (top_y - lip_y)*t*t) for t in (i/steps for i in range(steps + 1))]

def build_sqdiff():
    """Square cone ceiling diffuser: lay-in frame face at y = 0 toward the camera (-Y), cones hanging below the
    ceiling line (-Y), backpan and round inlet neck above it (+Y)."""
    S = D["diff"]; W = M(S.get("mat", "paint_white")); t = S["sheet_t"]; rc = S["corner_r"]
    F = S["frame"]
    sqloft("frame", [(F["overall"]/2, -F["face_t"]), (F["lip"]/2, -F["face_t"]), (F["lip"]/2, 0.0)], rc, W, t)
    bp = S["backpan"]
    sqloft("backpan", bell(F["lip"]/2, 0.0, bp["top_half"], S["B"]) + [(S["neck_od"]/2, S["B"])], rc, W, t)
    cyl("neck", S["neck_od"]/2, S["neck_h"], loc=(0, S["B"] + S["neck_h"]/2, 0), rot=(math.radians(90), 0, 0), m=W, verts=96)
    cut(bpy.data.objects["neck"], cyl("neck_in", S["neck_od"]/2 - t, S["neck_h"]*3, loc=(0, S["B"] + S["neck_h"]/2, 0), rot=(math.radians(90), 0, 0), verts=96))
    for i, c in enumerate(S["cones"]):
        prof = bell(c["lip"]/2, -c["lip_drop"], c["top_half"], c["top_y"]) + [(c["in_half"], c["top_y"])]
        sqloft("cone%d" % i, prof, rc, W, t, cap=c["in_half"] <= 0)
    P = S["plaque"]
    oc = [(P["across_flats"]/2/math.cos(math.pi/8)*math.cos(math.pi/8 + i*math.pi/4),
           P["across_flats"]/2/math.cos(math.pi/8)*math.sin(math.pi/8 + i*math.pi/4)) for i in range(8)]
    pq = prism("plaque", oc, P["t"], loc=(0, P["y"] - P["t"]/2, 0), m=W, bevel=0.02)
    cyl("button", P["button_d"]/2, P["t"], loc=(0, P["y"] - P["t"]*1.5, 0), rot=(math.radians(90), 0, 0), m=W, verts=48, bevel=0.015)

def revolve_y(name, prof, m, steps=96, parent=None):
    """Solid of revolution about the Y axis from a closed (r, y) outline. y < 0 is toward the camera."""
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    vs = [bm.verts.new((r, y, 0.0)) for r, y in prof]
    es = [bm.edges.new((vs[i], vs[(i + 1) % len(vs)])) for i in range(len(vs))]
    bmesh.ops.spin(bm, geom=vs + es, cent=(0, 0, 0), axis=(0, 1, 0), steps=steps, angle=2*math.pi)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me), parent)
    if m: ob.data.materials.append(m)
    smooth(ob); return ob

def build_drain():
    """Round drain or cleanout seen face-on: revolved parts (body, clamp, collar, top) from dims.drain.parts,
    an optional square-hole pattern cut in one part, optional hex bolts on a circle."""
    Dd = D["drain"]
    obs = {}
    for P in Dd["parts"]:
        obs[P["name"]] = revolve_y(P["name"], P["profile"], M(P["mat"]), steps=P.get("steps", 96))
    for Zc in Dd.get("zcyls", []):  # optional upright cylinders (pipe or tee body behind a cover)
        cyl(Zc["name"], Zc["r"], Zc["len"], loc=(Zc.get("x", 0), Zc["y"], Zc.get("z", 0)), m=M(Zc["mat"]), verts=64, bevel=Zc.get("bevel", 0.05))
    Hh = Dd.get("holes")
    if Hh:  # one cutter object holding every opening, so the strainer takes a single boolean
        me = bpy.data.meshes.new("holes_cut"); bm = bmesh.new()
        s, p, rmax = Hh["size"], Hh["pitch"], Hh["r_max"]
        n = int(rmax / p) + 1; cnt = 0
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                x, z = (i + Hh.get("offset", 0.0)) * p, (j + Hh.get("offset", 0.0)) * p
                if math.hypot(x, z) + s*0.71 > rmax: continue
                g = bmesh.ops.create_cube(bm, size=1.0)["verts"]
                bmesh.ops.scale(bm, vec=(s, Hh["depth"], s), verts=g)
                bmesh.ops.translate(bm, vec=(x, Hh["y"], z), verts=g); cnt += 1
        bm.to_mesh(me); bm.free()
        cutter = link(bpy.data.objects.new("holes_cut", me))
        cut(obs[Hh["part"]], cutter)
        print("DRAIN holes %d open area %.2f sq in" % (cnt, cnt*s*s))
    Bt = Dd.get("bolts")
    if Bt:
        BM = M(Bt.get("mat", "steel_zinc"))
        for k in range(Bt["n"]):
            a = math.radians(Bt["start_deg"] + 360.0*k/Bt["n"])
            x, z = Bt["r"]*math.cos(a), Bt["r"]*math.sin(a)
            h = Bt["y_bot"] - Bt["y_top"]
            cyl("bolt%d" % k, Bt.get("radius", Bt.get("across_flats", 0)/math.sqrt(3)), h, loc=(x, (Bt["y_bot"] + Bt["y_top"])/2, z),
                rot=(math.radians(90), 0, 0), m=BM, verts=Bt.get("verts", 6), bevel=Bt.get("bevel", 0.02))

def build_ballvalve():
    """Two-piece ball valve: body revolved about the pipe axis (X), stem boss, nuts, lever handle with grip.
    Stem on Z through x = 0, pipe axis on z = 0, handle runs along +X."""
    V = D["valve"]
    BR = M(V.get("body_mat", "bronze")); ST = M(V.get("nut_mat", "steel_zinc")); GR = M(V.get("grip_mat", "vinyl_white"))
    x0 = -V["b"]
    prof = [(r, x + x0) for x, r in V["profile"]]
    bd = revolve_y("body", prof, BR, steps=96)
    bd.rotation_euler = (0, 0, math.radians(-90))  # pipe axis Y -> X, profile x runs left to right
    for P in V.get("stack", []):  # vertical parts on the stem axis
        cyl(P["name"], P["r"], P["z1"] - P["z0"], loc=(0, 0, (P["z0"] + P["z1"])/2), m=ST if P.get("mat") == "nut" else BR,
            verts=P.get("verts", 48), bevel=P.get("bevel", 0.015))
    H = V["handle"]
    pts = H["path"]
    for i in range(len(pts) - 1):
        (xa, za), (xb, zb) = pts[i], pts[i + 1]
        L = math.hypot(xb - xa, zb - za)
        b = box("lever%d" % i, L + H["t"], H["w"], H["t"], loc=((xa + xb)/2, 0, (za + zb)/2), m=ST, bevel=0.01, seg=2)
        b.rotation_euler = (0, -math.atan2(zb - za, xb - xa), 0)
    g = H["grip"]
    box("grip", g["x1"] - g["x0"], g["w"], g["t"], loc=((g["x0"] + g["x1"])/2, 0, g["z"]), m=GR, bevel=g["t"]*0.45, seg=4)

def build_tank():
    """Upright cylindrical tank (water heater, expansion tank): revolved shells about Z from dims.tank.parts,
    top nipples, side bosses (T&P, gauges) and front boxes (gas valve, access door). Front faces the camera (-Y)."""
    T = D["tank"]
    for P in T["parts"]:  # profile is (r, z), revolved about Y then stood up so the axis is Z
        ob = revolve_y(P["name"], [(r, -z) for r, z in P["profile"]], M(P["mat"]), steps=P.get("steps", 128))
        ob.rotation_euler = (math.radians(-90), 0, 0)
    for N in T.get("nipples", []):
        cyl(N["name"], N["d"]/2, N["h"], loc=(N["x"], N.get("y", 0), N["z"] + N["h"]/2), m=M(N["mat"]), verts=32, bevel=0.03)
    for S in T.get("side", []):  # radial boss at angle a (deg from front, toward +X) and height z
        a = math.radians(S["a"]); R0 = T["r"]
        ux, uy = math.sin(a), -math.cos(a)
        for k, (d, l0, l1, mt) in enumerate(S["stack"]):  # (diameter, from, to) measured out from the jacket
            L = l1 - l0; rr = R0 + (l0 + l1)/2
            c = cyl("%s%d" % (S["name"], k), d/2, L, loc=(ux*rr, uy*rr, S["z"]), m=M(mt), verts=S.get("verts", 32), bevel=0.04)
            c.rotation_euler = (math.radians(90), 0, a)
    for B in T.get("front", []):  # boxes on the front face, w x h, standing out d from the jacket
        box(B["name"], B["w"], B["d"], B["h"], loc=(B.get("x", 0), -T["r"] - B["d"]/2 + B.get("sink", 0.3), B["z"]), m=M(B["mat"]),
            bevel=B.get("bevel", 0.12), seg=3)

BUILD = {"recep": build_recep, "gfci": build_gfci, "switch": build_switch, "discf": build_discf,
         "panel": build_panel, "troffer": build_troffer, "sqbox": build_sqbox, "recep2": build_recep2,
         "dataport": build_dataport, "scbox": build_scbox, "wafer": build_wafer}
BUILD["sqdiff"] = build_sqdiff
def build_grille():
    """Louvered face grille: flat border frame with its face at y = 0 toward the camera (-Y) and an outer lip turned
    back to the wall, square sleeve into the duct (+Y), roll formed 45 deg blades on a fixed pitch, mullions behind."""
    G = D["grille"]; W = M(G.get("mat", "paint_white")); t = G["sheet_t"]
    ow, oh, iw, ih = G["overall_w"], G["overall_h"], G["open_w"], G["open_h"]
    fr = box("frame", ow, t, oh, loc=(0, t/2, 0), m=W, bevel=0.01, seg=2)
    cut(fr, box("frame_open", iw, t*4, ih, loc=(0, t/2, 0)))
    lp = G["lip"]
    for s in (1, -1):
        box("lip_x%d" % s, ow, lp, t, loc=(0, lp/2, s*(oh/2 - t/2)), m=W)
        box("lip_z%d" % s, t, lp, oh, loc=(s*(ow/2 - t/2), lp/2, 0), m=W)
    sl = G["sleeve"]
    for s in (1, -1):
        box("sleeve_x%d" % s, iw + 2*t, sl, t, loc=(0, sl/2, s*(ih/2 + t/2)), m=W)
        box("sleeve_z%d" % s, t, sl, ih, loc=(s*(iw/2 + t/2), sl/2, 0), m=W)
    B = G["blade"]; bt = B["t"]; L = iw - 0.01
    run = B["slope_run"]; ln = run * math.sqrt(2)
    k = 0
    while True:
        zs = ih/2 - B["first_off"] - k*B["pitch"]
        if zs - run - B["bulb_d"]/2 < -ih/2: break
        box("bl_v%d" % k, L, B["back_y"] - B["knee_y"], bt, loc=(0, (B["back_y"] + B["knee_y"])/2, zs), m=W)
        sg = box("bl_s%d" % k, L, ln, bt, loc=(0, B["knee_y"] - run/2, zs - run/2), m=W)
        sg.rotation_euler = (math.radians(45), 0, 0)
        cyl("bl_b%d" % k, B["bulb_d"]/2, L, loc=(0, B["knee_y"] - run, zs - run), rot=(0, math.radians(90), 0), m=W, verts=16)
        k += 1
    for i, x in enumerate(G.get("mullion_x", [])):
        box("mullion%d" % i, G["mullion_w"], B["back_y"] - B["knee_y"] + run, ih, loc=(x*iw, (B["back_y"] + B["knee_y"] - run)/2 + bt, 0), m=W)
    for i, (x, z) in enumerate(G.get("screws", [])):
        screw("gscrew%d" % i, (x, -G["screw_head_h"]/2 + 0.01, z), G["screw_head"], G["screw_head_h"], W, slot="cross")
BUILD["grille"] = build_grille
def build_register():
    """Double deflection supply register: flat border frame (face at y = 0 toward the camera, -Y) with a lip back to
    the wall, sleeve into the duct (+Y), flat front blades with hemmed front edges, rear blades at right angles behind
    them, opposed blade damper box behind the sleeve. front_axis "z" = front blades vertical (parallel to the short
    side of a wide register)."""
    G = D["register"]; W = M(G.get("mat", "paint_white")); t = G["sheet_t"]
    DK = M(G.get("damper_mat", "paint_white"))
    ow, oh, iw, ih = G["overall_w"], G["overall_h"], G["open_w"], G["open_h"]
    fr = box("frame", ow, t, oh, loc=(0, t/2, 0), m=W, bevel=0.01, seg=2)
    cut(fr, box("frame_open", iw, t*4, ih, loc=(0, t/2, 0)))
    lp = G["lip"]
    for s in (1, -1):
        box("lip_x%d" % s, ow, lp, t, loc=(0, lp/2, s*(oh/2 - t/2)), m=W)
        box("lip_z%d" % s, t, lp, oh, loc=(s*(ow/2 - t/2), lp/2, 0), m=W)
    def sleeve(name, y0, y1, m):
        d = y1 - y0
        for s in (1, -1):
            box(name + "_x%d" % s, iw + 2*t, d, t, loc=(0, y0 + d/2, s*(ih/2 + t/2)), m=m)
            box(name + "_z%d" % s, t, d, ih, loc=(s*(iw/2 + t/2), y0 + d/2, 0), m=m)
    sleeve("sleeve", 0.0, G["sleeve"], W)
    def blade_set(name, B, along_z):
        span = iw if along_z else ih          # blades are stacked across this span
        length = (ih if along_z else iw) - 0.01
        n = int((span - 2*B["end_off"]) / B["pitch"] + 1e-6) + 1
        p0 = -(n - 1) * B["pitch"] / 2
        dep = B["back_y"] - B["front_y"]
        for k in range(n):
            u = p0 + k*B["pitch"]
            if along_z:
                box("%s%d" % (name, k), B["t"], dep, length, loc=(u, B["front_y"] + dep/2, 0), m=W)
                if B.get("hem_d"):
                    cyl("%sh%d" % (name, k), B["hem_d"]/2, length, loc=(u, B["front_y"] + B["hem_d"]/2, 0), m=W, verts=16)
            else:
                box("%s%d" % (name, k), length, dep, B["t"], loc=(0, B["front_y"] + dep/2, u), m=W)
                if B.get("hem_d"):
                    cyl("%sh%d" % (name, k), B["hem_d"]/2, length, loc=(0, B["front_y"] + B["hem_d"]/2, u), rot=(0, math.radians(90), 0), m=W, verts=16)
    fz = G.get("front_axis", "x") == "z"
    blade_set("fb", G["front"], fz)
    blade_set("rb", G["rear"], not fz)
    DP = G.get("damper")
    if DP:
        sleeve("damper", G["sleeve"], G["sleeve"] + DP["depth"], DK)
        n = DP["blades"]; ph = ih / n
        for k in range(n):
            z = -ih/2 + ph*(k + 0.5)
            bd = box("db%d" % k, iw - 0.02, DP["blade_t"], ph*0.98, loc=(0, G["sleeve"] + DP["depth"]/2, z), m=DK)
            bd.rotation_euler = (math.radians(DP["open_deg"] * (1 if k % 2 else -1)), 0, 0)
    for i, (x, z) in enumerate(G.get("screws", [])):
        screw("rscrew%d" % i, (x, -G["screw_head_h"]/2 + 0.01, z), G["screw_head"], G["screw_head_h"], W, slot="cross")
BUILD["register"] = build_register
def revolve(name, prof, m, thick, seg=96):
    """Surface of revolution about the Y axis from a list of (radius, y) points, given sheet thickness.
    A point with radius 0 closes the centre."""
    me = bpy.data.meshes.new(name); bm = bmesh.new(); rings = []
    for r, y in prof:
        if r <= 1e-4: rings.append([bm.verts.new((0, y, 0))]); continue
        rings.append([bm.verts.new((r*math.cos(2*math.pi*i/seg), y, r*math.sin(2*math.pi*i/seg))) for i in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            if len(b) == 1: bm.faces.new((a[i], a[j], b[0]))
            elif len(a) == 1: bm.faces.new((a[0], b[j], b[i]))
            else: bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me)); ob.data.materials.append(m)
    for p_ in ob.data.polygons: p_.use_smooth = True
    sd = ob.modifiers.new("sol", "SOLIDIFY"); sd.thickness = thick; sd.offset = 0.0
    return ob

def build_rounddiff():
    """Round cone ceiling diffuser: ceiling plane at y = 0, cones hanging toward the camera (-Y), outer cone rising
    to a round neck behind the ceiling (+Y). Profiles are (radius, y) lists from specs."""
    R = D["rdiff"]; W = M(R.get("mat", "paint_white")); t = R["sheet_t"]
    for i, prof in enumerate(R["cones"]):
        revolve("rcone%d" % i, prof, W, t)
    nb = R["neck_base_y"]
    nk = cyl("neck", R["neck_d"]/2, R["neck_h"], loc=(0, nb + R["neck_h"]/2, 0), rot=(math.radians(90), 0, 0), m=W, verts=96)
    cut(nk, cyl("neck_in", R["neck_d"]/2 - t, R["neck_h"]*3, loc=(0, nb + R["neck_h"]/2, 0), rot=(math.radians(90), 0, 0), verts=96))
BUILD["rounddiff"] = build_rounddiff
def build_rdamper():
    """Round single blade balancing damper: duct sleeve along X with rolled beads, butterfly blade on an axle along Y,
    hand locking quadrant on the side facing the camera (-Y): disc plate with two ears, square hub, pointer and lever."""
    Q = D["rdamper"]; G = M(Q.get("mat", "galvanized")); ST = M("steel_zinc")
    R = Q["dia"]/2; L = Q["len"]; t = Q["sheet_t"]; r90y = (0, math.radians(90), 0); r90x = (math.radians(90), 0, 0)
    sh = cyl("sleeve", R, L, rot=r90y, m=G, verts=96)
    cut(sh, cyl("sleeve_in", R - t, L*2, rot=r90y, verts=96))
    for i, x in enumerate(Q["bead_x"]):
        bd = cyl("bead%d" % i, R + Q["bead_h"], Q["bead_w"], loc=(x, 0, 0), rot=r90y, m=G, verts=96, bevel=Q["bead_w"]*0.45)
        cut(bd, cyl("bead_in%d" % i, R - t, Q["bead_w"]*3, loc=(x, 0, 0), rot=r90y, verts=96))
    bl = cyl("blade", R - Q["blade_gap"], Q["blade_t"], rot=(0, 0, 0), m=G, verts=96)
    bl.rotation_euler = (0, math.radians(90 - Q["blade_open_deg"]), 0)  # disc turns about the axle (Y), 0 deg open = closed across the duct
    cyl("axle", Q["axle"]/2, 2*R + 0.4, rot=r90x, m=ST, verts=4)
    P = Q["quad"]; y0 = -R - P["standoff"]
    plate = cyl("qplate", P["disc_d"]/2, P["t"], loc=(0, y0, 0), rot=r90x, m=ST, verts=64, bevel=0.01)
    for s in (1, -1):
        ear = cyl("qear%d" % s, P["ear_r"], P["t"], loc=(s*(P["ear_span"]/2 - P["ear_r"]), y0, 0), rot=r90x, m=ST, verts=32, bevel=0.01)
        cut(ear, cyl("qhole%d" % s, P["hole_d"]/2, 1.0, loc=(s*(P["ear_span"]/2 - P["ear_r"]), y0, 0), rot=r90x, verts=24))
        box("qtab%d" % s, P["ear_span"]/2 - P["ear_r"], P["t"], P["ear_r"]*2, loc=(s*(P["ear_span"]/2 - P["ear_r"])/2, y0, 0), m=ST)
    box("qhub", P["hub"], P["hub_h"], P["hub"], loc=(0, y0 - P["t"]/2 - P["hub_h"]/2, 0), m=ST, bevel=0.02)
    def arm(name, p0, p1, w, th, yy):
        dx, dz = p1[0] - p0[0], p1[1] - p0[1]; ln = math.hypot(dx, dz)
        a = box(name, ln, th, w, loc=((p0[0] + p1[0])/2, yy, (p0[1] + p1[1])/2), m=ST, bevel=min(w, th)*0.3)
        a.rotation_euler = (0, -math.atan2(dz, dx), 0)
        return a
    yl = y0 - P["t"]/2 - P["hub_h"] - P["lever_t"]/2
    arm("qpointer", (0, 0), P["pointer_end"], P["pointer_w"], P["lever_t"], yl)
    arm("qlever", P["pivot"], P["lever_end"], P["lever_w"], P["lever_t"], yl - P["lever_t"])
    cyl("qwing", P["nut_d"]/2, P["nut_h"], loc=(P["pivot"][0], yl - P["lever_t"]*1.5 - P["nut_h"]/2, P["pivot"][1]), rot=r90x, m=ST, verts=24, bevel=0.02)
BUILD["rdamper"] = build_rdamper
def build_fanceil():
    """Ceiling exhaust fan: square grille below the ceiling line toward the camera (-Y), mounting flange at the
    ceiling (y = 0), steel housing behind it (+Y) and a stepped round duct adapter on one side wall (+X)."""
    F = D["fan"]; GW = M(F.get("grille_mat", "nylon_white")); HS = M(F.get("housing_mat", "galvanized"))
    AD = M(F.get("adapter_mat", "galvanized"))
    g = F["grille"]
    gr = box("grille", g["w"], g["t"], g["w"], loc=(0, -g["t"]/2, 0), m=GW, bevel=g["edge_r"], seg=6)
    if g.get("gap"):
        cut(gr, box("grille_gap", g["w"] - 2*g["gap_in"], g["gap"], g["w"] - 2*g["gap_in"], loc=(0, -g["gap_y"], 0)))
        cut(gr, box("grille_gap_core", g["w"] - 2*g["gap_in"] - 2*g["gap_w"], g["gap"]*2, g["w"] - 2*g["gap_in"] - 2*g["gap_w"], loc=(0, -g["gap_y"], 0)))
    h = F["housing"]
    box("flange", h["flange_x"], h["flange_t"], h["flange_z"], loc=(0, h["flange_t"]/2, 0), m=HS, bevel=0.02, seg=2)
    box("housing", h["w"], h["d"], h["w"], loc=(0, h["d"]/2, 0), m=HS, bevel=0.06, seg=3)
    a = F["adapter"]; x0 = h["w"]/2; r90y = (0, math.radians(90), 0)
    box("adapter_plate", a["plate_t"], a["plate"], a["plate"], loc=(x0 + a["plate_t"]/2, a["y"], a["z"]), m=AD, bevel=0.03)
    x = x0 + a["plate_t"]
    for i, (dia, ln) in enumerate(a["collars"]):
        c = cyl("collar%d" % i, dia/2, ln, loc=(x + ln/2, a["y"], a["z"]), rot=r90y, m=AD, verts=64)
        cut(c, cyl("collar_in%d" % i, dia/2 - a["wall"], ln*3, loc=(x + ln/2, a["y"], a["z"]), rot=r90y, verts=64))
        x += ln
BUILD["fanceil"] = build_fanceil
def build_firedamper():
    """Curtain fire damper (vertical mount, blades out of the airstream): roll-formed channel frame, depth along Y with
    the face toward the camera (-Y), inward flanges front and back, a high hat above the opening holding the folded
    curtain blade pack, fusible link under the pack."""
    F = D["firedamper"]; G = M(F.get("mat", "galvanized")); ST = M("steel_zinc")
    W, H, A, dp, fl, t = F["w"], F["h"], F["hat"], F["depth"], F["flange"], F["sheet_t"]
    OH = H + A; zc = A/2  # opening centred at z = 0, hat on top
    for s in (1, -1):  # side webs, top and bottom webs
        box("web_x%d" % s, t, dp, OH, loc=(s*(W/2 + t/2), dp/2, zc), m=G)
    box("web_top", W + 2*t, dp, t, loc=(0, dp/2, H/2 + A + t/2), m=G)
    box("web_bot", W + 2*t, dp, t, loc=(0, dp/2, -H/2 - t/2), m=G)
    for y in (t/2, dp - t/2):  # inward flanges on both faces, around the opening and the hat
        for s in (1, -1):
            box("fl_x%d_%d" % (s, int(y*100)), fl, t, OH - 2*fl, loc=(s*(W/2 - fl/2), y, zc), m=G)
        box("fl_top_%d" % int(y*100), W, t, fl, loc=(0, y, H/2 + A - fl/2), m=G)
        box("fl_bot_%d" % int(y*100), W, t, fl, loc=(0, y, -H/2 + fl/2), m=G)
    box("hat_floor", W, dp - 2*fl, t, loc=(0, dp/2, H/2 + t/2), m=G)  # hat face closes the pack off from the opening
    box("hat_front", W - 2*fl, t, A - fl, loc=(0, t*1.5, H/2 + (A - fl)/2), m=G)
    P = F["pack"]
    for k in range(P["folds"]):
        z = H/2 + t + P["tube_d"]/2 + k*P["pitch"]
        y = dp/2 + (P["span"]/2 - P["tube_d"]/2) * (1 if k % 2 else -1)
        cyl("fold%d" % k, P["tube_d"]/2, W - 2*fl, loc=(0, y, z), rot=(0, math.radians(90), 0), m=G, verts=24)
    L = F["link"]
    box("link", L["w"], L["t"], L["h"], loc=(0, dp/2, H/2 - L["h"]/2), m=ST, bevel=0.01)
BUILD["firedamper"] = build_firedamper
def build_ductdoor():
    """Duct access door (Division 23), hinged: insulated double skin door panel toward the camera (-Y), flanged frame behind it,
    knock-over tabs through the duct opening (+Y), continuous hinge on the left edge, camlock(s) on the right."""
    A = D["ductdoor"]; G = M(A.get("mat", "galvanized")); ST = M("steel_zinc"); t = A["sheet_t"]
    fo, fi, fy0, fy1 = A["frame_out"], A["frame_in"], A["frame_y0"], A["frame_y1"]
    fr = box("frame_face", fo, t, fo, loc=(0, fy0 + t/2, 0), m=G)
    cut(fr, box("frame_face_open", fi, t*4, fi, loc=(0, fy0 + t/2, 0)))
    dep = fy1 - fy0
    for s in (1, -1):
        box("frame_x%d" % s, t, dep, fo, loc=(s*(fo/2 - t/2), fy0 + dep/2, 0), m=G)
        box("frame_z%d" % s, fo, dep, t, loc=(0, fy0 + dep/2, s*(fo/2 - t/2)), m=G)
    dw, dt = A["door"], A["door_t"]
    box("door", dw, dt, dw, loc=(0, dt/2, 0), m=G, bevel=A["door_edge"], seg=2)
    op = A["opening"]; T = A["tabs"]
    n = int(op / T["pitch"])
    for side in range(4):
        for k in range(n):
            u = -op/2 + T["pitch"]*(k + 0.5)
            x, z = (u, op/2) if side == 0 else (u, -op/2) if side == 1 else (op/2, u) if side == 2 else (-op/2, u)
            sx, sz = (T["w"], t) if side < 2 else (t, T["w"])
            box("tab%d_%d" % (side, k), sx, T["d"], sz, loc=(x, fy1 + T["d"]/2, z), m=G)
    H = A["hinge"]
    cyl("hinge", H["d"]/2, dw, loc=(-dw/2, H["y"], 0), m=ST, verts=16)
    C = A["camlock"]
    for i, z in enumerate(C["z"]):
        box("cam_body%d" % i, C["body_w"], C["body_d"], C["body_h"], loc=(dw/2, C["body_y"], z), m=ST, bevel=0.04)
        cyl("cam_knob%d" % i, C["knob_d"]/2, C["knob_t"], loc=(dw/2 - C["body_w"]*0.2, -C["knob_t"]/2 - 0.02, z), rot=(math.radians(90), 0, 0), m=ST, verts=32, bevel=0.02)
BUILD["ductdoor"] = build_ductdoor
def build_flexconn():
    """Fabric vibration isolating duct connector made up into a rectangular duct joint: sheet metal band, fabric band,
    sheet metal band along the duct axis (Y), seams where metal grips the fabric. Duct opening faces the camera (-Y)."""
    C = D["flexconn"]; MT = M(C.get("metal_mat", "galvanized")); FB = M(C.get("fabric_mat", "fabric_black"))
    w, h, t = C["duct_w"], C["duct_h"], C["sheet_t"]
    def band(name, y0, ln, m, th, bulge=0.0):
        for s in (1, -1):
            box(name + "_x%d" % s, th, ln, h + 2*th, loc=(s*(w/2 + th/2 + bulge), y0 + ln/2, 0), m=m, bevel=min(th, 0.02))
            box(name + "_z%d" % s, w + 2*th, ln, th, loc=(0, y0 + ln/2, s*(h/2 + th/2 + bulge)), m=m, bevel=min(th, 0.02))
    y = 0.0
    band("metal_a", y, C["metal"], MT, t); y += C["metal"]
    band("seam_a", y - C["seam_w"], C["seam_w"], MT, C["seam_t"])
    band("fabric", y, C["fabric"], FB, C["fabric_t"], C.get("fabric_bulge", 0.0)); y += C["fabric"]
    band("seam_b", y, C["seam_w"], MT, C["seam_t"])
    band("metal_b", y, C["metal"], MT, t)
BUILD["flexconn"] = build_flexconn
def build_strip():
    """Strip light: steel channel at the back, snap-on frosted lens toward the camera (-Y), end caps, length along Z."""
    S = D["strip"]
    PW = M("paint_white")
    DIF = M("acrylic_diffuser")
    L, w, h, lw, lh = S["len"], S["w"], S["h"], S["lens_w"], S["lens_h"]
    ch = h - lh
    box("channel", w, ch, L - 2*S["cap_t"], loc=(0, lh + ch/2, 0), m=PW, bevel=0.04, seg=2)
    box("lens", lw, lh + 0.1, L - 2*S["cap_t"], loc=(0, (lh + 0.1)/2, 0), m=DIF, bevel=S["lens_r"], seg=6)
    for s in (1, -1):
        box("cap%d" % s, S["cap_w"], h, S["cap_t"], loc=(0, h/2, s*(L/2 - S["cap_t"]/2)), m=PW, bevel=S["cap_r"], seg=4)
BUILD["strip"] = build_strip

def build_embug():
    """Two-head emergency battery unit: tapered cabinet (side profile extruded across, narrowing to the top), two pods with
    knuckles and round lamp heads facing the camera (-Y). Wall at the back (+Y), floor of the cabinet at z = 0."""
    E = D["embug"]
    WH = M("housing_white")
    LN = M("lens_clear")
    BZ = M("bezel_dark")
    me = bpy.data.meshes.new("cabinet")
    bm = bmesh.new()
    prof = E["profile"]
    zt = max(z for y, z in prof)
    def wx(z):
        return E["w_bottom"]/2 + (E["w_top"] - E["w_bottom"])/2 * z / zt
    lf = [bm.verts.new((-wx(z), y, z)) for y, z in prof]
    rt = [bm.verts.new((wx(z), y, z)) for y, z in prof]
    n = len(prof)
    bm.faces.new(lf[::-1])
    bm.faces.new(rt)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lf[i], lf[j], rt[j], rt[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    cab = link(bpy.data.objects.new("cabinet", me))
    cab.data.materials.append(WH)
    add_bevel(cab, 0.05, 3)
    for p in cab.data.polygons:
        p.use_smooth = False
    r90x = (math.radians(90), 0, 0)
    for k, hx in enumerate(E["head_x"]):
        P = E["pod"]
        box("podbase%d" % k, P["base_w"], P["base_d"], P["base_h"], loc=(hx, P["y"], zt + P["base_h"]/2), m=WH, bevel=0.03)
        box("collar%d" % k, P["collar_w"], P["collar_d"], P["collar_h"], loc=(hx, P["y"], zt + P["collar_h"]/2), m=WH, bevel=0.04)
        K = E["knuckle"]
        cyl("knuckle%d" % k, K["d"]/2, K["w"], loc=(hx, K["y"], K["z"]), rot=(0, math.radians(90), 0), m=WH, bevel=0.06)
        box("neck%d" % k, K["w"], 0.5, K["z"] - zt - P["collar_h"] + 0.1, loc=(hx, K["y"], (K["z"] + zt + P["collar_h"])/2), m=WH, bevel=0.04)
        H = E["head"]
        hm = bpy.data.meshes.new("head%d" % k)
        hb = bmesh.new()
        bmesh.ops.create_cone(hb, cap_ends=True, segments=64, radius1=H["d_front"]/2, radius2=H["d_back"]/2, depth=H["depth"])
        hb.to_mesh(hm)
        hb.free()
        hd = link(bpy.data.objects.new("head%d" % k, hm))
        hd.location = (hx, H["y_front"] + H["depth"]/2, H["z"])
        hd.rotation_euler = (math.radians(-90), 0, 0)
        hd.data.materials.append(WH)
        add_bevel(hd, 0.04, 2)
        smooth(hd)
        cyl("bezel%d" % k, H["d_front"]/2, H["bezel_t"], loc=(hx, H["y_front"] - H["bezel_t"]/2 + 0.01, H["z"]), rot=r90x, m=BZ, verts=64, bevel=0.03)
        cyl("lens%d" % k, H["d_lens"]/2, H["bezel_t"] + 0.02, loc=(hx, H["y_front"] - H["bezel_t"]/2 + 0.005, H["z"]), rot=r90x, m=LN, verts=64)
BUILD["embug"] = build_embug

BUILD["drain"] = build_drain
BUILD["ballvalve"] = build_ballvalve
BUILD["tank"] = build_tank

# ---------------------------------------------------------------- Division 10 builders (grab bar, wall cabinets, mirror)
def mesh_from_curve(cu_ob, m):
    """Bake a bevelled curve into a mesh object so framing and booleans see it."""
    bpy.context.view_layer.update()
    ev = cu_ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = bpy.data.meshes.new_from_object(ev)
    ob = link(bpy.data.objects.new(cu_ob.name + "_m", me))
    ob.matrix_world = cu_ob.matrix_world.copy()
    bpy.data.objects.remove(cu_ob)
    if m: ob.data.materials.clear(); ob.data.materials.append(m)
    smooth(ob); return ob

def build_grabbar():
    """Straight grab bar on the wall (y = 0), bar toward the camera (-Y), length along X. Return stubs bend into
    the bar with a centreline radius bend_r. Snap flange covers are frustums against the wall."""
    G = D["bar"]; SS = M(G.get("mat", "stainless_satin"))
    L, od, R = G["L"], G["od"], G["bend_r"]
    yb = -(G["clearance"] + od/2)
    pts = [(-L/2, 0.0)]
    n = 16
    for i in range(n + 1):  # left bend, centre (-L/2 + R, yb + R)
        a = math.pi - (math.pi/2) * i / n
        pts.append((-L/2 + R + R*math.cos(a), yb + R - R*math.sin(a)))
    for i in range(n + 1):  # right bend, centre (L/2 - R, yb + R)
        a = 3*math.pi/2 + (math.pi/2) * i / n
        pts.append((L/2 - R + R*math.cos(a), yb + R + R*math.sin(a)))
    pts.append((L/2, 0.0))
    cu = bpy.data.curves.new("bar", "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = od/2; cu.bevel_resolution = 10; cu.use_fill_caps = True
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for p, (x, y) in zip(sp.points, pts): p.co = (x, y, 0.0, 1.0)
    mesh_from_curve(link(bpy.data.objects.new("bar", cu)), SS)
    r90 = (math.radians(90), 0, 0)
    for k, x in enumerate((-L/2, L/2)):
        me = bpy.data.meshes.new("cover%d" % k); bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=72, radius1=G["cover_d"]/2, radius2=G["cover_front_d"]/2,
                              depth=G["cover_depth"])
        bm.to_mesh(me); bm.free()
        cv = link(bpy.data.objects.new("cover%d" % k, me)); cv.location = (x, -G["cover_depth"]/2, 0); cv.rotation_euler = r90
        cv.data.materials.append(SS); add_bevel(cv, G.get("cover_edge", 0.04), 4); smooth(cv)

def build_wallcab():
    """Surface-mounted sheet-metal cabinet drawn from its side profile (dims.cab.profile: points as
    [back from front, down from top]), wall at y = 0, front toward the camera (-Y). Door seam, lock,
    side refill slots and a dispensing slot on the sloped tray come from dims.cab."""
    C = D["cab"]; SS = M(C.get("mat", "stainless_satin")); DK = M("contact_shadow")
    w, h, d = C["w"], C["h"], C["d"]
    yz = [(-(d - b), -z) for b, z in C["profile"]]
    me = bpy.data.meshes.new("cab"); bm = bmesh.new()
    lf = [bm.verts.new((-w/2, y, z)) for y, z in yz]
    rt = [bm.verts.new((w/2, y, z)) for y, z in yz]
    nn = len(yz); bm.faces.new(lf); bm.faces.new(rt[::-1])
    for i in range(nn):
        j = (i + 1) % nn; bm.faces.new((lf[i], lf[j], rt[j], rt[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    cb = link(bpy.data.objects.new("cab", me)); cb.data.materials.append(SS)
    add_bevel(cb, C.get("edge_r", 0.06), 3); smooth(cb)
    g = C["seam_gap"]; ys = -d + C["door_return"]
    cut(cb, box("seam", w + 1, g, C["door_h"]*2, loc=(0, ys, 0)))           # door seam on the sides and top
    cut(cb, box("seam_b", w + 1, C["door_return"] + 0.2, g, loc=(0, -d + C["door_return"]/2 - 0.1, -C["door_h"])))
    LK = C["lock"]
    cyl("lock", LK["d"]/2, LK["proud"], loc=(LK["x"], -d - LK["proud"]/2 + 0.01, -LK["z"]), rot=(math.radians(90), 0, 0),
        m=SS, verts=48, bevel=0.03)
    box("keyway", LK["key_w"], 0.02, LK["key_h"], loc=(LK["x"], -d - LK["proud"] + 0.005, -LK["z"]), m=DK)
    for i, (yb_, z0, z1) in enumerate(C["side_slots"]):
        for s in (-1, 1):
            cut(cb, box("ss%d%d" % (i, s), 0.2, C["side_slot_w"], z1 - z0, loc=(s*w/2, -(d - yb_), -(z0 + z1)/2)))
    T = C.get("tray_slot")
    if T:  # slot on the sloped tray face, between profile points T["p0"] and T["p1"]
        (b0, z0), (b1, z1) = C["profile"][T["p0"]], C["profile"][T["p1"]]
        ang = math.atan2(z1 - z0, b1 - b0)
        cx, cz = -(d - (b0 + b1)/2), -(z0 + z1)/2
        sl = box("tray_slot", T["len"], 0.3, T["w"], loc=(0, cx, cz))
        sl.rotation_euler = (-ang, 0, 0)
        cut(cb, sl)

def build_soapdisp():
    """Wall soap dispenser: rounded-rectangle back flange and drawn body, refill window and push button."""
    S = D["disp"]; SS = M(S.get("mat", "stainless_satin")); BK = M("button_black"); WN = M("window_acrylic")
    w, h, d, r, fd = S["w"], S["h"], S["d"], S["corner_r"], S["flange_d"]
    fl = prism("flange", rrect(w, h, r), fd, loc=(0, -fd/2, 0), m=SS, bevel=0.03)
    bd = d - fd; hi = h - S["inset_top"] - S["inset_bot"]
    prism("body", rrect(w - 2*S["inset_side"], hi, r), bd, loc=(0, -fd - bd/2, (S["inset_bot"] - S["inset_top"])/2),
          m=SS, bevel=S["front_edge_r"])
    zt = h/2
    W = S["window"]
    cyl("window", W["d"]/2, W["proud"] + 0.05, loc=(0, -d - W["proud"]/2 + 0.025, zt - W["z"]), rot=(math.radians(90), 0, 0),
        m=WN, verts=64, bevel=0.02)
    B = S["button"]
    box("button", B["w"], B["proud"], B["h"], loc=(0, -d - B["proud"]/2, zt - B["z_top"] - B["h"]/2), m=BK, bevel=0.06)
    P = S["spout"]
    cyl("spout", P["d"]/2, P["len"], loc=(0, -d - B["proud"]/2, zt - B["z_top"] - B["h"] - P["len"]/2 + 0.02), m=BK, verts=24)

def build_mirror():
    """Channel-frame mirror: polished frame ring, glass inside, held off the wall (y = 0) by the hanger."""
    F = D["mirror"]; FR = M("stainless_polished"); GL = M("mirror_glass")
    w, h, fw, fd, so = F["w"], F["h"], F["face_w"], F["frame_d"], F["standoff"]
    fr = box("frame", w, fd, h, loc=(0, -so + fd/2, 0), m=FR, bevel=F.get("edge_r", 0.03), seg=3)
    cut(fr, box("frame_open", w - 2*fw, fd*3, h - 2*fw, loc=(0, -so, 0)))
    cut(fr, box("frame_back", w - 2*F["lip"], fd - F["sheet"], h - 2*F["lip"], loc=(0, -so + F["sheet"] + (fd - F["sheet"])/2 + 0.001, 0)))
    box("glass", w - 2*F["lip"] - 0.02, F["glass_t"], h - 2*F["lip"] - 0.02, loc=(0, -so + F["sheet"] + F["glass_t"]/2, 0), m=GL)

BUILD["grabbar"] = build_grabbar
BUILD["wallcab"] = build_wallcab
BUILD["soapdisp"] = build_soapdisp
BUILD["mirror"] = build_mirror

def build_decora():
    """Decora style device in a decora plate: rectangular face proud of the strap, with any mix of NEMA 5-15R slot sets
    and rectangular ports (USB etc.), each backed by a dark cavity."""
    P, S, F, B = D["plate"], D["strap"], D["face"], D["body"]
    W = M("nylon_white")
    ST = M("steel_zinc")
    DK = M("contact_shadow")
    o = P["opening"]
    wallplate(P, [P["screw_spacing"]/2, -P["screw_spacing"]/2], [{"x": 0, "z": 0, "outline": rrect(o["w"], o["h"], o["r"])}], W, W)
    strap(S, ST)
    box("body", B["w"], B["depth"], B["h"], loc=(0, S["t"] + B["depth"]/2, 0), m=W, bevel=0.06)
    dep = F["proud"] + 0.3
    f = prism("face", rrect(F["w"], F["h"], F["r"]), dep, loc=(0, -F["proud"] + dep/2, 0), m=W, bevel=0.02)
    for i, c in enumerate(F["features"]):
        if c["type"] == "nema515":
            for k in nema515("n%d_" % i, c.get("dx", 0), c["dz"], ground_up=c["ground_up"], depth=0.36):
                k.location.y = -F["proud"]
                cut(f, k)
            box("cav%d" % i, F["w"]*0.7, 0.02, c["cav_h"], loc=(c.get("dx", 0), -F["proud"] + 0.15, c["dz"] + c["cav_dz"]), m=DK)
        else:
            cut(f, box("port%d" % i, c["w"], 0.36, c["h"], loc=(c["dx"], -F["proud"], c["dz"])))
            box("pcav%d" % i, c["w"], 0.02, c["h"], loc=(c["dx"], -F["proud"] + c["cav_y"], c["dz"]), m=DK)
            if c.get("tongue"):
                tw, th = c["tongue"]
                box("tongue%d" % i, tw, c["cav_y"] - 0.02, th, loc=(c["dx"] + c.get("tongue_dx", 0), -F["proud"] + c["cav_y"]/2 + 0.02, c["dz"]), m=W)
BUILD["decora"] = build_decora


def build_fecab():
    """Recessed fire extinguisher cabinet: tub behind the wall line (y = 0), flat trim on the wall, flush glazed door
    with a pull handle, continuous hinge on the right. The tub shows round the trim as in the maker's isometric."""
    C = D["fecab"]; PW = M("powder_white"); TW = M("paint_white"); ZN = M("steel_zinc"); AC = M("glazing_acrylic")
    tw, th, tp = C["trim_w"], C["trim_h"], C["trim_proj"]
    ow, oh, od, tt = C["tub_w"], C["tub_h"], C["tub_d"], C["tub_t"]
    tr = box("trim", tw, tp, th, loc=(0, -tp/2, 0), m=PW, bevel=0.02, seg=2)
    cut(tr, box("trim_open", ow, tp*4, oh, loc=(0, -tp/2, 0)))
    tb = box("tub", ow + 2*tt, od + tt, oh + 2*tt, loc=(0, (od + tt)/2, 0), m=TW, bevel=0.02, seg=2)
    cut(tb, box("tub_in", ow, od*2, oh, loc=(0, 0, 0)))
    dw, dh, dd, dr = C["door_w"], C["door_h"], C["door_d"], C["door_rail"]
    yf = -tp
    dr_ = box("door", dw, dd, dh, loc=(0, yf + dd/2, 0), m=PW, bevel=0.03, seg=2)
    cut(dr_, box("door_open", dw - 2*dr, dd*4, dh - 2*dr, loc=(0, yf, 0)))
    cut(dr_, box("door_back", dw - 2*C["door_sheet"], dd, dh - 2*C["door_sheet"], loc=(0, yf + C["door_sheet"] + dd/2, 0)))
    gw, gh = C["glaze_w"], C["glaze_h"]
    box("glazing", gw, C["glaze_t"], gh, loc=(0, yf + C["door_sheet"] + C["glaze_t"]/2 + 0.005, 0), m=AC)
    H = C["handle"]
    hx = -dw/2 + H["x_from_left"]; hz = -oh/2 + H["z_from_tub_bottom"]
    box("pull", H["w"], H["bar_t"], H["len"], loc=(hx, yf - H["proj"] + H["bar_t"]/2, hz), m=ZN, bevel=H["w"]*0.45, seg=4)
    for k, s in enumerate((-1, 1)):
        cyl("post%d" % k, H["post_d"]/2, H["proj"], loc=(hx, yf - H["proj"]/2, hz + s*(H["len"]/2 - H["post_d"])),
            rot=(math.radians(90), 0, 0), m=ZN, verts=24)
    cyl("hinge", C["hinge_d"]/2, dh, loc=(dw/2 + C["hinge_d"]/2 - 0.02, yf + C["hinge_d"]/2, 0), m=PW, verts=24)

BUILD["fecab"] = build_fecab

def build_coax():
    """QuickPort style plate with F-type feedthrough modules: module face in the opening, threaded barrel toward the camera."""
    P, J = D["plate"], D["fmod"]
    PL = M("nylon_white")
    JW = M(J.get("mat", "nylon_white"))
    NI = M("nickel")
    DK = M("contact_shadow")
    w, h, t, fw, fh = P["w"], P["h"], P["t"], P["face_w"], P["face_h"]
    me = bpy.data.meshes.new("plate")
    bm = bmesh.new()
    bk = [bm.verts.new((sx*w/2, 0, sz*h/2)) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    fr = [bm.verts.new((sx*fw/2, -t, sz*fh/2)) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    bm.faces.new(bk)
    bm.faces.new(fr[::-1])
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((bk[i], fr[i], fr[j], bk[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    pl = link(bpy.data.objects.new("plate", me))
    pl.data.materials.append(PL)
    add_bevel(pl, P["edge_r"], 3)
    smooth(pl)
    cut(pl, box("plate_back", w - 2*P["shell"], t, h - 2*P["shell"], loc=(0, -t/2 + P["shell"], 0)))
    for i, (x, z) in enumerate(P["ports"]):
        cut(pl, box("open%d" % i, P["open_w"], t*4, P["open_h"], loc=(x, -t/2, z)))
    for i, z in enumerate(P["holes_z"]):
        cut(pl, cyl("hole%d" % i, P["screw_hole"]/2, t*4, loc=(0, -t/2, z), rot=(math.radians(90), 0, 0)))
        screw("pscrew%d" % i, (0, -t - P["screw_head_h"]/2 + 0.012, z), P["screw_head"], P["screw_head_h"], PL)
    yf = -t + J["recess"]
    r90 = (math.radians(90), 0, 0)
    for n, (x, z) in enumerate(P["ports"]):
        box("fmod%d" % n, J["w"], J["depth"], J["h"], loc=(x, yf + J["depth"]/2, z), m=JW, bevel=0.015, seg=2)
        bl = J["barrel_len"]
        br = cyl("barrel%d" % n, J["barrel_d"]/2, bl, loc=(x, yf - bl/2, z), rot=r90, m=NI, verts=48, bevel=0.01)
        cut(br, cyl("bore%d" % n, J["bore_d"]/2, 0.5, loc=(x, yf - bl, z), rot=r90))
        cyl("insul%d" % n, J["bore_d"]/2, 0.01, loc=(x, yf - bl + J["insul_depth"], z), rot=r90, m=JW, verts=32)
        cyl("pin%d" % n, J["pin_d"]/2, 0.012, loc=(x, yf - bl + J["insul_depth"] - 0.006, z), rot=r90, m=DK, verts=24)
BUILD["coax"] = build_coax


def build_accessdoor():
    """Flush access door: flange on the wall face (y = 0), frame sleeve inside the wall, door with rounded corners
    flush with the flange face, concealed hinge, slotted cam latch screw."""
    A = D["access"]; PW = M(A.get("mat", "paint_white"))
    c, e, dw, ft, fd = A["flange"], A["frame"], A["door"], A["flange_t"], A["frame_d"]
    fl = box("flange", c, ft, c, loc=(0, -ft/2, 0), m=PW, bevel=0.015, seg=2)
    cut(fl, prism("flange_open", rrect(dw + 2*A["gap"], dw + 2*A["gap"], A["door_r"] + A["gap"]), ft*4, loc=(0, -ft/2, 0)))
    fr = box("frame", e, fd, e, loc=(0, fd/2, 0), m=PW)
    cut(fr, box("frame_in", e - 2*A["frame_t"], fd*3, e - 2*A["frame_t"], loc=(0, fd/2, 0)))
    prism("door", rrect(dw, dw, A["door_r"]), A["door_t"], loc=(0, -ft + A["door_t"]/2, 0), m=PW, bevel=0.012)
    L = A["latch"]
    screw("latch", (dw/2 - L["from_edge"], -ft - L["head_h"]/2 + 0.01, 0), L["d"], L["head_h"], PW)

BUILD["accessdoor"] = build_accessdoor

def lathe(name, prof, m, n=96):
    """Revolve a closed (r, h) outline about the Y axis, h along +Y, so the h = 0 face looks toward the camera (-Y)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rings = []
    for k in range(n):
        a = 2*math.pi*k/n
        rings.append([bm.verts.new((r*math.cos(a), hh, r*math.sin(a))) for r, hh in prof])
    np_ = len(prof)
    for k in range(n):
        A, B_ = rings[k], rings[(k + 1) % n]
        for i in range(np_):
            j = (i + 1) % np_
            bm.faces.new((A[i], A[j], B_[j], B_[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    ob.data.materials.append(m)
    smooth(ob)
    return ob

def build_highbay():
    """Round LED high bay hanging lens-down: lens toward the camera (-Y), heat sink disc, driver housing and eye bolt behind."""
    H = D["highbay"]
    PW = M("paint_white")
    DIF = M("acrylic_diffuser")
    ST = M("steel_zinc")
    for nm in ("disc", "fins", "bezel", "housing"):
        lathe(nm, H[nm], PW)
    L = H["lens"]
    lathe("lens", [[0, L["h0"]], [L["r"], L["h0"]], [L["r"], L["h1"]], [0, L["h1"]]], DIF)
    E = H["eyebolt"]
    cyl("eb_stem", E["stem_d"]/2, E["stem_h"], loc=(0, E["base"] + E["stem_h"]/2, 0), rot=(math.radians(90), 0, 0), m=ST, verts=32)
    me = bpy.data.meshes.new("eye")
    bm = bmesh.new()
    nu, nv = 48, 16
    vs = [[bm.verts.new(((E["eye_r"] + E["wire_r"]*math.cos(2*math.pi*j/nv))*math.cos(2*math.pi*i/nu), (E["eye_r"] + E["wire_r"]*math.cos(2*math.pi*j/nv))*math.sin(2*math.pi*i/nu), E["wire_r"]*math.sin(2*math.pi*j/nv))) for j in range(nv)] for i in range(nu)]
    for i in range(nu):
        for j in range(nv):
            bm.faces.new((vs[i][j], vs[(i + 1) % nu][j], vs[(i + 1) % nu][(j + 1) % nv], vs[i][(j + 1) % nv]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    tor = link(bpy.data.objects.new("eye", me))
    tor.location = (0, E["top"] - E["eye_r"] - E["wire_r"], 0)
    tor.data.materials.append(ST)
    smooth(tor)
BUILD["highbay"] = build_highbay


def build_closer():
    """Surface door closer, hinge (pull) side mount, door closed: body and cover on the door face (y = 0, door top at
    z = 0), regular arm folded along the top of the body to the shoe on the frame above."""
    K = D["closer"]; CV = M(K.get("mat", "closer_alum")); AR = M("arm_black")
    L, H, P = K["len"], K["h"], K["proj"]
    bt = -K["top_drop"]
    box("body", L, P, H, loc=(0, -P/2, bt - H/2), m=CV, bevel=K["corner_r"], seg=6)
    S = K["shoe"]
    sx = -L/2 + S["x_from_body_left"]
    box("shoe", S["w"], S["proj"], S["top"] - S["bot"], loc=(sx, -S["proj"]/2, (S["top"] + S["bot"])/2), m=AR, bevel=0.08, seg=3)
    A = K["arm"]
    px = -L/2 + A["pivot_x"]; az = bt + A["z_above_body"]; ay0, ay1 = -P/2, -S["proj"]/2
    cyl("spindle", A["spindle_d"]/2, A["z_above_body"] + 0.05, loc=(px, ay0, bt + A["z_above_body"]/2), m=AR, verts=32)
    dx, dy = sx - px, ay1 - ay0
    ln = math.hypot(dx, dy)
    ab = box("arm", ln, A["w"], A["t"], loc=(px + dx/2, ay0 + dy/2, az), m=AR, bevel=0.05, seg=3)
    ab.rotation_euler = (0, 0, math.atan2(dy, dx))
    cyl("hub", A["w"]*0.6, A["t"] + 0.1, loc=(sx, ay1, az), m=AR, verts=32)
    cyl("hub_s", A["w"]*0.6, A["t"] + 0.1, loc=(px, ay0, az), m=AR, verts=32)

BUILD["closer"] = build_closer

def build_profbox():
    """Housing drawn from its side profile (y from the front face 0 to the wall, z up) extruded across the width,
    wall at the back (+Y), front face toward the camera."""
    B = D["profbox"]
    MT = M(B["mat"])
    me = bpy.data.meshes.new("housing")
    bm = bmesh.new()
    prof = B["profile"]
    lf = [bm.verts.new((-B["w"]/2, y, z)) for y, z in prof]
    rt = [bm.verts.new((B["w"]/2, y, z)) for y, z in prof]
    n = len(prof)
    bm.faces.new(lf[::-1])
    bm.faces.new(rt)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lf[i], lf[j], rt[j], rt[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new("housing", me))
    ob.data.materials.append(MT)
    add_bevel(ob, B.get("bevel", 0.05), 3)
    for p in ob.data.polygons:
        p.use_smooth = False
    for i, (x, y, z, s) in enumerate(B.get("tabs", [])):
        box("tab%d" % i, s, 0.04, s, loc=(x, y - 0.02, z), m=MT, bevel=0.03)
BUILD["profbox"] = build_profbox


def build_estrike():
    """Electric strike seen on the jamb face (y = 0): C-shaped faceplate with two screw holes, recessed keeper in
    the opening, body and keeper drum behind the jamb face. X runs across the jamb (door thickness), Z up."""
    S = D["strike"]; SS = M(S.get("mat", "stainless_satin")); DK = M("contact_shadow"); ST = M("steel_zinc")
    fw, fh, ft = S["fp_w"], S["fp_h"], S["fp_t"]
    x0 = -fw/2
    fp = prism("faceplate", rrect(fw, fh, S["fp_r"]), ft, loc=(0, -ft/2, 0), m=SS, bevel=0.01)
    O = S["opening"]
    ow = fw - O["x_from_left"]
    cut(fp, box("fp_open", ow + 0.2, ft*4, O["h"], loc=(x0 + O["x_from_left"] + (ow + 0.2)/2, -ft/2, 0)))
    for k, s in enumerate((-1, 1)):
        hx, hz = x0 + S["hole_x_from_left"], s*S["hole_pitch"]/2
        cut(fp, cyl("fph%d" % k, S["hole_d"]/2, ft*4, loc=(hx, -ft/2, hz), rot=(math.radians(90), 0, 0)))
        screw("fps%d" % k, (hx, -ft + 0.03, hz), S["screw_head"], 0.06, ST, slot="cross")
    bd = S["depth"] - ft
    bw = S["body_w"]
    box("body", bw, bd, S["body_h"], loc=(x0 + bw/2, bd/2, 0), m=SS, bevel=0.02)
    K = S["keeper"]
    kx0 = x0 + O["x_from_left"]
    ky0 = -ft + K["recess"]; kd = 0.3 - ky0
    box("keeper", K["w"], kd, O["h"] - 0.06, loc=(kx0 + K["w"]/2 + 0.02, ky0 + kd/2, 0), m=SS, bevel=0.03)
    lw = ow - K["w"] - 0.06
    box("keeper_side", lw, kd, O["h"] - 0.02, loc=(kx0 + K["w"] + 0.04 + lw/2, ky0 + 0.03 + kd/2, 0), m=SS, bevel=0.01)
    D2 = S["drum"]
    cyl("drum", D2["r"], S["body_h"], loc=(x0 + D2["x_from_left"], ft + D2["y_behind_fp"], 0), m=SS, verts=64, bevel=0.02)

BUILD["estrike"] = build_estrike


def build_fridge():
    """Top-freezer refrigerator: cabinet against the wall (+Y), two doors on the front (-Y), toe grille, hinge cap."""
    F = D["fridge"]; W = M(F.get("mat", "fridge_white")); DK = M("grille_dark")
    w, h, cd, dd = F["w"], F["h"], F["cab_d"], F["door_d"]
    box("cabinet", w, cd, h, loc=(0, cd/2, h/2), m=W, bevel=0.15, seg=3)
    g = F["gap"]; zt = h
    fz = F["freezer_h"]; ff = F["fresh_h"]; tg = F["toe_h"]
    box("freezer_door", w - 2*F["side_inset"], dd, fz - g/2, loc=(0, -dd/2, zt - (fz - g/2)/2), m=W, bevel=F["door_r"], seg=6)
    box("fresh_door", w - 2*F["side_inset"], dd, ff - g/2, loc=(0, -dd/2, tg + (ff - g/2)/2), m=W, bevel=F["door_r"], seg=6)
    box("toe_grille", w - 2*F["side_inset"] - 1.0, 0.4, tg - 0.3, loc=(0, -0.2 + 0.5, (tg - 0.3)/2 + 0.15), m=DK, bevel=0.1)
    H = F["hinge_cap"]
    box("hinge_cap", H["w"], H["d"], H["h"] + 0.2, loc=(w/2 - H["w"]/2 - 0.3, -dd + H["d"]/2 + 0.2, h + H["h"]/2 - 0.1), m=W, bevel=0.25, seg=4)

BUILD["fridge"] = build_fridge


def build_range():
    """Freestanding range: body against the wall (+Y), front toward the camera (-Y), glass cooktop, rear backguard
    with display, front control strip with knobs, oven door with bar handle, storage drawer, toe kick. z = 0 at the floor."""
    R = D["range"]; SS = M(R.get("mat", "stainless_satin")); GL = M("cooktop_glass"); BK = M("knob_black")
    DK = M("contact_shadow")
    w, d, zc = R["w"], R["d"], R["cooktop_z"]
    box("body", w, d, zc - R["glass_t"], loc=(0, d/2, (zc - R["glass_t"])/2), m=SS, bevel=0.08)
    box("cooktop", w - 0.2, d - R["bg_d"], R["glass_t"], loc=(0, (d - R["bg_d"])/2 + 0.1, zc - R["glass_t"]/2), m=GL, bevel=0.05)
    bh = R["top_z"] - zc
    box("backguard", w, R["bg_d"], bh, loc=(0, d - R["bg_d"]/2, zc + bh/2), m=SS, bevel=0.1)
    X = R["display"]
    box("display", X["x1"] - X["x0"], 0.05, X["z1"] - X["z0"], loc=(-w/2 + (X["x0"] + X["x1"])/2, d - R["bg_d"] - 0.02, (X["z0"] + X["z1"])/2), m=GL)
    for i, (z0, z1, inset) in enumerate((R["strip"], R["door"], R["drawer"])):
        box("front%d" % i, w - 2*R["side_inset"], inset, z1 - z0 - R["gap"], loc=(0, -inset/2, (z0 + z1)/2), m=SS, bevel=0.06)
    for i, x in enumerate(R["knob_x"]):
        K = R["knob"]
        cyl("knob%d" % i, K["d"]/2, K["proj"], loc=(-w/2 + x, -R["strip"][2] - K["proj"]/2, R["knob_z"]), rot=(math.radians(90), 0, 0), m=BK, verts=48, bevel=0.06)
    H = R["handle"]
    hy = -R["door"][2] - H["proj"] + H["d"]/2
    cyl("handle", H["d"]/2, w - 2*H["inset"], loc=(0, hy, H["z"]), rot=(0, math.radians(90), 0), m=SS, verts=32)
    for i, s in enumerate((-1, 1)):
        cyl("hpost%d" % i, 0.25, H["proj"], loc=(s*(w/2 - H["inset"] - 1.0), -R["door"][2] - H["proj"]/2, H["z"]), rot=(math.radians(90), 0, 0), m=SS, verts=24)
    box("toe_kick", w - 2*R["side_inset"] - 0.5, 0.3, R["drawer"][0] - 0.1, loc=(0, 0.6, R["drawer"][0]/2), m=DK)

BUILD["range"] = build_range


def build_dishw():
    """Built-in dishwasher seen as a freestanding unit: tub body behind (+Y), door and console on the front (-Y),
    pocket handle in the console, recessed toe panel, corner feet. z = 0 at the floor."""
    W = D["dishw"]; FN = M(W.get("mat", "stainless_satin")); BD = M("tub_body"); DK = M("contact_shadow")
    w, d, h, dt = W["w"], W["d"], W["h"], W["door_t"]
    zf, zt = W["feet_h"], W["toe_top"]
    box("tub", w - 0.2, d - dt, h - zf, loc=(0, (d - dt)/2, zf + (h - zf)/2), m=BD, bevel=0.15)
    dz0, dz1 = zt, h - W["console_h"]
    door = box("door", w, dt, dz1 - dz0, loc=(0, -dt/2, (dz0 + dz1)/2), m=FN, bevel=0.08)
    con = box("console", w, dt, W["console_h"] - W["gap"], loc=(0, -dt/2, h - (W["console_h"] - W["gap"])/2), m=FN, bevel=0.08)
    P = W["pocket"]
    cut(con, box("pocket", P["w"], dt*0.8, P["h"], loc=(0, -dt, h - P["top"] - P["h"]/2)))
    box("pocket_back", P["w"], 0.02, P["h"], loc=(0, -dt*0.55, h - P["top"] - P["h"]/2), m=DK)
    box("toe", w - 0.4, 0.2, zt - zf - W["gap"], loc=(0, W["toe_recess"], zf + (zt - zf)/2), m=FN, bevel=0.03)
    for i, (sx, sy) in enumerate(((-1, 0), (1, 0), (-1, 1), (1, 1))):
        cyl("foot%d" % i, 0.4, zf, loc=(sx*(w/2 - 0.8), W["toe_recess"] + 0.6 + sy*(d - dt - 3.0), zf/2), m=DK, verts=24)

BUILD["dishw"] = build_dishw


def build_fwasher():
    """Front-load washer: cabinet against the wall (+Y), front toward the camera (-Y), console with dispenser drawer
    and cycle knob, door bezel, round door with a tinted window. z = 0 at the floor."""
    F = D["fwasher"]; WH = M(F.get("mat", "cabinet_white")); GR = M("trim_grey"); GL = M("window_tint"); DK = M("contact_shadow")
    w, h, cd = F["w"], F["h"], F["cab_d"]
    box("cabinet", w, cd, h, loc=(0, cd/2, h/2), m=WH, bevel=0.35, seg=4)
    r90 = (math.radians(90), 0, 0)
    C = F["console_h"]
    box("console_seam", w - 0.4, 0.04, 0.06, loc=(0, -0.01, h - C), m=DK)
    Dr = F["drawer"]
    dw = Dr["x1"] - Dr["x0"]; dh = Dr["z1"] - Dr["z0"]
    box("drawer", dw, 0.3, dh, loc=(-w/2 + (Dr["x0"] + Dr["x1"])/2, -0.12, h - (Dr["z0"] + Dr["z1"])/2), m=WH, bevel=0.12, seg=3)
    K = F["knob"]
    cyl("knob", K["d"]/2, K["proj"], loc=(-w/2 + K["x"], -K["proj"]/2, h - K["z"]), rot=r90, m=GR, verts=64, bevel=0.1)
    Dd = F["door"]
    cx, cz = -w/2 + Dd["x"], h - Dd["z"]
    cyl("bezel", Dd["bezel_d"]/2, 0.2, loc=(cx, -0.08, cz), rot=r90, m=GR, verts=96, bevel=0.05)
    dr = cyl("door", Dd["d"]/2, Dd["proj"], loc=(cx, -0.15 - Dd["proj"]/2, cz), rot=r90, m=WH, verts=96, bevel=0.3)
    cut(dr, cyl("door_win_cut", Dd["window_d"]/2, Dd["proj"], loc=(cx, -0.15 - Dd["proj"] - 0.1, cz), rot=r90, verts=96))
    cyl("window", Dd["window_d"]/2 + 0.05, 0.25, loc=(cx, -0.15 - Dd["proj"] + 0.4, cz), rot=r90, m=GL, verts=96)

BUILD["fwasher"] = build_fwasher

t0 = time.time()
def build_avwall():
    """Wall notification appliance (horn strobe / strobe): rounded housing on the wall (y = 0) facing -Y,
    raised front panel with grille slots, strobe lens drawn from its side profile and extruded across its width."""
    A = D["av"]
    HM = M(A.get("mat", "abs_red"))
    LM = M(A.get("lens_mat", "lens_clear"))
    DK = M("contact_shadow")
    hd = A["housing_d"]
    hs = prism("housing", rrect(A["w"], A["h"], A["corner_r"], 10), hd, loc=(0, -hd/2, 0), m=HM, bevel=A["housing_edge"])
    P = A["panel"]
    pd = A["panel_front"] - hd + 0.05
    pn = prism("panel", rrect(P["w"], P["h"], P["corner_r"], 10), pd, loc=(0, -hd + 0.05 - pd/2, P["z"]), m=HM, bevel=P["edge"])
    G = A["grille"]
    for r in range(G["rows"]):
        for c in range(G["cols"]):
            x = -G["w"]/2 + G["w"]*(c + 0.5)/G["cols"]
            z = G["z_top"] - G["h"]*(r + 0.5)/G["rows"]
            cut(pn, box("slot%d_%d" % (r, c), G["slot_w"], 0.3, G["slot_h"], loc=(x, -A["panel_front"], z)))
    box("grille_dark", G["w"], 0.02, G["h"], loc=(0, -A["panel_front"] + 0.12, G["z_top"] - G["h"]/2), m=DK)
    L = A["lens"]
    me = bpy.data.meshes.new("lens"); bm = bmesh.new()
    lf = [bm.verts.new((-L["w"]/2, -d, z)) for d, z in L["profile"]]
    rt = [bm.verts.new((L["w"]/2, -d, z)) for d, z in L["profile"]]
    bm.faces.new(lf); bm.faces.new(rt[::-1])
    n = len(lf)
    for i in range(n):
        j = (i + 1) % n; bm.faces.new((lf[i], lf[j], rt[j], rt[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ln = link(bpy.data.objects.new("lens", me)); ln.data.materials.append(LM)
    add_bevel(ln, L["edge"], 3); smooth(ln)
    if A.get("screw"):
        S = A["screw"]
        screw("tabscrew", (0, -S["y"] - S["head_h"]/2, S["z"]), S["head"], S["head_h"], M("steel_zinc"), slot="cross")

BUILD["avwall"] = build_avwall

def build_sprpend():
    """Pendent glass-bulb sprinkler, axis along Y: thread above the ceiling (y > 0), frame, bulb and deflector
    hanging toward the camera (-Y). y = 0 is the escutcheon seating surface (ceiling line)."""
    S = D["spr"]
    BR = M(S.get("mat", "brass"))
    BG = M(S.get("bulb_mat", "bulb_glass"))
    r90 = (math.radians(90), 0, 0)
    def seg(name, r, d0, d1, m, verts=48, bevel=0.0):
        return cyl(name, r, d1 - d0, loc=(0, -(d0 + d1)/2, 0), rot=r90, m=m, verts=verts, bevel=bevel)
    T = S["thread"]
    seg("thread", T["r"], T["d0"], T["d1"], BR)
    B = S["body"]
    bd = seg("body", B["r"], B["d0"], B["d1"], BR, bevel=0.01)
    for sx in (1, -1):
        cut(bd, box("flat%d" % sx, 0.4, B["d1"] - B["d0"] + 0.2, 2.0, loc=(sx*(B["flat"] + 0.2), -(B["d0"] + B["d1"])/2, 0)))
    A = S["arm"]
    for sx in (1, -1):
        me = bpy.data.meshes.new("arm"); bm = bmesh.new()
        pts = [(sx*x, -d) for x, d in A["outer"]] + [(sx*(x - A["w"]), -d) for x, d in reversed(A["outer"])]
        lo = [bm.verts.new((x, y, -A["t"]/2)) for x, y in pts]
        hi = [bm.verts.new((x, y, A["t"]/2)) for x, y in pts]
        bm.faces.new(lo); bm.faces.new(hi[::-1])
        n = len(pts)
        for i in range(n):
            j = (i + 1) % n; bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me); bm.free()
        ob = link(bpy.data.objects.new("arm%d" % sx, me)); ob.data.materials.append(BR); add_bevel(ob, 0.015, 2); smooth(ob)
    K = S["boss"]
    seg("boss", K["r"], K["d0"], K["d1"], BR, bevel=0.02)
    C = S["button"]
    me = bpy.data.meshes.new("button"); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=C["r1"], radius2=C["r0"], depth=C["d1"] - C["d0"])
    bm.to_mesh(me); bm.free()
    bt = link(bpy.data.objects.new("button", me)); bt.data.materials.append(BR)
    bt.rotation_euler = (math.radians(-90), 0, 0); bt.location = (0, -(C["d0"] + C["d1"])/2, 0); smooth(bt)
    G = S["bulb"]
    seg("bulb", G["r"], G["d0"], G["d1"], BG, verts=32)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=G["end_r"], location=(0, -G["end_d"], 0), segments=24, ring_count=12)
    sp = bpy.context.active_object; sp.parent = ROOT; sp.data.materials.append(BG); smooth(sp)
    F = S["deflector"]
    seg("hub", F["hub_r"], K["d1"] - 0.01, F["d"], BR)
    df = seg("deflector", F["r"], F["d"], F["d"] + F["t"], BR, verts=96, bevel=0.005)
    for i in range(F["tines"]):
        a = 2*math.pi*(i + 0.5)/F["tines"]
        ln = F["r"] - F["slot_r0"] + 0.1
        rc = F["slot_r0"] + ln/2
        c = box("tslot%d" % i, F["slot_w"], 0.3, ln, loc=(rc*math.sin(a), -(F["d"] + F["t"]/2), rc*math.cos(a)))
        c.rotation_euler = (0, a, 0)
        cut(df, c)

BUILD["sprpend"] = build_sprpend

def build_d21busbar():
    """Wall grounding busbar: copper bar facing -Y on two insulators, each on a stainless offset wall bracket
    (feet on the wall at y = 0), button head screws through the bar into the insulators."""
    B = D["busbar"]
    CU = M(B.get("mat", "copper"))
    SS = M(B.get("bracket_mat", "stainless"))
    IN = M(B.get("ins_mat", "insulator"))
    r90 = (math.radians(90), 0, 0)
    yb = B["bar_back"]
    bar = box("bar", B["w"], B["t"], B["h"], loc=(0, -(yb + B["t"]/2), 0), m=CU, bevel=0.02, seg=2)
    for i, (x, z) in enumerate(B["holes_small"]):
        cut(bar, cyl("hs%d" % i, B["d_small"]/2, B["t"]*3, loc=(x, -(yb + B["t"]/2), z), rot=r90, verts=24))
    for i, (x, z) in enumerate(B["holes_large"]):
        cut(bar, cyl("hl%d" % i, B["d_large"]/2, B["t"]*3, loc=(x, -(yb + B["t"]/2), z), rot=r90, verts=24))
    K = B["bracket"]
    for n, x in enumerate(B["bracket_x"]):
        me = bpy.data.meshes.new("bkt%d" % n); bm = bmesh.new()
        prof = [(d, z) for d, z in K["profile"]]
        pts = prof + [(d + K["t"], z) for d, z in reversed(prof)]
        lo = [bm.verts.new((x - K["w"]/2, -d, z)) for d, z in pts]
        hi = [bm.verts.new((x + K["w"]/2, -d, z)) for d, z in pts]
        bm.faces.new(lo[::-1]); bm.faces.new(hi)
        nn = len(pts)
        for i in range(nn):
            j = (i + 1) % nn; bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me); bm.free()
        ob = link(bpy.data.objects.new("bkt%d" % n, me)); ob.data.materials.append(SS); add_bevel(ob, 0.01, 2); smooth(ob)
        for s, z in enumerate((K["hole_z"], -K["hole_z"])):
            screw("wscrew%d_%d" % (n, s), (x, -(K["t"] + 0.04), z), K["wall_screw_head"], 0.08, SS, slot="cross")
        d0 = K["raise"] + K["t"]
        cyl("ins%d" % n, B["ins_d"]/2, yb - d0, loc=(x, -(d0 + yb)/2, 0), rot=r90, m=IN, verts=48, bevel=0.06)
        h = cyl("bscrew%d" % n, B["screw_head"]/2, B["screw_head_h"], loc=(x, -(yb + B["t"] + B["screw_head_h"]/2), 0), rot=r90, m=SS, verts=40, bevel=B["screw_head_h"]*0.45)

BUILD["d21busbar"] = build_d21busbar


def d23b_extx(name, outline, length, x0=0.0, m=None, bevel=0.0, parent=None):
    """Extrude a closed outline drawn in YZ along X from x0 - length/2 to x0 + length/2 (Division 23b helper)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    a = [bm.verts.new((x0 - length/2, y, z)) for y, z in outline]
    b = [bm.verts.new((x0 + length/2, y, z)) for y, z in outline]
    n = len(outline)
    bm.faces.new(a[::-1])
    bm.faces.new(b)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me), parent)
    if m: ob.data.materials.append(m)
    if bevel > 0: add_bevel(ob, bevel, 2)
    smooth(ob)
    return ob

def d23b_thick(pts, t):
    """Closed outline of a strip of thickness t along an open (y, z) polyline (Division 23b helper)."""
    def nrm(i):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, len(pts) - 1)]
        dy, dz = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dy, dz) or 1.0
        return (-dz / L * t / 2, dy / L * t / 2)
    up = [(p[0] + nrm(i)[0], p[1] + nrm(i)[1]) for i, p in enumerate(pts)]
    dn = [(p[0] - nrm(i)[0], p[1] - nrm(i)[1]) for i, p in enumerate(pts)]
    return up + dn[::-1]

def build_d23b_bdd():
    """Gravity backdraft damper, vertical mount, channel frame: discharge face toward the camera (-Y), frame depth
    along +Y (upstream), blades hinged near the discharge face and hanging down, shown partly open toward the camera,
    each with a pivot tube, flat blade and a turned tip carrying the seal."""
    B = D["bdd"]
    AL = M(B.get("mat", "aluminum_mill"))
    SL = M(B.get("seal_mat", "pvc_seal"))
    W, H, dp, t, lip = B["w"], B["h"], B["depth"], B["frame_t"], B["lip"]
    for s in (1, -1):  # channel webs (outer perimeter) and lips on both faces
        box("web_x%d" % s, t, dp, H, loc=(s*(W/2 - t/2), dp/2, 0), m=AL)
        box("web_z%d" % s, W, dp, t, loc=(0, dp/2, s*(H/2 - t/2)), m=AL)
        for y in (t/2, dp - t/2):
            box("lip_x%d_%d" % (s, int(y*100)), lip, t, H, loc=(s*(W/2 - lip/2), y, 0), m=AL)
            box("lip_z%d_%d" % (s, int(y*100)), W, t, lip, loc=(0, y, s*(H/2 - lip/2)), m=AL)
    bl = B["blade"]
    a = math.radians(bl["open_deg"])
    hk = math.radians(bl["hook_deg"])
    py = bl["pivot_y"]
    L = bl["chord"]
    span = W - 2*t - 2*bl["end_gap"]
    dy, dz = -math.sin(a), -math.cos(a)                  # blade direction: down when closed, swung toward -Y
    hy, hz = -math.sin(a + hk), -math.cos(a + hk)        # tip turned further downstream
    for k in range(bl["n"]):
        zp = H/2 - lip - bl["first"] - k*bl["pitch"]
        tube = cyl("pivot%d" % k, bl["tube_d"]/2, span, loc=(0, py, zp), rot=(0, math.radians(90), 0), m=AL, verts=24)
        tip = (py + dy*L, zp + dz*L)
        pts = [(py, zp), tip, (tip[0] + hy*bl["hook"], tip[1] + hz*bl["hook"])]
        d23b_extx("blade%d" % k, d23b_thick(pts, bl["t"]), span, m=AL)
        sp = pts[-1]
        cyl("seal%d" % k, bl["seal_d"]/2, span, loc=(0, sp[0], sp[1]), rot=(0, math.radians(90), 0), m=SL, verts=16)
BUILD["d23b_bdd"] = build_d23b_bdd


def build_d23b_vav():
    """Single duct VAV terminal: rectangular casing along +Y with the round inlet collar toward the camera (-Y), a
    diamond multi-point flow sensor in the collar, slip and drive discharge end, controls enclosure on the +X side."""
    V = D["vav"]
    G = M(V.get("mat", "galvanized"))
    EN = M(V.get("enc_mat", "galvanized"))
    AL = M(V.get("sensor_mat", "aluminum_mill"))
    W, H, L, t = V["w"], V["h"], V["casing_len"], V["sheet_t"]
    cs = box("casing", W, L, H, loc=(0, L/2, 0), m=G, bevel=0.03, seg=2)
    ci = V["inlet"]
    r90 = (math.radians(90), 0, 0)
    cut(cs, cyl("casing_hole", ci["d"]/2 - t, ci["recess"]*2, loc=(0, 0, 0), rot=r90, verts=64))
    col = cyl("collar", ci["d"]/2, ci["len"], loc=(0, -ci["len"]/2, 0), rot=r90, m=G, verts=64)
    cut(col, cyl("collar_in", ci["d"]/2 - t, ci["len"]*3, loc=(0, -ci["len"]/2, 0), rot=r90, verts=64))
    S = V["sensor"]
    a = S["half_diag"]
    ys = -ci["len"] + S["inset"]
    pts = [(a, 0), (0, a), (-a, 0), (0, -a)]
    for i in range(4):
        (x0, z0), (x1, z1) = pts[i], pts[(i + 1) % 4]
        ln = math.hypot(x1 - x0, z1 - z0)
        cyl("sens%d" % i, S["tube_d"]/2, ln, loc=((x0 + x1)/2, ys, (z0 + z1)/2), rot=(0, math.atan2(x1 - x0, z1 - z0), 0), m=AL, verts=16)
    for s in (1, -1):  # pressure tap stubs through the collar wall
        cyl("tap%d" % s, S["tap_d"]/2, S["tap_len"], loc=(s*(a + S["tap_len"]/2), ys, 0), rot=(0, math.radians(90), 0), m=AL, verts=16)
    SD = V["slipdrive"]  # drive cleats on the vertical sides, slips top and bottom
    for s in (1, -1):
        box("drive%d" % s, SD["drive"], SD["len"], H, loc=(s*(W/2 + SD["drive"]/2), L - SD["len"]/2, 0), m=G, bevel=0.02)
        box("slip%d" % s, W, SD["len"], SD["slip_t"], loc=(0, L - SD["len"]/2, s*(H/2 - SD["slip_t"]/2)), m=G)
    E = V["enclosure"]
    box("enclosure", E["w"], E["len"], E["h"], loc=(W/2 + E["w"]/2, E["y0"] + E["len"]/2, E["z"]), m=EN, bevel=0.04, seg=2)
    for i, z in enumerate(E.get("ko_z", [])):  # knockouts on the enclosure discharge end
        cyl("ko%d" % i, E["ko_d"]/2, 0.04, loc=(W/2 + E["w"]/2, E["y0"] + E["len"] + 0.02, z), rot=r90, m=EN, verts=32)
BUILD["d23b_vav"] = build_d23b_vav


def d23b_lathez(name, prof, m, steps=96):
    """Solid of revolution about Z from a closed (r, z) outline (revolve_y, then turned so Y becomes Z)."""
    ob = revolve_y(name, prof, m, steps=steps)
    ob.rotation_euler = (math.radians(90), 0, 0)
    return ob

def d23b_arc(cx, cz, r, a0, a1, n=10):
    return [(cx + r*math.cos(math.radians(a0 + (a1 - a0)*i/n)), cz + r*math.sin(math.radians(a0 + (a1 - a0)*i/n))) for i in range(n + 1)]

def build_d23b_roofdb():
    """Direct drive downblast centrifugal roof exhaust fan standing on the roof (z = 0 at the bottom of the base):
    square curb cap base, spun inlet venturi, spun windband shroud with rolled bottom bead, domed motor cover."""
    F = D["roofdb"]
    AL = M(F.get("mat", "aluminum_spun"))
    t = F["sheet_t"]
    b = F["base"]
    zb = b["h"]
    box("base", b["w"], b["w"], b["h"], loc=(0, 0, b["h"]/2), m=AL, bevel=0.05, seg=2)
    v = F["venturi"]
    d23b_lathez("venturi", d23b_thick([(r, zb + z) for r, z in v["path"]], t), AL)
    s = F["shroud"]
    R, z0, z1, rc = s["r"], zb + s["z_bot"], zb + s["z_top"], s["corner_r"]
    path = [(R, z0)] + d23b_arc(R - rc, z1 - rc, rc, 0, 90) + [(s["r_top_in"], z1)]
    d23b_lathez("shroud", d23b_thick(path, t), AL)
    d23b_lathez("bead", [(R - t/2 + s["bead_d"]/2 + s["bead_d"]/2*math.cos(a*math.pi/8), z0 + s["bead_d"]/2*math.sin(a*math.pi/8)) for a in range(16)], AL, steps=96)
    c = F["cover"]
    zc0 = zb + s["z_top"]
    zt = zb + c["z_top"]
    prof = [(0, zc0), (c["band_r"], zc0), (c["band_r"], zc0 + c["band_h"]), (c["r"], zc0 + c["band_h"]), (c["r"], zt - c["crown"] - c["edge_r"])]
    prof += d23b_arc(c["r"] - c["edge_r"], zt - c["crown"] - c["edge_r"], c["edge_r"], 0, 80, 6)
    prof += [((c["r"] - c["edge_r"])*(1 - i/8.0), zt - c["crown"]*(1 - i/8.0)**2) for i in range(1, 9)]
    d23b_lathez("cover", prof, AL)
BUILD["d23b_roofdb"] = build_d23b_roofdb


def build_d23b_louvre():
    """Stationary drainable blade louvre: exterior face toward the camera (y = 0), depth along +Y, channel frame
    (jambs, head, sill), blades extruded across the width from a measured centreline profile, sloping down to the
    exterior with a gutter and upturned lip at the front edge and a curl at the back."""
    L = D["louvre"]
    AL = M(L.get("mat", "aluminum_mill"))
    t = L["t"]
    W, H, dp, fl = L["w"], L["h"], L["depth"], L["flange"]
    for s in (1, -1):
        box("jamb_web%d" % s, t, dp, H, loc=(s*(W/2 - t/2), dp/2, 0), m=AL)
        box("head_web" if s > 0 else "sill_web", W, dp, t, loc=(0, dp/2, s*(H/2 - t/2)), m=AL)
        for y in (t/2, dp - t/2):
            box("jamb_fl%d_%d" % (s, int(y*100)), fl, t, H, loc=(s*(W/2 - fl/2), y, 0), m=AL)
            box("hs_fl%d_%d" % (s, int(y*100)), W, t, fl, loc=(0, y, s*(H/2 - fl/2)), m=AL)
    B = L["blade"]
    span = W - 2*t
    z = H/2 - B["first"]
    k = 0
    while z + min(p[1] for p in B["path"]) > -H/2 + fl:
        d23b_extx("blade%d" % k, d23b_thick([(y, z + dz) for y, dz in B["path"]], t), span, m=AL)
        cyl("curl%d" % k, B["curl_d"]/2, span, loc=(0, B["path"][0][0], z), rot=(0, math.radians(90), 0), m=AL, verts=16)
        z -= B["pitch"]
        k += 1
BUILD["d23b_louvre"] = build_d23b_louvre


def build_d23b_ctrld():
    """Multi-blade control damper (parallel or opposed action), face toward the camera (-Y), frame depth along +Y:
    channel frame with inward flanges both faces, vee groove blades on axles across the width at mid depth, drawn at
    a set angle (alternating for opposed action), drive shaft out through the +X jamb on one blade."""
    C = D["ctrld"]
    G = M(C.get("mat", "galvanized"))
    ST = M("steel_zinc")
    W, H, dp, t, fl = C["w"], C["h"], C["depth"], C["frame_t"], C["flange"]
    for s in (1, -1):
        box("web_x%d" % s, t, dp, H, loc=(s*(W/2 - t/2), dp/2, 0), m=G)
        box("web_z%d" % s, W, dp, t, loc=(0, dp/2, s*(H/2 - t/2)), m=G)
        for y in (t/2, dp - t/2):
            box("fl_x%d_%d" % (s, int(y*100)), fl, t, H, loc=(s*(W/2 - fl/2), y, 0), m=G)
            box("fl_z%d_%d" % (s, int(y*100)), W, t, fl, loc=(0, y, s*(H/2 - fl/2)), m=G)
    B = C["blade"]
    n = B["n"]
    span = W - 2*t - 2*B["end_gap"]
    r90y = (0, math.radians(90), 0)
    sec = B["section"]  # (across the chord, out of plane) points, chord centred on the axle
    for k in range(n):
        z = (k - (n - 1)/2) * B["pitch"]
        a = math.radians(B["angle_deg"]) * (-1 if (C.get("opposed") and k % 2) else 1)
        pts = [(dp/2 + u*math.cos(a) - v*math.sin(a), z + u*math.sin(a) + v*math.cos(a)) for u, v in sec]
        d23b_extx("blade%d" % k, d23b_thick(pts, B["t"]), span, m=G)
        cyl("axle%d" % k, B["axle_d"]/2, W - 2*t, loc=(0, dp/2, z), rot=r90y, m=ST, verts=16)
    S = C["shaft"]
    zs = (S["blade"] - (n - 1)/2) * B["pitch"]
    cyl("drive_shaft", S["d"]/2, S["len"], loc=(W/2 + S["len"]/2, dp/2, zs), rot=r90y, m=ST, verts=24)
BUILD["d23b_ctrld"] = build_d23b_ctrld


def build_d23b_fsd():
    """Combination fire smoke damper in its factory sleeve: the damper (build_d23b_ctrld from dims.ctrld, frame at
    y = 0 to depth) sits in a sleeve that runs from y = -front toward the camera to the back, side actuator outside the
    sleeve on +X near the front end, crank link from the jackshaft to the actuator."""
    build_d23b_ctrld()
    F = D["fsd"]
    G = M(F.get("sleeve_mat", "galvanized"))
    AC = M(F.get("act_mat", "actuator_grey"))
    ST = M("steel_zinc")
    S = F["sleeve"]
    w, h, t = S["w"], S["h"], S["t"]
    y0, y1 = -S["front"], S["len"] - S["front"]
    for s in (1, -1):
        box("sleeve_x%d" % s, t, y1 - y0, h + 2*t, loc=(s*(w/2 + t/2), (y0 + y1)/2, 0), m=G)
        box("sleeve_z%d" % s, w, y1 - y0, t, loc=(0, (y0 + y1)/2, s*(h/2 + t/2)), m=G)
    A = F["actuator"]
    xa = w/2 + t + A["w"]/2
    box("actuator", A["w"], A["len"], A["h"], loc=(xa, y0 + A["y"] + A["len"]/2, A["z"]), m=AC, bevel=0.15, seg=3)
    K = F["link"]
    box("link", K["t"], K["len"], K["w"], loc=(w/2 + t + K["t"]/2 + K["gap"], K["y"], A["z"]), m=ST, bevel=0.1)
BUILD["d23b_fsd"] = build_d23b_fsd


def build_d23c_sd():
    """Leakage rated smoke damper in a Type A factory sleeve (Division 23c): the damper (build_d23b_ctrld from
    dims.ctrld, frame at y = 0 to depth) in a sleeve from y = -front toward the camera to the back, jackshaft across the
    front of the frame with a crank tab, jackshaft run out through the +X sleeve side for the actuator (not modelled)."""
    build_d23b_ctrld()
    F = D["sd"]
    G = M(F.get("sleeve_mat", "galvanized"))
    ST = M("steel_zinc")
    S = F["sleeve"]
    w, h, t = S["w"], S["h"], S["t"]
    y0, y1 = -S["front"], S["len"] - S["front"]
    for s in (1, -1):
        box("sleeve_x%d" % s, t, y1 - y0, h + 2*t, loc=(s*(w/2 + t/2), (y0 + y1)/2, 0), m=G)
        box("sleeve_z%d" % s, w, y1 - y0, t, loc=(0, (y0 + y1)/2, s*(h/2 + t/2)), m=G)
    J = F["jackshaft"]
    zj = (J["blade"] - (D["ctrld"]["blade"]["n"] - 1)/2) * D["ctrld"]["blade"]["pitch"]
    x0, x1 = J["x0"], w/2 + t + J["out"]
    cyl("jackshaft", J["d"]/2, x1 - x0, loc=((x0 + x1)/2, -J["y"], zj), rot=(0, math.radians(90), 0), m=ST, verts=24)
    C = F["crank"]
    box("crank", C["t"], C["len"], C["w"], loc=(C["x"], -C["len"]/2, zj), m=ST, bevel=0.05)
BUILD["d23c_sd"] = build_d23c_sd


def d23c_mtube(name, J0, n0, J1, n1, d, r, m, seg=64, rfun=None, parent=None):
    """Open tube of radius r along unit direction d, cut by the plane (J0, n0) at the start and (J1, n1) at the end
    (mitred ends), drawn in world space (Division 23c helper). rfun(theta) may modulate the radius (crimps)."""
    d = Vector(d).normalized()
    a = Vector((0, 1, 0)) if abs(d.y) < 0.9 else Vector((1, 0, 0))
    e1 = d.cross(a).normalized(); e2 = d.cross(e1)
    me = bpy.data.meshes.new(name); bm = bmesh.new(); rings = []
    for J, n in ((Vector(J0), Vector(n0)), (Vector(J1), Vector(n1))):
        ring = []
        for i in range(seg):
            th = 2*math.pi*i/seg
            rr = rfun(th) if rfun else r
            u = math.cos(th)*e1 + math.sin(th)*e2
            s = -(rr*u.dot(n)) / d.dot(n)
            ring.append(bm.verts.new(J + rr*u + s*d))
        rings.append(ring)
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((rings[0][i], rings[0][j], rings[1][j], rings[1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me), parent)
    if m: ob.data.materials.append(m)
    so = ob.modifiers.new("thk", "SOLIDIFY"); so.thickness = 0.03; so.offset = 0
    smooth(ob); return ob

def build_d23c_gorelb():
    """Adjustable gored round elbow seen side-on: pieces mitred along a centreline polyline in the XZ plane (bottom piece
    upright from z = 0, each next piece turned toward +X), rolled bead at every joint, crimped end on the last piece."""
    E = D["gorelb"]
    G = M(E.get("mat", "galvanized"))
    r = E["od"]/2
    P = Vector((0, 0, 0)); dirs = []; pts = [P.copy()]
    for pc in E["pieces"]:
        a = math.radians(pc["dir_deg"])
        dv = Vector((math.sin(a), 0, math.cos(a))); dirs.append(dv)
        P = P + pc["len"]*dv; pts.append(P.copy())
    n = len(dirs); B = E["bead"]; C = E["crimp"]
    for i in range(n):
        n0 = dirs[i] if i == 0 else (dirs[i-1] + dirs[i]).normalized()
        n1 = dirs[i] if i == n - 1 else (dirs[i] + dirs[i+1]).normalized()
        J1 = pts[i+1]
        if i == n - 1:
            J1 = pts[i+1] - C["len"]*dirs[i]
            fl = C["flutes"]; rc = C["d"]/2; am = C["amp"]
            d23c_mtube("crimp", J1, dirs[i], pts[i+1], dirs[i], dirs[i], rc, G,
                       seg=fl*4, rfun=lambda th: rc - am*(0.5 + 0.5*math.cos(fl*th)))
        d23c_mtube("piece%d" % i, pts[i], n0, J1, n1, dirs[i], r, G)
        if i > 0:
            nj = (dirs[i-1] + dirs[i]).normalized()
            for k, dv in ((0, dirs[i-1]), (1, dirs[i])):
                sgn = -1 if k == 0 else 1
                d23c_mtube("bead%d_%d" % (i, k), pts[i], nj, pts[i] + sgn*(B["w"]/2)*nj, nj, dv, r + B["h"], G, seg=64)
    # put the elbow's front toward the camera: it is drawn in the XZ plane already, centred on x by the framing
BUILD["d23c_gorelb"] = build_d23c_gorelb


def d23c_beadprof(pts, beads, h, w):
    """(r, s) polyline with a raised bead of height h and width w inserted at each s in beads (Division 23c helper)."""
    out = []
    for i, (r, s) in enumerate(pts):
        out.append((r, s))
        if i + 1 < len(pts):
            r1, s1 = pts[i+1]
            for b in sorted(beads):
                if s < b - w/2 and b + w/2 < s1 and abs(r1 - r) < 1e-6:
                    out += [(r, b - w/2), (r + h, b - w/4), (r + h, b + w/4), (r, b + w/2)]
    return out

def build_d23c_rndfit():
    """Round sheet metal duct fitting (tee, reducer) from revolved (r, s) profiles: main body along dims.rndfit.axis
    (x or z) from s = 0, rolled beads, crimped end drawn with flutes, optional branch dropping toward -Z."""
    F = D["rndfit"]
    G = M(F.get("mat", "galvanized"))
    B = F["bead"]; t = F.get("t", 0.03)
    A = Vector((1, 0, 0)) if F["axis"] == "x" else Vector((0, 0, 1))
    rot = (0, 0, math.radians(-90)) if F["axis"] == "x" else (math.radians(90), 0, 0)
    ob = revolve("body", d23c_beadprof(F["prof"], F.get("beads", []), B["h"], B["w"]), G, t)
    ob.rotation_euler = rot
    C = F.get("crimp")
    if C:
        fl = C["flutes"]; rc = C["d"]/2; am = C["amp"]
        d23c_mtube("crimp", C["s0"]*A, A, (C["s0"] + C["len"])*A, A, A, rc, G, seg=fl*4,
                   rfun=lambda th: rc - am*(0.5 + 0.5*math.cos(fl*th)))
    R = F.get("branch")
    if R:
        br = revolve("branch", d23c_beadprof(R["prof"], R.get("beads", []), B["h"], B["w"]), G, t)
        br.rotation_euler = (math.radians(-90), 0, 0)
        br.location = R["s"]*A
BUILD["d23c_rndfit"] = build_d23c_rndfit


def d23c_extz(name, outline, z0, z1, m=None, bevel=0.0):
    """Extrude a closed (x, y) outline along Z from z0 to z1 (Division 23c helper)."""
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    a = [bm.verts.new((x, y, z0)) for x, y in outline]
    b = [bm.verts.new((x, y, z1)) for x, y in outline]
    bm.faces.new(a[::-1]); bm.faces.new(b)
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = link(bpy.data.objects.new(name, me))
    if m: ob.data.materials.append(m)
    if bevel > 0: add_bevel(ob, bevel, 2)
    smooth(ob); return ob

def build_d23c_vanes():
    """Turning vane and rail assembly: double wall vanes (outer skin arc of radius R through +/- 45 deg, flatter inner
    skin) standing along Z, stacked along X at the vane spacing with their chords along Y, rolled tips, flat rails
    top and bottom with hemmed edges and embossed vane pockets."""
    V = D["vanes"]
    G = M(V.get("mat", "galvanized"))
    R = V["r_out"]; h = R*math.sin(math.radians(45)); so = R - R*math.cos(math.radians(45))
    sag = V["sag_in"]; Ri = (h*h + sag*sag)/(2*sag)
    N = 24
    us = [-h + 2*h*i/N for i in range(N + 1)]
    outer = [(math.sqrt(R*R - u*u) - R*math.cos(math.radians(45)), u) for u in us]
    inner = [(math.sqrt(Ri*Ri - u*u) - math.sqrt(Ri*Ri - h*h), u) for u in us[::-1]][1:-1]
    sec = outer + inner  # (bulge, chord) points, tips at bulge 0
    n, P, L = V["n"], V["pitch"], V["len"]
    rl = V["rail"]; tr = rl["t"]
    x0 = -(n - 1)*P/2
    for k in range(n):
        xk = x0 + k*P
        d23c_extz("vane%d" % k, [(xk + b - so/2, u) for b, u in sec], -L/2, L/2, m=G)
        for s in (-1, 1):
            cyl("tip%d_%d" % (k, s), V["tip_d"]/2, L, loc=(xk - so/2, s*h, 0), m=G, verts=16)
    RL = n*P + rl["extra"]
    for s in (-1, 1):
        zc = s*(L/2 + tr/2)
        box("rail%d" % s, RL, rl["w"], tr, loc=(0, 0, zc), m=G)
        for e in (-1, 1):
            cyl("hem%d_%d" % (s, e), rl["hem_d"]/2, RL, loc=(0, e*rl["w"]/2, zc), rot=(0, math.radians(90), 0), m=G, verts=16)
        pk = rl["pocket"]
        for k in range(n):
            xk = x0 + k*P
            ring = [(xk - so/2 + b*pk["scale"], u*pk["scale"]) for b, u in sec]
            z1 = s*(L/2 + tr) ; z2 = z1 + s*pk["h"]
            d23c_extz("pocket%d_%d" % (s, k), ring, min(z1, z2), max(z1, z2), m=G, bevel=0.03)
BUILD["d23c_vanes"] = build_d23c_vanes


def build_d23c_cabinet():
    """Equipment cabinet (HRV, ERV, fan coil, boiler and the like): rectangular casing from z = 0 up, front face
    toward the camera (-Y), extra boxes (control boxes, panels, feet) and cylinders from dims.cab, round duct or
    pipe collars standing out of a face along +/-X, +/-Y or +/-Z with a dark interior disc."""
    C = D["cab"]
    box("casing", C["w"], C["d"], C["h"], loc=(0, 0, C["h"]/2), m=M(C["mat"]), bevel=C.get("bevel", 0.1))
    for b in C.get("boxes", []):
        box(b["name"], *b["size"], loc=tuple(b["loc"]), m=M(b["mat"]), bevel=b.get("bevel", 0.05))
    rots = {"x": (0, math.radians(90), 0), "y": (math.radians(90), 0, 0), "z": (0, 0, 0)}
    for c in C.get("cyls", []):
        cyl(c["name"], c["d"]/2, c["len"], loc=tuple(c["loc"]), rot=rots[c["axis"]], m=M(c["mat"]), verts=c.get("verts", 48),
            bevel=c.get("bevel", 0.0))
    for i, p in enumerate(C.get("ports", [])):
        ax = {"x": Vector((1, 0, 0)), "y": Vector((0, 1, 0)), "z": Vector((0, 0, 1))}[p["axis"]] * p.get("sign", 1)
        base = Vector(p["loc"])
        d23c_mtube("port%d" % i, base, ax, base + p["len"]*ax, ax, ax, p["d"]/2, M(p["mat"]), seg=64)
        cyl("port%d_in" % i, p["d"]/2 - 0.05, 0.02, loc=tuple(base + 0.3*ax), rot=rots[p["axis"]], m=M(p.get("in_mat", p["mat"])))
BUILD["d23c_cabinet"] = build_d23c_cabinet


def build_d23c_circ():
    """Wet rotor inline circulator: pipe axis along Z through the origin with a two bolt flange at each end, volute
    on the motor axis (Y, motor toward the camera, -Y), stator housing ahead of it, terminal box on the +X side."""
    P = D["circ"]
    CI = M(P["casing_mat"]); ST = M(P["motor_mat"]); BX = M(P["box_mat"])
    G = P["f2f"]; F = P["flange"]
    cyl("neck", P["neck_d"]/2, G - 2*F["t"], loc=(0, 0, 0), m=CI, verts=32)
    for s in (-1, 1):
        box("flange%d" % s, F["x"], F["y"], F["t"], loc=(0, 0, s*(G/2 - F["t"]/2)), m=CI, bevel=0.12)
        for e in (-1, 1):
            cyl("bolt%d_%d" % (s, e), 0.16, F["t"] + 0.2, loc=(0, e*F["bolt_y"], s*(G/2 - F["t"]/2)), m=ST, verts=12)
    V = P["volute"]
    cyl("volute", V["d"]/2, V["back"] - V["front"], loc=(0, (V["back"] + V["front"])/2, 0), rot=(math.radians(90), 0, 0),
        m=CI, verts=48, bevel=0.15)
    H = P["stator"]
    box("stator", H["w"], H["front"] - V["front"], H["w"], loc=(0, (V["front"] + -H["front"])/2, 0), m=ST, bevel=H["r"], seg=4)
    cyl("end_cap", H["cap_d"]/2, 0.15, loc=(0, -H["front"] - 0.05, 0), rot=(math.radians(90), 0, 0), m=ST, verts=32)
    B = P["box"]
    box("term_box", B["x1"] - B["x0"], B["y0"] - B["y1"], B["h"], loc=((B["x0"] + B["x1"])/2, (B["y0"] + B["y1"])/2, 0),
        m=BX, bevel=0.2)
BUILD["d23c_circ"] = build_d23c_circ


def build_d26b_equip():
    """Electrical equipment enclosure (transformer, drive, starter and the like): the d23c_cabinet casing, boxes,
    cylinders and ports from dims.cab, plus side-profile parts from dims.cab.extx, each a closed (y, z) outline or an
    open (y, z) polyline with a thickness t, extruded along X over length at x0 (Division 26b)."""
    build_d23c_cabinet()
    C = D["cab"]
    for e in C.get("extx", []):
        pts = [tuple(p) for p in e["pts"]]
        if e.get("t"):
            pts = d23b_thick(pts, e["t"])
        d23b_extx(e["name"], pts, e["len"], x0=e.get("x0", 0.0), m=M(e["mat"]), bevel=e.get("bevel", 0.0))
BUILD["d26b_equip"] = build_d26b_equip


# ---------------------------------------------------------------- Division 32/33 site builder (d3233)
from mathutils import Matrix as d3233_Matrix
def d3233_fillet(pts, r, n=10):
    """Round every interior corner of a 3D polyline with a centreline radius r (Division 32/33 helper)."""
    P = [Vector(p) for p in pts]
    if r <= 0 or len(P) < 3: return P
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, p, b = P[i - 1], P[i], P[i + 1]
        u1 = (a - p).normalized()
        u2 = (b - p).normalized()
        th = u1.angle(u2)
        if th > math.pi - 1e-3:
            out.append(p)
            continue
        t = r / math.tan(th/2)
        t1 = p + u1*t
        t2 = p + u2*t
        c = p + (u1 + u2).normalized()*(r / math.sin(th/2))
        v1 = t1 - c
        v2 = t2 - c
        for k in range(n + 1):
            f = k / n
            out.append(c + v1.normalized().slerp(v2.normalized(), f).normalized()*r)
    out.append(P[-1])
    return out

def d3233_tube(name, pts, od, m, bend_r=0.0, wall=0.0):
    """Round tube or bar swept along a 3D polyline whose corners are rounded with bend_r (Division 32/33 helper)."""
    P = d3233_fillet(pts, bend_r)
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = od/2
    cu.bevel_resolution = 8
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(P) - 1)
    for q, v in zip(sp.points, P): q.co = (v.x, v.y, v.z, 1.0)
    return mesh_from_curve(link(bpy.data.objects.new(name, cu)), m)

def d3233_holes(H, target):
    """One cutter holding round holes along an axis through a part, then one boolean (Division 32/33 helper)."""
    me = bpy.data.meshes.new(H["part"] + "_holes")
    bm = bmesh.new()
    pts = [tuple(p) for p in H.get("pts", [])]
    R_ = H.get("row")
    if R_:
        pts += [(R_["a"], R_["b0"] + i*R_["db"]) for i in range(R_["n"])]
    for a, b in pts:
        g = bmesh.ops.create_cone(bm, cap_ends=True, segments=H.get("verts", 24), radius1=H["d"]/2, radius2=H["d"]/2,
                                  depth=H["len"])["verts"]
        if H["axis"] == "y":
            bmesh.ops.rotate(bm, verts=g, cent=(0, 0, 0), matrix=d3233_Matrix.Rotation(math.radians(90), 3, "X"))
            bmesh.ops.translate(bm, vec=(a, H.get("c", 0.0), b), verts=g)
        elif H["axis"] == "x":
            bmesh.ops.rotate(bm, verts=g, cent=(0, 0, 0), matrix=d3233_Matrix.Rotation(math.radians(90), 3, "Y"))
            bmesh.ops.translate(bm, vec=(H.get("c", 0.0), a, b), verts=g)
        else:
            bmesh.ops.translate(bm, vec=(a, b, H.get("c", 0.0)), verts=g)
    bm.to_mesh(me)
    bm.free()
    md = cut(target, link(bpy.data.objects.new(H["part"] + "_holes", me)))
    md.use_self = True  # overlapping holes (slots drawn as rows of circles) need self-intersection handling

def d3233_perfcyl(name, r, z0, z1, nu, nv, a, m, t=0.06):
    """Vertical perforated sheet cylinder: nu x nv cells, each with a square hole of side (1 - 2a) of the cell, built
    as a lattice with the hole quads left out, then solidified (Division 32/33 helper)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    us = []
    for k in range(nu): us += [k, k + a, k + 1 - a]
    vs = []
    for k in range(nv): vs += [k, k + a, k + 1 - a]
    vs.append(nv)
    V = [[bm.verts.new((r*math.cos(2*math.pi*u/nu), r*math.sin(2*math.pi*u/nu), z0 + (z1 - z0)*v/nv)) for u in us] for v in vs]
    nU = len(us)
    for j in range(len(vs) - 1):
        for i in range(nU):
            if i % 3 == 1 and j % 3 == 1: continue
            i2 = (i + 1) % nU
            bm.faces.new((V[j][i], V[j][i2], V[j + 1][i2], V[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    ob.data.materials.append(m)
    for f in ob.data.polygons: f.use_smooth = True
    sd = ob.modifiers.new("thk", "SOLIDIFY")
    sd.thickness = t
    sd.offset = 0.0
    return ob

def build_d3233_site():
    """Site product (sign post, bollard, hydrant, valve box, bench and the like), up is +Z, front toward the camera
    (-Y). From dims.site: zext (closed (x, y) outline, or open polyline with thickness t, extruded along Z), lathe
    (closed (r, z) outline revolved about a vertical axis at x, y), boxes, cyls (axis x, y or z), tubes (3D polyline,
    outside diameter, bend radius) and holes (round holes cut through a named part along x, y or z)."""
    S = D["site"]
    obs = {}
    rots = {"x": (0, math.radians(90), 0), "y": (math.radians(90), 0, 0), "z": (0, 0, 0)}
    for e in S.get("zext", []):
        pts = [tuple(p) for p in e["pts"]]
        if e.get("t"): pts = d23b_thick(pts, e["t"])
        obs[e["name"]] = d23c_extz(e["name"], pts, e["z0"], e["z1"], m=M(e["mat"]), bevel=e.get("bevel", 0.0))
    for L in S.get("lathe", []):
        ob = d23b_lathez(L["name"], [tuple(p) for p in L["profile"]], M(L["mat"]), steps=L.get("steps", 96))
        ob.location = (L.get("x", 0.0), L.get("y", 0.0), 0.0)
        obs[L["name"]] = ob
    for b in S.get("boxes", []):
        ob = box(b["name"], *b["size"], loc=tuple(b["loc"]), m=M(b["mat"]), bevel=b.get("bevel", 0.0))
        if b.get("rot"): ob.rotation_euler = tuple(math.radians(v) for v in b["rot"])
        obs[b["name"]] = ob
    for c in S.get("cyls", []):
        obs[c["name"]] = cyl(c["name"], c["d"]/2, c["len"], loc=tuple(c["loc"]), rot=rots[c["axis"]], m=M(c["mat"]),
                             verts=c.get("verts", 48), bevel=c.get("bevel", 0.0))
    for t in S.get("tubes", []):
        obs[t["name"]] = d3233_tube(t["name"], t["pts"], t["od"], M(t["mat"]), bend_r=t.get("bend_r", 0.0))
    for P in S.get("perf", []):
        obs[P["name"]] = d3233_perfcyl(P["name"], P["r"], P["z0"], P["z1"], P["nu"], P["nv"], P["a"], M(P["mat"]), P.get("t", 0.06))
    for H in S.get("holes", []):
        d3233_holes(H, obs[H["part"]])
BUILD["d3233_site"] = build_d3233_site



# ---------------------------------------------------------------- Division 32/33/40 site builder, second agent (d3233b)
def d3233b_build_site():
    """Same as build_d3233_site, plus dims.site.extx: closed (y, z) outlines, or open (y, z) polylines with
    thickness t, extruded along X over len centred on x0 (each listed x0 gives one copy), through d23b_extx."""
    build_d3233_site()
    for e in D["site"].get("extx", []):
        pts = [tuple(p) for p in e["pts"]]
        if e.get("t"):
            pts = d23b_thick(pts, e["t"])
        for i, x0 in enumerate(e.get("x0s", [e.get("x0", 0.0)])):
            d23b_extx("%s_%d" % (e["name"], i), pts, e["len"], x0=x0, m=M(e["mat"]), bevel=e.get("bevel", 0.0))
BUILD["d3233b_site"] = d3233b_build_site


# ---------------------------------------------------------------- Division 40 process builder (d40)
def d40_lathe(name, prof, m, axis, c=(0.0, 0.0), steps=96):
    """Solid of revolution from a closed (r, s) outline about an axis parallel to x, y or z through offset c,
    s running along the positive axis (Division 40 helper, built on revolve_y)."""
    ob = revolve_y(name, [tuple(p) for p in prof], m, steps=steps)
    if axis == "x":
        ob.rotation_euler = (0, 0, math.radians(-90))
        ob.location = (0.0, c[0], c[1])
    elif axis == "z":
        ob.rotation_euler = (math.radians(90), 0, 0)
        ob.location = (c[0], c[1], 0.0)
    else:
        ob.location = (c[0], 0.0, c[1])
    return ob

def d40_ring_pts(n, bc, start_deg, o=(0.0, 0.0)):
    """Points of a bolt circle of diameter bc in the plane across an axis, as (a, b) pairs (Division 40 helper)."""
    return [(o[0] + bc/2*math.cos(math.radians(start_deg + 360.0*k/n)), o[1] + bc/2*math.sin(math.radians(start_deg + 360.0*k/n)))
            for k in range(n)]

def d40_axpos(axis, a, b, s):
    """World position of cross-axis point (a, b) at station s along axis x, y or z (Division 40 helper)."""
    if axis == "x": return (s, a, b)
    if axis == "y": return (a, s, b)
    return (a, b, s)

def d40_build_proc():
    """Process piping product (flange, blind, valve, fitting, instrument): everything of d3233b_build_site from dims.site,
    plus dims.site.alathe (closed (r, s) outlines revolved about an axis parallel to x, y or z through offset c) and
    dims.site.circ (bolt circles across an axis: holes cut through a lathe part, studs and hex nuts)."""
    d3233b_build_site()
    S = D["site"]
    rots = {"x": (0, math.radians(90), 0), "y": (math.radians(90), 0, 0), "z": (0, 0, 0)}
    obs = {}
    for L in S.get("alathe", []):
        obs[L["name"]] = d40_lathe(L["name"], L["profile"], M(L["mat"]), L.get("axis", "x"), L.get("c", (0.0, 0.0)), L.get("steps", 96))
    for C in S.get("circ", []):
        ax = C.get("axis", "x")
        pts = d40_ring_pts(C["n"], C["bc"], C.get("start_deg", 0.0), C.get("o", (0.0, 0.0)))
        H = C.get("holes")
        if H:
            for i, part in enumerate(H["parts"]):
                d3233_holes({"part": part, "axis": ax, "d": H["d"], "len": H["len"], "c": H["c"][i], "pts": pts,
                             "verts": H.get("verts", 32)}, obs[part])
        St = C.get("studs")
        if St:
            for k, (a, b) in enumerate(pts):
                cyl("%s_stud%d" % (C["name"], k), St["d"]/2, St["s1"] - St["s0"], loc=d40_axpos(ax, a, b, (St["s0"] + St["s1"])/2),
                    rot=rots[ax], m=M(St["mat"]), verts=24, bevel=0.01)
        Nt = C.get("nuts")
        if Nt:
            for j, s in enumerate(Nt["at"]):
                for k, (a, b) in enumerate(pts):
                    cyl("%s_nut%d_%d" % (C["name"], j, k), Nt["af"]/math.sqrt(3), Nt["h"], loc=d40_axpos(ax, a, b, s),
                        rot=rots[ax], m=M(Nt["mat"]), verts=6, bevel=0.02)
BUILD["d40_proc"] = d40_build_proc


# ---------------------------------------------------------------- Division 21 builder, second agent (d21b)
def d21b_exty(name, outline, y0, y1, m=None, bevel=0.0, shear=None):
    """Extrude a closed (x, z) outline along Y from y0 to y1 (Division 21b helper). shear = [za, ya, zb, yb] adds a
    y offset that varies linearly with z (ya at za, yb at zb), for a plate bent back like a sprinkler deflector hat."""
    def off(z):
        if not shear: return 0.0
        za, ya, zb, yb = shear
        return ya + (z - za) * (yb - ya) / (zb - za)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    a = [bm.verts.new((x, y0 + off(z), z)) for x, z in outline]
    b = [bm.verts.new((x, y1 + off(z), z)) for x, z in outline]
    bm.faces.new(a[::-1])
    bm.faces.new(b)
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    if m: ob.data.materials.append(m)
    if bevel > 0: add_bevel(ob, bevel, 2)
    smooth(ob)
    return ob

def d21b_build_proc():
    """Everything of d40_build_proc from dims.site, plus dims.site.exty: closed (x, z) outlines extruded along Y
    from y0 to y1, with an optional linear shear (Division 21b)."""
    d40_build_proc()
    for e in D["site"].get("exty", []):
        d21b_exty(e["name"], [tuple(p) for p in e["pts"]], e["y0"], e["y1"], m=M(e["mat"]), bevel=e.get("bevel", 0.0),
                  shear=e.get("shear"))
BUILD["d21b_proc"] = d21b_build_proc


# ---------------------------------------------------------------- Division 28 builder, second agent (d28b)
def d28b_fit_text(T):
    """Flat text on a front face (normal -Y) scaled so its glyph box is exactly w wide and h tall, centred at (x, z),
    with its back on the plane y (Division 28b helper). The typeface is Blender's built-in font, a rendering choice."""
    ob = text(T["name"], T["s"], 1.0, (0.0, 0.0, 0.0), M(T["mat"]), depth=T.get("depth", 0.01)/2)
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    bx = [Vector(c) for c in ev.bound_box]
    x0, x1 = min(v.x for v in bx), max(v.x for v in bx)
    y0, y1 = min(v.y for v in bx), max(v.y for v in bx)
    sx, sy = T["w"]/max(x1 - x0, 1e-6), T["h"]/max(y1 - y0, 1e-6)
    ob.scale = (sx, sy, 1.0)
    cx, cy = (x0 + x1)/2*sx, (y0 + y1)/2*sy
    ob.location = (T["x"] - cx, T["y"] - T.get("depth", 0.01)/2, T["z"] - cy)
    return ob

def d28b_build_proc():
    """Everything of d21b_build_proc from dims.site, plus dims.site.texts: raised lettering fitted to a measured box
    (w, h) on a front face at depth y (Division 28b)."""
    d21b_build_proc()
    for T in D["site"].get("texts", []):
        d28b_fit_text(T)
BUILD["d28b_proc"] = d28b_build_proc


# ---------------------------------------------------------------- Division 28 builder, fifth agent (d28e)
def d28e_cut_after(target, cutter):
    """Boolean difference appended after every other modifier, so a pocket keeps sharp edges and is not rounded by the
    part's bevel (Division 28e helper)."""
    md = target.modifiers.new("cut_" + cutter.name, "BOOLEAN")
    md.operation = "DIFFERENCE"
    md.object = cutter
    md.solver = "EXACT"
    cutter.hide_render = True
    cutter.hide_viewport = True
    if target.modifiers.find("d28e_wn") < 0:  # flat faces stay flat after the cut (bevel harden normals would smear)
        wn = target.modifiers.new("d28e_wn", "WEIGHTED_NORMAL")
        wn.keep_sharp = True
    else:
        target.modifiers.move(target.modifiers.find("d28e_wn"), len(target.modifiers) - 1)
    return md

def d28e_build_proc():
    """Everything of d28b_build_proc from dims.site, plus dims.site.cuts: boxes (size, loc) or cylinders (d, len, loc,
    axis) subtracted from a named part after its bevel, for flush inlays framed by a seam (Division 28e)."""
    d28b_build_proc()
    rots = {"x": (0, math.radians(90), 0), "y": (math.radians(90), 0, 0), "z": (0, 0, 0)}
    for k, C in enumerate(D["site"].get("cuts", [])):
        nm = "d28e_cut%d_%s" % (k, C["part"])
        if C.get("d"):
            cu = cyl(nm, C["d"]/2, C["len"], loc=tuple(C["loc"]), rot=rots[C.get("axis", "y")], verts=C.get("verts", 48))
        else:
            cu = box(nm, *C["size"], loc=tuple(C["loc"]))
        d28e_cut_after(bpy.data.objects[C["part"]], cu)
BUILD["d28e_proc"] = d28e_build_proc


# ---------------------------------------------------------------- Division 21/22 builder, sixth agent (d21f)
def d21f_slathe(name, L, m):
    """Solid of revolution about a vertical axis from a closed (r, z) outline, placed at (x, y, z) and scaled across
    by (sx, sy), so one profile gives an oval bowl or body (Division 21f helper)."""
    ob = d23b_lathez(name, [tuple(p) for p in L["profile"]], m, steps=L.get("steps", 96))
    ob.location = (L.get("x", 0.0), L.get("y", 0.0), L.get("z", 0.0))
    ob.scale = (L.get("sx", 1.0), 1.0, L.get("sy", 1.0))  # local z is world -y after the lathe turn
    return ob

def d21f_build_proc():
    """Everything of d28e_build_proc from dims.site, plus dims.site.slathe (oval solids of revolution about Z, see
    d21f_slathe) and dims.site.fcuts: shaped pockets subtracted from a named part after its bevel, either a closed
    (x, y) outline extruded from z0 to z1 (zpts) or an oval solid of revolution (profile, as slathe) (Division 21f)."""
    d28e_build_proc()
    S = D["site"]
    for L in S.get("slathe", []):
        ob = d21f_slathe(L["name"], L, M(L["mat"]))
        if L.get("bevel"): add_bevel(ob, L["bevel"], 2)
    for k, C in enumerate(S.get("fcuts", [])):
        nm = "d21f_cut%d_%s" % (k, C["part"])
        mcut = M(C.get("mat", next(iter(SPEC["materials"]))))
        if C.get("zpts"):
            cu = d23c_extz(nm, [tuple(p) for p in C["zpts"]], C["z0"], C["z1"], m=mcut)
        else:
            cu = d21f_slathe(nm, C, mcut)
        d28e_cut_after(bpy.data.objects[C["part"]], cu)
BUILD["d21f_proc"] = d21f_build_proc


# ---------------------------------------------------------------- Division 27 builder, third agent (d27c)
def d27c_build_fiberport():
    """QuickPort wallplate from dims.plate (build_dataport), with the snap-in bodies replaced by fibre adapters from
    dims.fiber: a body (w, h, depth, mat) behind each opening, cuts [dx, dz, w, h, depth] from its face (a shallow
    window, then the LC port pockets beside the centre) and a dark floor in each pocket deeper than floor_at (Division 27c)."""
    build_dataport()
    for ob in [o for o in bpy.data.objects if o.name.startswith(("jack", "pcav"))]:
        bpy.data.objects.remove(ob, do_unlink=True)
    P, J, F = D["plate"], D["jack"], D["fiber"]
    yf = -P["t"] + J["recess"]
    BM, DK = M(F["mat"]), M("contact_shadow")
    for n, (x, z) in enumerate(P["ports"]):
        bd = box("d27c_adapter%d" % n, F["w"], F["depth"], F["h"], loc=(x, yf + F["depth"]/2, z + F.get("dz", 0.0)), m=BM, bevel=0.01, seg=2)
        for k, (dx, dz, w, h, dep) in enumerate(F["cuts"]):
            cut(bd, box("d27c_cut%d_%d" % (n, k), w, 2*dep, h, loc=(x + dx, yf, z + dz)))
            if dep >= F["floor_at"]:
                box("d27c_floor%d_%d" % (n, k), w, 0.02, h, loc=(x + dx, yf + dep - 0.01, z + dz), m=DK)
BUILD["d27c_fiberport"] = d27c_build_fiberport


def d27c_build_qport():
    """QuickPort wallplate and snap-in jacks from dims.plate and dims.jack (build_dataport), then dims.modules: on each
    listed port the jack is removed and a module built instead, a body (w, h, depth, mat) behind the opening plus parts,
    each a closed (x, z) outline relative to the port centre extruded from y0 to y1 behind the module face (d21b_exty),
    either cut from the body or an earlier part (cut: part name) or added in its own material (Division 27c)."""
    build_dataport()
    P, J = D["plate"], D["jack"]
    yf = -P["t"] + J["recess"]
    for Mo in D.get("modules", []):
        n = Mo["port"]
        x, z = P["ports"][n]
        for nm in ("jack%d" % n, "pcav%d" % n):
            if nm in bpy.data.objects:
                bpy.data.objects.remove(bpy.data.objects[nm], do_unlink=True)
        obs = {"body": box("d27c_mod%d" % n, Mo["w"], Mo["depth"], Mo["h"], loc=(x, yf + Mo["depth"]/2, z), m=M(Mo["mat"]),
                           bevel=0.01, seg=2)}
        for Pt in Mo["parts"]:
            pts = [(x + a, z + b) for a, b in Pt["pts"]]
            nm = "d27c_m%d_%s" % (n, Pt["name"])
            if Pt.get("cut"):
                cut(obs[Pt["cut"]], d21b_exty(nm, pts, yf + Pt["y0"], yf + Pt["y1"]))
            else:
                obs[Pt["name"]] = d21b_exty(nm, pts, yf + Pt["y0"], yf + Pt["y1"], m=M(Pt["mat"]), bevel=Pt.get("bevel", 0.0))
BUILD["d27c_qport"] = d27c_build_qport


# ---------------------------------------------------------------- Division 22 builder, third agent (d22c)
def d22c_frustum(name, F, m=None):
    """Closed solid between two horizontal rectangles centred on (x, y): w0 x d0 at z0 and w1 x d1 at z1, for a
    drafted basin cavity, a tapered body or a sloped floor (Division 22c helper)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    x, y = F.get("x", 0.0), F.get("y", 0.0)
    def ring(w, d, z):
        return [bm.verts.new((x + sx*w/2, y + sy*d/2, z)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    a = ring(F["w0"], F["d0"], F["z0"])
    b = ring(F["w1"], F["d1"], F["z1"])
    bm.faces.new(a[::-1])
    bm.faces.new(b)
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    if m: ob.data.materials.append(m)
    return ob

def d22c_build_proc():
    """Everything of d21f_build_proc from dims.site, plus dims.site.frustums: solids between two centred horizontal
    rectangles (d22c_frustum), each either added in its own material or, with part, cut from that part after its bevel
    (Division 22c)."""
    d21f_build_proc()
    for k, F in enumerate(D["site"].get("frustums", [])):
        if F.get("part"):
            cu = d22c_frustum("d22c_cut%d_%s" % (k, F["part"]), F)
            d28e_cut_after(bpy.data.objects[F["part"]], cu)
        else:
            ob = d22c_frustum(F["name"], F, M(F["mat"]))
            if F.get("bevel"): add_bevel(ob, F["bevel"], 2)
            smooth(ob)
BUILD["d22c_proc"] = d22c_build_proc


# ---------------------------------------------------------------- Division 26 builder, part 1 agent (d26e)
def d26e_shadow_clear():
    """Materials flagged shadow_clear in specs.json let shadow rays pass (Light Path Is Shadow Ray mixes in a
    transparent BSDF), so a dial or lamp behind a clear crystal or lens stays lit while refractive caustics are off in
    the rig. Only the d26e_proc builder calls it, so no other item changes (Division 26e helper)."""
    for name, c in SPEC["materials"].items():
        if not c.get("shadow_clear"): continue
        m = bpy.data.materials.get(name)
        if not m: continue
        nt = m.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        lk = out.inputs["Surface"].links
        if not lk: continue
        src = lk[0].from_socket
        lp = nt.nodes.new("ShaderNodeLightPath")
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs["Fac"])
        nt.links.new(src, mx.inputs[1])
        nt.links.new(tr.outputs["BSDF"], mx.inputs[2])
        nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])

def d26e_build_proc():
    """Everything of d22c_build_proc from dims.site, then d26e_shadow_clear for materials flagged shadow_clear
    (Division 26e)."""
    d22c_build_proc()
    d26e_shadow_clear()
BUILD["d26e_proc"] = d26e_build_proc


# ---------------------------------------------------------------- Division 26 builder, part 1 remainder agent (d26f)
def d26f_yfrustum(name, F, m=None):
    """Closed solid between two rectangles facing the camera, centred on (x, z): w0 x h0 at y0 and w1 x h1 at y1, for a
    stamped plate with chamfered edges, a tapered lens or a drafted housing (Division 26f helper). Built with
    d22c_frustum and turned a quarter turn about X, so local z runs along -Y."""
    ob = d22c_frustum(name, {"x": F.get("x", 0.0), "y": F.get("z", 0.0), "w0": F["w0"], "d0": F["h0"], "z0": -F["y0"],
                             "w1": F["w1"], "d1": F["h1"], "z1": -F["y1"]}, m)
    ob.rotation_euler = (math.radians(90), 0, 0)
    return ob

def d26f_build_proc():
    """Everything of d26e_build_proc from dims.site, plus dims.site.yfrustums: solids between two rectangles facing
    the camera (d26f_yfrustum), each added in its own material, then dims.site.ycuts: cylinders or boxes (as
    dims.site.cuts) subtracted from a yfrustum part after its bevel (Division 26f)."""
    d26e_build_proc()
    rots = {"x": (0, math.radians(90), 0), "y": (math.radians(90), 0, 0), "z": (0, 0, 0)}
    S = D["site"]
    for F in S.get("yfrustums", []):
        ob = d26f_yfrustum(F["name"], F, M(F["mat"]))
        if F.get("bevel"): add_bevel(ob, F["bevel"], 2)
        smooth(ob)
    for k, C in enumerate(S.get("ycuts", [])):
        nm = "d26f_cut%d_%s" % (k, C["part"])
        if C.get("d"):
            cu = cyl(nm, C["d"]/2, C["len"], loc=tuple(C["loc"]), rot=rots[C.get("axis", "y")], verts=C.get("verts", 64))
        else:
            cu = box(nm, *C["size"], loc=tuple(C["loc"]))
        d28e_cut_after(bpy.data.objects[C["part"]], cu)
BUILD["d26f_proc"] = d26f_build_proc


BUILD[SPEC["builder"]]()
if SPEC.get("generic"):  # task C 2026-12-08: generic form sized to a published envelope, labelled in the render metadata
    scn.render.use_stamp_note = True
    scn.render.stamp_note_text = "GENERIC FORM sized to the published envelope " + SPEC["generic"].get("envelope_text", "")
    ROOT["generic"] = True
    print("GENERIC", KEY, SPEC["generic"].get("envelope_text", ""))

# ---------------------------------------------------------------- framing
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
pts = []
for ob in scn.objects:
    if ob.type in ("MESH", "FONT") and not ob.hide_render:
        ev = ob.evaluated_get(dg)
        pts += [ev.matrix_world @ Vector(c) for c in ev.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
ctr = (lo + hi) / 2; R = (hi - lo).length / 2
ROOT.location = -ctr; bpy.context.view_layer.update(); back_y = hi.y - ctr.y

# ---------------------------------------------------------------- one camera rig for every symbol
az, el = math.radians(RIG["az_deg"]), math.radians(RIG["el_deg"])
cd = bpy.data.cameras.new("cam"); cd.lens = RIG["lens_mm"]; cd.sensor_width = 36
cam = bpy.data.objects.new("cam", cd); scn.collection.objects.link(cam); scn.camera = cam
fov = 2*math.atan(18/cd.lens)
dist = R / math.sin(fov/2) * (RIG["fit_margin_turn"] if MODE == "turn" else RIG["fit_margin_hero"] if MODE == "hero" else RIG["fit_margin"])
dirv = Vector((math.sin(az)*math.cos(el), -math.cos(az)*math.cos(el), math.sin(el)))
cam.location = dirv * dist
cam.rotation_euler = (-dirv).to_track_quat("-Z", "Y").to_euler()
cd.clip_start = dist*0.01; cd.clip_end = dist*10

def area(name, pos, size, power, color=(1, 1, 1), sy=None):
    ld = bpy.data.lights.new(name, "AREA"); ld.shape = "RECTANGLE"; ld.size = size; ld.size_y = sy or size
    ld.energy = power; ld.color = color
    ob = bpy.data.objects.new(name, ld); scn.collection.objects.link(ob); ob.location = pos
    ob.rotation_euler = (-Vector(pos)).to_track_quat("-Z", "Y").to_euler(); return ob
k = R*R
for L in RIG["lights"]:  # positions, sizes and powers are multiples of the bounding radius R
    area(L["name"], tuple(v*R for v in L["pos"]), L["size"]*R, L["w"]*k, tuple(L["color"]), L.get("size_y", L["size"])*R)

w = bpy.data.worlds.new("studio"); scn.world = w; w.use_nodes = True
nt = w.node_tree; bg = nt.nodes["Background"]
tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ"); ramp = nt.nodes.new("ShaderNodeValToRGB")
for i, (pos, col) in enumerate(RIG["world_ramp"]):
    el = ramp.color_ramp.elements[i] if i < 2 else ramp.color_ramp.elements.new(pos)
    el.position = pos; el.color = (*col, 1)
mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bg.inputs["Color"]); bg.inputs["Strength"].default_value = RIG["world_str"]

def catcher(name, rot, loc):
    pm = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=R*8); bm.to_mesh(pm); bm.free()
    pc = bpy.data.objects.new(name, pm); scn.collection.objects.link(pc)
    pc.rotation_euler = rot; pc.location = loc; pc.is_shadow_catcher = True
    pc.visible_shadow = False; pc.visible_diffuse = False; pc.visible_glossy = False  # receive only, never block the rig
    return pc
floor_z = lo.z - ctr.z
if MODE == "hero":  # refined dark studio sweep: floor curving up into a backdrop, glossy enough for a soft reflection
    sm = bpy.data.meshes.new("sweep"); bm = bmesh.new(); prof = []
    rc = 3.0*R; yb = 7.0*R
    prof = [(-6*R, 0.0)] + [(yb - rc + rc*math.sin(a*math.pi/2/16), rc - rc*math.cos(a*math.pi/2/16)) for a in range(17)] + [(yb, 12*R)]
    va = [bm.verts.new((-14*R, y, z)) for y, z in prof]; vb = [bm.verts.new((14*R, y, z)) for y, z in prof]
    for i in range(len(prof) - 1): bm.faces.new((va[i], vb[i], vb[i+1], va[i+1]))
    bm.to_mesh(sm); bm.free()
    sw = bpy.data.objects.new("sweep", sm); scn.collection.objects.link(sw); sw.location = (0, 0, floor_z)
    for pl in sw.data.polygons: pl.use_smooth = True
    sw.data.materials.append(mat("sweep", RIG["sweep"]))
    # light linking: only the lights named in sweep_lights reach the sweep, so it falls off softly instead of
    # mirroring the big key and fill panels; every other light lights the product alone
    prod = bpy.data.collections.new("product_only"); scn.collection.children.link(prod)
    for ob in scn.objects:
        if ob.type in ("MESH", "FONT") and ob.name != "sweep": prod.objects.link(ob)
    for ob in scn.objects:
        if ob.type == "LIGHT" and ob.name not in RIG["sweep_lights"]: ob.light_linking.receiver_collection = prod
else:
    catcher("floor", (0, 0, 0), (0, 0, floor_z))   # clean contact shadow, stills and turntables
if MODE == "still":  # wall or ceiling plane the product mounts to (also hides parts inside the wall)
    mount_y = (0.0 - ctr.y) if SPEC.get("mount") == "plate" else back_y + 0.005
    catcher("wall", (math.radians(90), 0, 0), (0, mount_y, 0))
if MODE in ("still", "hero"):
    if RIG.get("dof_coc_px"):  # slight depth of field: blur of dof_coc_px pixels one radius behind focus
        f = cd.lens / 1000.0; s_ = dist; d_ = dist + R
        coc = RIG["dof_coc_px"] * 0.036 / RIG["still_px"]
        cd.dof.use_dof = True; cd.dof.focus_distance = s_
        cd.dof.aperture_fstop = max(f*f*R / (coc * d_ * (s_ - f)), 0.1)
        print("DOF fstop %.2f" % cd.dof.aperture_fstop)

r = scn.render; r.engine = "CYCLES"; r.film_transparent = MODE != "hero"
c = scn.cycles; c.device = "CPU"; c.use_denoising = True
# PC kit: use the GPU when Blender finds one (OptiX, CUDA, HIP or oneAPI), otherwise every CPU thread
if os.environ.get("SVG_KIT_GPU", "1") == "1":
    try:
        _cp = bpy.context.preferences.addons["cycles"].preferences
        for _t in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                _cp.compute_device_type = _t; _cp.get_devices()
                _gpus = [d for d in _cp.devices if d.type == _t]
                if _gpus:
                    for d in _cp.devices: d.use = d.type == _t
                    c.device = "GPU"; print("KIT device", _t, [d.name for d in _gpus]); break
            except Exception: pass
    except Exception as _e: print("KIT gpu probe failed", _e)
try: c.denoiser = "OPENIMAGEDENOISE"
except Exception as e: print("denoiser", e)
c.use_adaptive_sampling = True; c.adaptive_threshold = 0.02
c.max_bounces = 8; c.transmission_bounces = 8; c.glossy_bounces = 4; c.diffuse_bounces = 3
c.caustics_reflective = False; c.caustics_refractive = False; c.blur_glossy = 1.0; c.adaptive_threshold = RIG.get("adaptive", 0.02)
scn.view_settings.view_transform = "AgX"
try: scn.view_settings.look = RIG["look"]
except Exception as e: print("look", e)
scn.view_settings.exposure = float(os.environ.get("EXPO", RIG["exposure"]))
print("VIEW", scn.view_settings.view_transform, scn.view_settings.look, scn.view_settings.exposure)
r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGBA"
r.threads_mode = "AUTO"
os.makedirs(OUT, exist_ok=True)
if os.environ.get("PREVIEW"): RIG["still_px"] = 512; RIG["still_spp"] = int(os.environ.get("PSPP", 24))
print("DENOISER", c.use_denoising, getattr(c, "denoiser", "?"), "R=%.2f in" % R)
if MODE in ("still", "hero"):
    r.resolution_x = r.resolution_y = RIG["still_px"]; c.samples = RIG["still_spp"]
    if MODE == "hero": r.image_settings.color_mode = "RGB"
    name = KEY + ("-hero" if MODE == "hero" else "")
    r.filepath = os.path.join(OUT, name + ".part.png")
    t1 = time.time(); bpy.ops.render.render(write_still=True)
    os.replace(r.filepath, os.path.join(OUT, name + ".png"))
    print("TIMING %s %s build=%.1fs render=%.1fs" % (KEY, MODE, t1 - t0, time.time() - t1))
else:
    r.resolution_x = r.resolution_y = RIG["turn_px"]; c.samples = RIG["turn_spp"]
    N = RIG["turn_frames"]; t1 = time.time(); done = 0
    todo = [int(x) for x in argv[3].split(",")] if len(argv) > 3 and argv[3] else range(N)
    for f in todo:
        fp = os.path.join(OUT, "%s-f%02d.png" % (KEY, f))
        if os.path.exists(fp): continue
        u = f / N  # eased loop: lingers on the hero (front) view, sweeps faster round the back
        ROOT.rotation_euler = (0, 0, 2*math.pi*(u - RIG.get("turn_ease", 0.0)*math.sin(2*math.pi*u)/(2*math.pi)))
        ROOT.location = Vector((0, 0, 0)); bpy.context.view_layer.update()
        ROOT.location = -(ROOT.matrix_world.to_3x3() @ ctr)  # rotate about the product centre
        r.filepath = fp + ".part.png"; bpy.ops.render.render(write_still=True)
        os.replace(fp + ".part.png", fp); done += 1
    print("TIMING %s turn frames=%d render=%.1fs" % (KEY, done, time.time() - t1))
