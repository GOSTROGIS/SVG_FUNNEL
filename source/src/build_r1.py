# SlipCurve photoreal symbol pilot: procedural models, studio rig, Cycles render.
# Units: 1 Blender unit = 1 inch. Every product dimension comes from specs.json (sourced or measured).
# Constants in this file are rendering choices (bevel radius, samples, light rig), not product data.
# Usage: blender -b --factory-startup -P build.py -- <symbol-key> <still|turn> <outdir>
import bpy, bmesh, json, math, sys, os, time
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
KEY, MODE, OUT = argv[0], argv[1], argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
ALL = json.load(open(os.path.join(HERE, "specs.json")))
SPEC = ALL[KEY]; RIG = ALL["_rig"]
D = SPEC["dims"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
ROOT = bpy.data.objects.new("ROOT", None); scn.collection.objects.link(ROOT)

# ---------------------------------------------------------------- materials
def mat(name, c):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; p = nt.nodes["Principled BSDF"]
    rough = c.get("rough", 0.4)
    p.inputs["Base Color"].default_value = (*c["rgb"], 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = c.get("metal", 0.0)
    p.inputs["Coat Weight"].default_value = c.get("coat", 0.0)
    p.inputs["Coat Roughness"].default_value = 0.08
    if c.get("sss"):
        p.inputs["Subsurface Weight"].default_value = c["sss"]
        p.inputs["Subsurface Radius"].default_value = (0.06, 0.06, 0.05)
    if c.get("trans"):
        p.inputs["Transmission Weight"].default_value = c["trans"]
    if c.get("emit"):
        p.inputs["Emission Color"].default_value = (*c["emit"], 1)
        p.inputs["Emission Strength"].default_value = c.get("emit_str", 1.0)
    nz_amt = c.get("noise", 0.0)
    if nz_amt:  # micro-variation: galvanising spangle or enamel orange-peel
        tc = nt.nodes.new("ShaderNodeTexCoord"); nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = c.get("noise_scale", 3.0); nz.inputs["Detail"].default_value = 6
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = max(rough - nz_amt, 0); mr.inputs["To Max"].default_value = rough + nz_amt
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], p.inputs["Roughness"])
        bm = nt.nodes.new("ShaderNodeBump"); bm.inputs["Strength"].default_value = nz_amt * 0.5
        bm.inputs["Distance"].default_value = 0.002
        nt.links.new(nz.outputs["Fac"], bm.inputs["Height"]); nt.links.new(bm.outputs["Normal"], p.inputs["Normal"])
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
    text("off", "OFF", T["w_tip"]*0.42, (0, -L*0.62, -T["thick"]/2 - 0.0035), INK, depth=0.002,
         rot=(math.radians(180), 0, 0), parent=piv)

def build_discf():
    E = D["encl"]; G = M("ansi49_enamel"); DG = M("handle_dark"); GV = M("steel_zinc")
    w, h, d = E["w"], E["h"], E["d"]
    bx = box("encl", w, d, h, loc=(0, d/2, 0), m=G, bevel=0.09, seg=4)
    cut(bx, box("seam", w + 0.4, 0.03, h + 0.4, loc=(0, E["cover_t"], 0)))
    for i, x in enumerate(E["ko_x"]):
        for zf in (h/2, -h/2):
            for r, dep in ((E["ko_d"][1]/2, 0.035), (E["ko_d"][0]/2, 0.07)):
                cut(bx, cyl("ko%d%.0f%.2f" % (i, zf, r), r + 0.02, dep, loc=(x, d/2, zf)))
                cut(bx, cyl("ki%d%.0f%.2f" % (i, zf, r), r, dep*2.4, loc=(x, d/2, zf)))
    H = E["handle"]
    cyl("hub", H["hub_r"], 0.3, loc=(w/2 + 0.12, d*0.45, H["z"]), rot=(0, math.radians(90), 0), m=DG, bevel=0.04)
    piv = bpy.data.objects.new("hpiv", None); link(piv); piv.location = (w/2 + 0.22, d*0.45, H["z"])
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

BUILD = {"recep": build_recep, "gfci": build_gfci, "switch": build_switch, "discf": build_discf,
         "panel": build_panel, "troffer": build_troffer}
t0 = time.time()
BUILD[SPEC["builder"]]()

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
dist = R / math.sin(fov/2) * (RIG["fit_margin_turn"] if MODE == "turn" else RIG["fit_margin"])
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
area("key", (-2.6*R, -3.8*R, 3.5*R), 2.4*R, RIG["key_w"]*k, (1.0, 0.97, 0.93))
area("fill", (3.2*R, -1.8*R, 0.6*R), 3.0*R, RIG["fill_w"]*k, (0.92, 0.96, 1.0))
area("rim", (1.4*R, 2.8*R, 2.8*R), 1.2*R, RIG["rim_w"]*k, (1, 1, 1), 3.0*R)
area("top", (0, -0.6*R, 3.4*R), 2.4*R, RIG["top_w"]*k)

w = bpy.data.worlds.new("studio"); scn.world = w; w.use_nodes = True
nt = w.node_tree; bg = nt.nodes["Background"]
tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ"); ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.35; ramp.color_ramp.elements[0].color = (0.015, 0.016, 0.018, 1)
ramp.color_ramp.elements[1].position = 0.8; ramp.color_ramp.elements[1].color = (0.55, 0.57, 0.6, 1)
mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bg.inputs["Color"]); bg.inputs["Strength"].default_value = RIG["world_str"]

if MODE == "still":  # contact-shadow catcher: the wall or ceiling plane the product mounts to
    pm = bpy.data.meshes.new("catch"); bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=R*6); bm.to_mesh(pm); bm.free()
    pc = bpy.data.objects.new("catch", pm); scn.collection.objects.link(pc)
    mount_y = (0.0 - ctr.y) if SPEC.get("mount") == "plate" else back_y + 0.005
    pc.rotation_euler = (math.radians(90), 0, 0); pc.location = (0, mount_y, 0)
    pc.is_shadow_catcher = True

r = scn.render; r.engine = "CYCLES"; r.film_transparent = True
c = scn.cycles; c.device = "CPU"; c.use_denoising = True
try: c.denoiser = "OPENIMAGEDENOISE"
except Exception as e: print("denoiser", e)
c.use_adaptive_sampling = True; c.adaptive_threshold = 0.02
c.max_bounces = 8; c.transmission_bounces = 8; c.glossy_bounces = 4; c.diffuse_bounces = 3
c.caustics_reflective = False; c.caustics_refractive = False; c.blur_glossy = 1.0
scn.view_settings.view_transform = "AgX"
try: scn.view_settings.look = "AgX - Medium High Contrast"
except Exception as e: print("look", e)
scn.view_settings.exposure = RIG["exposure"]
r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGBA"
r.threads_mode = "FIXED"; r.threads = 2
os.makedirs(OUT, exist_ok=True)
if os.environ.get("PREVIEW"): RIG["still_px"] = 512; RIG["still_spp"] = 24
print("DENOISER", c.use_denoising, getattr(c, "denoiser", "?"), "R=%.2f in" % R)
if MODE == "still":
    r.resolution_x = r.resolution_y = RIG["still_px"]; c.samples = RIG["still_spp"]
    r.filepath = os.path.join(OUT, KEY + ".png")
    t1 = time.time(); bpy.ops.render.render(write_still=True)
    print("TIMING %s still build=%.1fs render=%.1fs" % (KEY, t1 - t0, time.time() - t1))
else:
    r.resolution_x = r.resolution_y = RIG["turn_px"]; c.samples = RIG["turn_spp"]
    N = RIG["turn_frames"]; t1 = time.time()
    for f in range(N):
        ROOT.rotation_euler = (0, 0, 2*math.pi*f/N)
        ROOT.location = Vector((0, 0, 0)); bpy.context.view_layer.update()
        # rotate about the product centre: offset after rotation
        ROOT.location = -(ROOT.matrix_world.to_3x3() @ ctr)
        r.filepath = os.path.join(OUT, "%s_%02d.png" % (KEY, f))
        bpy.ops.render.render(write_still=True)
    print("TIMING %s turn frames=%d render=%.1fs" % (KEY, N, time.time() - t1))
