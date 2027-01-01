"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --dry]
(Blender 5.x), after python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the plate, 1280 x 628, RGBA on a
transparent film with the pedal's own shadow), desk.png (--desk: the butcher-block desk alone under the same lights),
anchors.json (where every live control sits on the screen), the KICK toggle patches (tog_kick_<0|1>.png) and the
treadle frames (tread_00.png ...: the treadle rocked from heel-down to toe-down, each a patch of whole screen pixels).
All geometry, materials and lighting are original. Positions are in inches (face_geom.py).
Same route as Junkz 0.2.0 and Howlz 0.2.0 (handbook references/pedal-3d-process.md).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

DRAFT = "--draft" in sys.argv
DESK = "--desk" in sys.argv          # the desk alone (desk.png)
DRY = "--dry" in sys.argv            # print the framing, render nothing
NFRAMES = 33
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 220
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Dim studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.17, 0.17, 0.18, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.30
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def printed(name, image, rough, coat, fac_from=0.55, fac_to=0.90, plain=None):
    """A lacquered material that takes its colour from a flat print projected straight down in Object coordinates, only
    where the normal points up; the walls and bevels stay the plain enamel colour."""
    m = material(name, plain or (0.5, 0.5, 0.5), 0.0, rough, coat)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / image["w"], 1.0 / image["l"], 1)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(OUT / image["file"]))
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    top = nt.nodes.new("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = fac_from
    top.inputs["From Max"].default_value = fac_to
    mixc = nt.nodes.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    mixc.inputs["A"].default_value = (*(plain or (0.5, 0.5, 0.5)), 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    nt.links.new(top.outputs["Result"], mixc.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mixc.inputs["B"])
    nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
    return m


RED = srgb((172, 24, 32))
chrome = material("Chrome", (0.86, 0.86, 0.86), 1.0, 0.08)
nickel = material("Satin nickel", (0.62, 0.62, 0.61), 1.0, 0.30)
black = material("Satin black knob", (0.012, 0.012, 0.013), 0.0, 0.32, 0.25)
screwm = material("Black oxide screw", (0.05, 0.05, 0.055), 0.8, 0.35)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
led_dark = material("Unlit LED lens", srgb((92, 8, 10)), 0.0, 0.10, 0.9)
enamel = printed("Red enamel", dict(file="face.png", w=G.PED_W, l=G.PED_L), 0.34, 0.85, plain=RED)
pad = printed("Treadle pad", dict(file="treadle.png", w=G.TREADLE_W * G.UNIT, l=G.TREADLE_L * G.UNIT), 0.24, 0.72,
              plain=srgb((18, 18, 20)))


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, knurl=0, depth=0.0, seg=240):
    """A turned part from (z, r, knurl weight) rings; knurl > 0 cuts that many fine ribs where the weight is 1."""
    bm = bmesh.new()
    loops = []
    for zf, rf, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rib = 1.0 - depth * kw * (0.5 - 0.5 * math.cos(knurl * a)) if knurl else 1.0
            r = rf * rib
            loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    cap = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def knob_profile(R, h):
    """The pedal's knob: a knurled skirt, a short plain shoulder, a gently chamfered flat top."""
    return [(0.00, 0.97 * R, 1.0), (0.02 * h, R, 1.0), (0.72 * h, R, 1.0), (0.78 * h, 0.985 * R, 0.4), (0.90 * h, 0.95 * R, 0.0),
            (0.96 * h, 0.90 * R, 0.0), (0.99 * h, 0.84 * R, 0.0), (h, 0.78 * R, 0.0), (h, 0.0001, 0.0)]


H = G.PED_H
U = G.UNIT
# the desk: an oiled butcher-block top (tools/desk_wood.py draws the colour and the relief, 192 px per inch).
# Under the pedal it is the shadow catcher, so the plate carries the pedal's real shadow and the wood's warm bounce;
# with --desk it is rendered by itself, as the page background.
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, 5.4
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")       # pores and seams stay matt, the sanded wood takes the oil
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK
body = box("Lacquered box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), enamel, 0)
# the treadle pocket
tcx, tcy = G.model_xy(*G.TREADLE_C)
pw, pl = (G.TREADLE_W + 2 * G.POCKET_PAD) * U, (G.TREADLE_L + 2 * G.POCKET_PAD) * U
POCKET_FLOOR = 0.25
bpy.ops.mesh.primitive_cube_add(size=1, location=(tcx, tcy, POCKET_FLOOR + 1.0))
cutter = bpy.context.object
cutter.dimensions = (pw, pl, 2.0)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
bm_ = body.modifiers.new("Pocket", "BOOLEAN")
bm_.operation = "DIFFERENCE"
bm_.object = cutter
bm_.solver = "EXACT"
cutter.hide_render = True
cutter.hide_viewport = True
bev = body.modifiers.new("Rolled edge", "BEVEL")
bev.width = 0.10
bev.segments = 12
bev.limit_method = "ANGLE"
nrm = body.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
nrm.keep_sharp = True
box("Pocket floor", (tcx, tcy, POCKET_FLOOR + 0.012), (pw - 0.01, pl - 0.01, 0.02), rubber, 0)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.03, G.PED_L - 0.03, 0.05), rubber, 0.01)

# the treadle: a chrome bezel, the black pad with its printed top, on an axle across the pocket
axle_y = tcy + G.TREADLE_L * U / 2 - G.AXLE_FRAC * G.TREADLE_L * U
axle_z = G.TREADLE_TOP - G.TREADLE_T / 2
bpy.ops.object.empty_add(type="PLAIN_AXES", location=(tcx, axle_y, axle_z))
axle = bpy.context.object
axle.name = "Treadle axle"
bpy.context.view_layer.update()
parts = []
rim = box("Treadle bezel", (tcx, tcy, G.TREADLE_TOP - 0.115), ((G.TREADLE_W + 5) * U, (G.TREADLE_L + 5) * U, 0.20), chrome, 0.04, 6)
padobj = box("Treadle pad", (tcx, tcy, G.TREADLE_TOP - G.TREADLE_T / 2), (G.TREADLE_W * U, G.TREADLE_L * U, G.TREADLE_T), pad, 0.045, 6)
under = box("Treadle underside", (tcx, tcy, G.TREADLE_TOP - G.TREADLE_T + 0.02), ((G.TREADLE_W - 6) * U, (G.TREADLE_L - 6) * U, 0.12), rubber, 0.02)
for o in (rim, padobj, under):
    o.parent = axle
    o.matrix_parent_inverse = axle.matrix_world.inverted()
for sgn in (-1, 1):                                    # the axle bolts, in the pocket walls
    cyl("Axle bolt", (tcx + sgn * (G.TREADLE_W / 2 + G.POCKET_PAD - 1) * U, axle_y, axle_z), 0.11, 0.05, nickel, (0, math.pi / 2, 0), 0.01, 48)


def set_treadle(v):
    """v = 0 heel down (toe up) .. 1 toe down."""
    axle.rotation_euler = (-math.radians(G.TILT_DEG) * (v - 0.5) * 2.0, 0, 0)
    bpy.context.view_layer.update()


set_treadle(0.5)

anchors = {"knobs": {}}


def knob_anchor(name, x, y, z, r):
    anchors["knobs"][name] = dict(c=(x, y, z), ex=(x + r, y, z), ey=(x, y + r, z), ez=(x, y, z - r))


def pot(name, uv, R_units, hknob, base_z=0.0):
    R = R_units * U
    x, y = G.model_xy(*uv)
    cyl("Pot nut", (x, y, H + 0.012), R * 0.70, 0.024, nickel, bevel=0.004, n=6)
    lathe(name, x, y, H + 0.03, knob_profile(R, hknob), black, knurl=56, depth=0.035)
    knob_anchor(name, x, y, H + 0.03 + hknob, R)


pot("Mode", G.MODE, G.KNOB_R["Mode"], 0.62)
pot("Mix", G.MIX, G.KNOB_R["Mix"], 0.42)
pot("Tone", G.TONE, G.KNOB_R["Tone"], 0.42)

# footswitch: washer, hex nut, threaded bushing, the plunger
fx, fy = G.model_xy(*G.FS)
cyl("Switch washer", (fx, fy, H + 0.010), 0.40, 0.020, nickel, bevel=0.004)
o = cyl("Switch nut", (fx, fy, H + 0.062), 0.37, 0.084, chrome, bevel=0.015, n=6)
o.rotation_euler = (0, 0, math.radians(21))
cyl("Switch bushing", (fx, fy, H + 0.15), 0.28, 0.12, chrome, bevel=0.013)
cyl("Switch plunger", (fx, fy, H + 0.29), 0.23, 0.22, chrome, bevel=0.044)

# the KICK mini toggle's nut and bushing (its bat is rendered per position below)
kx, ky = G.model_xy(*G.KICK)
cyl("Toggle washer", (kx, ky, H + 0.006), 0.145, 0.012, nickel, bevel=0.003)
cyl("Toggle nut", (kx, ky, H + 0.030), 0.125, 0.040, chrome, bevel=0.008, n=6)
cyl("Toggle bushing", (kx, ky, H + 0.078), 0.078, 0.060, chrome, bevel=0.010)
cyl("Toggle well", (kx, ky, H + 0.109), 0.048, 0.006, rubber, bevel=0)

# the pitch ladder's lamps (unlit lenses in a dark bezel) and the ENGAGE lamp (a bigger lens, chrome bezel)
for (u, v) in G.LADDER:
    lx, ly = G.model_xy(u, v)
    cyl("Lamp bezel", (lx, ly, H + 0.008), G.LED_R * U * 1.35, 0.016, nickel, bevel=0.005, n=48)
    cyl("Lamp", (lx, ly, H + 0.022), G.LED_R * U, 0.028, led_dark, bevel=0.012, n=48)
ex_, ey_ = G.model_xy(*G.ENGAGE_LAMP)
cyl("Engage bezel", (ex_, ey_, H + 0.014), G.LED_R * U * 1.7, 0.028, chrome, bevel=0.009, n=48)
cyl("Engage lens", (ex_, ey_, H + 0.034), G.LED_R * U * 1.25, 0.030, led_dark, bevel=0.012, n=48)

# corner screws: black oxide pan heads with a cross
for (u, v) in G.SCREWS:
    sx, sy = G.model_xy(u, v)
    cyl("Screw", (sx, sy, H + 0.018), 0.085, 0.036, screwm, bevel=0.016, n=48)
    for rot in (0, math.pi / 2):
        b = box("Screw slot", (sx, sy, H + 0.036), (0.11, 0.022, 0.02), rubber, 0.002)
        b.rotation_euler = (0, 0, rot + 0.5)

# jacks on both sides
jx, jy = G.model_xy(0, G.JACK_V)
for side in (-1, 1):
    px = side * G.PED_W / 2
    rot = (0, math.pi / 2, 0)
    cyl("Jack washer", (px + side * 0.008, jy, 0.62), 0.255, 0.016, rubber, rot, bevel=0.004)
    cyl("Jack nut", (px + side * 0.045, jy, 0.62), 0.225, 0.055, nickel, rot, bevel=0.012, n=6)
    cyl("Jack sleeve", (px + side * 0.105, jy, 0.62), 0.160, 0.075, nickel, rot, bevel=0.012)
    cyl("Jack bore", (px + side * 0.144, jy, 0.62), 0.105, 0.004, rubber, rot, bevel=0)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-8.5, 3.0, 13), 2300, (1.0, 0.97, 0.93), 9, 6)
area("Front fill", (1.5, -12, 8), 650, (1.0, 0.98, 0.96), 10, 4)
area("Right edge", (11, 1, 6), 800, (0.82, 0.90, 1.0), 5, 8)
area("Back strip", (0, 12, 8), 700, (1.0, 0.92, 0.82), 11, 1.5)
area("Overhead reflector", (0, 9.0, 25.0), 1700, (1.0, 1.0, 1.0), 20, 16, aim=(0, 0, 0))

# camera: in front of and above the pedal, the pedal framed on the left of the screen
TILT = math.radians(15)
DIST = 31.05                          # the pedal at 95 %, wood round it (0.2.1)
target = Vector((0, -0.02, H * 0.60))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = 70
cam.data.shift_x = 0.3445
cam.data.shift_y = -0.0023
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors["knobs"].items()}}
layout["ladder"] = [pixel((*G.model_xy(u, v), H + 0.04)) for (u, v) in G.LADDER]
layout["led_r"] = round(pixel((G.model_xy(*G.LADDER[0])[0] + G.LED_R * U, G.model_xy(*G.LADDER[0])[1], H))[0] - layout["ladder"][0][0], 2)
layout["engage_lamp"] = dict(c=pixel((ex_, ey_, H + 0.06)),
                             r=round(pixel((ex_ + G.LED_R * U * 1.25, ey_, H + 0.05))[0] - pixel((ex_, ey_, H + 0.05))[0], 2))
layout["footswitch"] = dict(c=pixel((fx, fy, H + 0.25)), top=pixel((fx, fy + 0.40, H + 0.40)), bottom=pixel((fx, fy - 0.41, H)),
                            left=pixel((fx - 0.44, fy, H + 0.1)), right=pixel((fx + 0.44, fy, H + 0.1)))
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
PATCH = (50, 72)                      # clear of the ladder and of the ENGAGE lamp
c = pixel((kx, ky, H + 0.16))
gx, gy = round(c[0]), round(c[1])
layout["toggles"] = {"Kick": dict(c=c, patch=[gx - PATCH[0] // 2, gy - PATCH[1] // 2, PATCH[0], PATCH[1]])}

# the treadle's patch: every pixel the treadle (or its shadow) can touch, over all positions
pts = []
for v in (0.0, 0.5, 1.0):
    set_treadle(v)
    for sx_ in (-1, 1):
        for sy_ in (-1, 1):
            for z_ in (-0.50, 0.0, 0.14):
                loc = axle.matrix_world @ Vector((sx_ * (G.TREADLE_W / 2 + 3) * U, tcy - axle_y + sy_ * (G.TREADLE_L / 2 + 3) * U, G.TREADLE_TOP - axle_z + z_))
                pts.append(pixel(loc))
set_treadle(0.5)
MARGIN = 20                           # 33 frames of this stay under 12 MB decoded
tx0 = max(0, int(min(p[0] for p in pts)) - MARGIN)
ty0 = max(0, int(min(p[1] for p in pts)) - MARGIN)
tx1 = min(SW, int(max(p[0] for p in pts)) + MARGIN)
ty1 = min(SH, int(max(p[1] for p in pts)) + MARGIN)
layout["treadle"] = dict(patch=[tx0, ty0, tx1 - tx0, ty1 - ty0], frames=NFRAMES)
print("BOX", layout["box"], "TREADLE", layout["treadle"]["patch"])
if DRY:
    sys.exit(0)
if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
    scene.render.filepath = str(OUT / ("desk_draft.png" if DRAFT else "desk.png"))
    bpy.ops.render.render(write_still=True)
    sys.exit(0)
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)


def bat(tx, ty, ang):
    """The toggle's bat, leaning toward the top of the pedal (ang > 0, ON) or toward the player (ang < 0)."""
    pivot = Vector((tx, ty, H + 0.090))
    d = Vector((0, math.sin(ang), math.cos(ang)))
    rot = (-ang, 0, 0)
    a = cyl("Toggle bat", pivot + 0.15 * d, 0.034, 0.30, chrome, rot, 0.028, 48)
    b = cyl("Toggle bat root", pivot + 0.01 * d, 0.050, 0.05, chrome, rot, 0.018, 48)
    return a, b


def border(x0, y0, w, h):
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x = (x0 + 0.01) / SW
    scene.render.border_max_x = (x0 + w + 0.01) / SW
    scene.render.border_min_y = (SH - y0 - h + 0.01) / SH
    scene.render.border_max_y = (SH - y0 + 0.01) / SH


if DRAFT:
    objs = bat(kx, ky, 0.42)
    set_treadle(0.0)
    scene.render.filepath = str(OUT / "pedal_draft_extreme.png")
    bpy.ops.render.render(write_still=True)
else:
    border(*layout["toggles"]["Kick"]["patch"])
    for pos, ang in enumerate((-0.42, 0.42)):
        objs = bat(kx, ky, ang)
        scene.render.filepath = str(OUT / ("tog_kick_%d.png" % pos))
        bpy.ops.render.render(write_still=True)
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
    border(*layout["treadle"]["patch"])
    for i in range(NFRAMES):
        set_treadle(i / (NFRAMES - 1))
        scene.render.filepath = str(OUT / ("tread_%02d.png" % i))
        bpy.ops.render.render(write_still=True)
