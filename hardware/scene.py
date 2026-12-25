"""Photorealistic product scene (Cycles) around the printable Zopf housings.

    blender --background --factory-startup --python hardware/scene.py

Writes hardware/zopf_scene.blend and renders hardware/render_*.png.
Units are mm. The printed parts come straight from housings.py; everything
else here (components, cable, table) is for pictures only, not for printing.

Animation controls: select "Servo unit" or "Main unit" and change the custom
property "explode" (0 = closed, 1 = open). "Servo horn" rotates around Z.
"""
import importlib.util
import math
import os
import random

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("housings", os.path.join(HERE, "housings.py"))
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)
_spec = importlib.util.spec_from_file_location("hair", os.path.join(HERE, "hair.py"))
HAIR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(HAIR)
SCENE, SCENE_ACTION = "Zopf Studio", "Zopf Action"
CABLE_LENGTH = 1000.0
SLOGAN = ("NEVER", "STOP", "MOVING")
ACCENT = (.62, 1.0, .02)           # neon yellow-green, the only colour besides black
FPS = 25
# Same movement as Sport mode in src/main.cpp: 120 degree sweep, then 100 + 100 ms rest
SWEEP_S, REST_S, SWING_DEG = .340, .200, 60
# The film: button press -> LED on -> tail starts -> slogan, word by word (frame numbers)
PRESS, START, WORDS, FILM = 30, 36, (92, 104, 116), 240
ACTION_FRAME = 162                 # best looking moment for the still picture


# --- Materials ---------------------------------------------------------------
def mat(name, color, rough=0.4, metal=0.0, bevel=0.25, coat=0.0, trans=0.0, layers=False, sss=0.0):
    m = bpy.data.materials.new("zs " + name)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Transmission Weight"].default_value = trans
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (1.2, 0.8, 0.6)
        b.inputs["Subsurface Scale"].default_value = 1.0
    m.diffuse_color = (*color, 1)
    normal = None
    if bevel:  # rounds sharp edges at render time, geometry stays exact
        bev = nt.nodes.new("ShaderNodeBevel")
        bev.samples = 4
        bev.inputs["Radius"].default_value = bevel
        normal = bev.outputs["Normal"]
    if layers:  # 0.2 mm FDM layer lines plus slight unevenness
        co = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(co.outputs["Object"], sep.inputs[0])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = 2 * math.pi / 0.2
        nt.links.new(sep.outputs["Z"], mul.inputs[0])
        sin = nt.nodes.new("ShaderNodeMath")
        sin.operation = "SINE"
        nt.links.new(mul.outputs[0], sin.inputs[0])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.25
        bump.inputs["Distance"].default_value = 0.02
        nt.links.new(sin.outputs[0], bump.inputs["Height"])
        nt.links.new(normal, bump.inputs["Normal"])
        normal = bump.outputs["Normal"]
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 0.6
        nt.links.new(co.outputs["Object"], noise.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeMapRange")
        ramp.inputs["To Min"].default_value = rough - 0.07
        ramp.inputs["To Max"].default_value = rough + 0.07
        nt.links.new(noise.outputs[0], ramp.inputs["Value"])
        nt.links.new(ramp.outputs["Result"], b.inputs["Roughness"])
    if normal:
        nt.links.new(normal, b.inputs["Normal"])
    return m


def glow(name, color, strength):
    m = bpy.data.materials.new("zs " + name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Emission Color"].default_value = (*color, 1)
    b.inputs["Emission Strength"].default_value = strength
    m.diffuse_color = (*color, 1)
    return m


def materials():
    return {
        "body": mat("print body", (.011, .011, .012), .42, bevel=.4, layers=True),
        "lid": mat("print lid", (.011, .011, .012), .34, bevel=.4, layers=True),
        "black": mat("black plastic", (.012, .012, .014), .35),
        "satin": mat("satin black", (.02, .02, .022), .55),
        "nylon": mat("white parts", (.75, .75, .73), .35),
        "arm": mat("servo arm black", (.014, .014, .015), .3),
        "screw": mat("black steel", (.09, .09, .095), .26, 1.0, bevel=.1),
        "metal": mat("steel", (.72, .72, .74), .22, 1.0, bevel=.1),
        "brass": mat("brass", (.83, .60, .27), .28, 1.0, bevel=.1),
        "solder": mat("solder", (.75, .75, .77), .3, 1.0, bevel=0),
        "copper": mat("pads", (.80, .55, .25), .35, 1.0, bevel=0),
        "pcb": mat("blue pcb", (.005, .06, .22), .3, coat=.6, bevel=.1),
        "perf": mat("green perfboard", (.02, .16, .06), .45, coat=.3, bevel=.1),
        "pads": mat("pcb pads", (.83, .62, .28), .28, 1.0, bevel=0),
        "silk": mat("pcb silkscreen", (.85, .85, .83), .6, bevel=0),
        "mask": mat("pcb solder mask", (.008, .009, .010), .30, bevel=0, coat=.5),
        "fr4": mat("pcb core", (.05, .05, .035), .6, bevel=0),
        "resistor": mat("resistor", (.62, .44, .25), .4, bevel=0, coat=.3),
        "hole": mat("holes", (.004, .004, .004), .9, bevel=0),
        "chip": mat("chip", (.018, .018, .02), .6, bevel=.05),
        "ptc": mat("ptc yellow", (.80, .42, .02), .35, coat=.5, bevel=.5),
        "sleeve": mat("capacitor sleeve", (.01, .025, .11), .3, coat=.4),
        "stripe": mat("stripe", (.65, .70, .78), .4, bevel=0),
        "cell": mat("cell wrap", (.012, .012, .014), .25, coat=.7),
        "cell2": mat("cell wrap accent", ACCENT, .3, coat=.6),
        "red": mat("wire red", (.62, .015, .01), .4, bevel=0),
        "dark": mat("wire black", (.015, .015, .016), .45, bevel=0),
        "white": mat("wire white", (.78, .78, .76), .4, bevel=0),
        "orange": mat("wire orange", (.80, .20, .01), .4, bevel=0),
        "brown": mat("wire brown", (.12, .035, .012), .4, bevel=0),
        "jacket": mat("cable jacket", (.02, .02, .021), .42, bevel=0),
        "label": mat("servo label", (.16, .03, .24), .3, coat=.5, bevel=0),
        "table": mat("backdrop", (.016, .017, .02), .30, bevel=0),
        "glow": glow("neon", ACCENT, 2.4),
        "led_on": glow("led on", ACCENT, 9),
        "led_off": mat("led off", (.10, .17, .02), .12, bevel=0, coat=.8),
        "title": glow("title", (1, 1, 1), .75),
        "title2": glow("title accent", ACCENT, .85),
        "hair": HAIR.hair_material(mat),
        "scalp": mat("scalp under hair", (.02, .01, .006), .7, bevel=0),
        "skin": HAIR.skin_material(mat),
        "shirt": HAIR.cloth_material(mat),
        "tie": mat("hair tie", (.008, .008, .009), .6, bevel=0),
    }


# --- Object helpers ------------------------------------------------------------
class Kit:
    def __init__(self, sc, mats):
        self.sc, self.m, self.col, self.parent = sc, mats, None, None

    def collection(self, name):
        self.col = bpy.data.collections.new(name)
        self.sc.collection.children.link(self.col)

    def add(self, obj, parent=None):
        self.col.objects.link(obj)
        obj.parent = parent or self.parent
        return obj

    def empty(self, name, parent=None):
        e = bpy.data.objects.new(name, None)
        e.empty_display_size = 6
        return self.add(e, parent)

    def solid(self, name, material, *solids, at=None, rot=None, parent=None):
        """One object from several closed bmeshes (joined, not fused)."""
        import bmesh
        out = bmesh.new()
        for s in solids:
            tmp = bpy.data.meshes.new("tmp")
            s.to_mesh(tmp)
            s.free()
            out.from_mesh(tmp)
            bpy.data.meshes.remove(tmp)
        bmesh.ops.recalc_face_normals(out, faces=out.faces)
        me = bpy.data.meshes.new(name)
        out.to_mesh(me)
        out.free()
        smooth(me)
        me.materials.append(self.m[material])
        o = bpy.data.objects.new(name, me)
        if at:
            o.location = at
        if rot:
            o.rotation_euler = rot
        return self.add(o, parent)

    def wire(self, name, material, points, radius, parent=None, cyclic=False):
        """Smooth round wire through the points."""
        cu = bpy.data.curves.new(name, "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth, cu.bevel_resolution, cu.resolution_u = radius, 5, 16
        cu.use_fill_caps = True
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(len(points) - 1)
        for bp, p in zip(sp.bezier_points, points):
            bp.co = p
            bp.handle_left_type = bp.handle_right_type = "AUTO"
        sp.use_cyclic_u = cyclic
        cu.materials.append(self.m[material])
        return self.add(bpy.data.objects.new(name, cu), parent)

    def text(self, name, material, body, size, at, rot=(0, 0, 0), parent=None):
        cu = bpy.data.curves.new(name, "FONT")
        cu.body, cu.size, cu.align_x, cu.align_y = body, size, "CENTER", "CENTER"
        cu.materials.append(self.m[material])
        o = self.add(bpy.data.objects.new(name, cu), parent)
        o.location, o.rotation_euler = at, rot
        return o


def smooth(mesh):
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.set_sharp_from_angle(angle=math.radians(32))


def lathe(profile, n=32):
    """Closed solid of revolution from (radius, z) points, bottom to top."""
    import bmesh
    bm = bmesh.new()
    rings = [[bm.verts.new((r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)) for i in range(n)]
             for r, z in profile]
    bm.faces.new(reversed(rings[0]))
    bm.faces.new(rings[-1])
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    return bm


def drive(obj, axis, unit, factor):
    """Offset obj by factor mm along axis when unit["explode"] goes 0 -> 1."""
    d = obj.driver_add("delta_location", axis).driver
    v = d.variables.new()
    v.name, v.targets[0].id, v.targets[0].data_path = "e", unit, '["explode"]'
    d.expression = f"e * {factor}"


def screw(k, name, x, y, z, d, length, parent):
    """Pan head screw, head underside at z."""
    o = k.solid(name, "screw", H.cyl(0, 0, 0, d * .62, d * 1.85, 32), H.cyl(0, 0, -length, 0.1, d, 24),
                at=(x, y, z), parent=parent)
    r = d * .62
    k.solid(name + " cross", "hole", H.box(-r, r, -.17 * d, .17 * d, r - .1, r + .03),
            H.box(-.17 * d, .17 * d, -r, r, r - .1, r + .03), parent=o)
    return o


# --- JST SM connector (plug sits in the panel, mating direction is -Y) ---------
def jst_plug(k, parent):
    k.solid("JST SM plug", "black",
            H.box(-5.25, 5.25, 0, 2.4, -3.7, 3.7),
            H.box(-4.0, 4.0, -9.3, 0.1, -2.5, 2.5),
            H.box(-1.9, 1.9, -5, 0.1, 2.4, 3.9), parent=parent)


def jst_receptacle(k, parent):
    k.solid("JST SM receptacle", "black",
            H.box(-5.25, 5.25, -10.6, -2.4, -3.75, 3.75),
            H.box(-4.0, 4.0, -20.4, -10.5, -2.75, 2.75),
            H.box(-1.7, 1.7, -17.5, -3.0, 4.3, 5.1),
            H.box(-1.7, 1.7, -8.5, -6.5, 3.6, 4.5),
            *[H.box(-1.7, 1.7, -17.4 + i, -17.0 + i, 5.0, 5.35) for i in range(4)], parent=parent)
    k.solid("Receptacle contacts", "metal",
            *[H.box(x - .8, x + .8, -20.6, -19, -.8, .8) for x in (-2.5, 0, 2.5)], parent=parent)


# --- Units ----------------------------------------------------------------------
def printed(k, builder, name, material, parent):
    o = builder(k.col, k.sc)
    o.name = name
    o.parent = parent
    smooth(o.data)
    o.data.materials.clear()
    o.data.materials.append(k.m[material])
    return o


def pcb_model(k, parent):
    """The real board, exported from KiCad:
    kicad-cli pcb export glb --board-only --include-tracks --include-pads --include-zones
        --include-silkscreen --include-soldermask -o zopf_board.glb zopf.kicad_pcb"""
    before = set(bpy.data.objects)
    mats = set(bpy.data.materials)
    window = bpy.context.window
    old_scene = window.scene
    window.scene = k.sc
    bpy.ops.import_scene.gltf(filepath=os.path.join(HERE, "pcb", "zopf_board.glb"))
    k.sc.view_layers[0].update()
    window.scene = old_scene
    new = [o for o in bpy.data.objects if o not in before]
    look = {"mat_0": "copper", "mat_1": "pads", "mat_2": "silk", "mat_3": "silk", "mat_4": "mask", "mat_5": "mask", "mat_6": "fr4"}
    place = Matrix.Translation((-100, 125, 0))   # board corner to the origin (the importer already converts to mm)
    keep = []
    for o in new:
        if o.type == "MESH":
            me = o.data
            me.transform(place @ o.matrix_world)
            name = me.materials[0].name.split(".")[0]
            me.materials.clear()
            me.materials.append(k.m[look[name]])
            keep.append((me, look[name]))
    for o in new:
        bpy.data.objects.remove(o)
    for m in [m for m in bpy.data.materials if m not in mats]:
        bpy.data.materials.remove(m)
    core = next(me for me, name in keep if name == "fr4")
    size = [max(v.co[i] for v in core.vertices) for i in range(2)]
    if abs(size[0] - H.BOARD[0]) > .1 or abs(size[1] - H.BOARD[1]) > .1:
        raise ValueError(f"PCB is in the wrong place or has the wrong size: {size}")
    for me, name in keep:
        k.add(bpy.data.objects.new("PCB " + name, me), parent)


def servo_unit(k):
    k.collection("Servo unit")
    root = k.empty("Servo unit")
    root["explode"] = 0.0
    root.id_properties_ui("explode").update(min=0.0, max=1.0)
    rim, y0, y1 = H.S_RIM, H.SY - H.SERVO_L / 2, H.SY + H.SERVO_L / 2
    printed(k, H.servo_box, "PRINT servo box", "body", root)
    comb = printed(k, H.comb, "PRINT hair comb", "lid", root)
    drive(comb, 1, root, 48)  # slides out along the table
    cover = printed(k, H.servo_cover, "PRINT servo cover", "lid", root)
    drive(cover, 2, root, 52)
    for i, (x, y) in enumerate(H.S_BOSSES):
        drive(screw(k, f"Cover screw {i + 1}", x, y, rim + 2, 2, 8, root), 2, root, 66)
    for i, (x, y) in enumerate(H.COMB_SCREWS):
        drive(screw(k, f"Comb screw {i + 1}", x, y, H.S_PLATE, 3, 8, root), 2, root, 14)

    # Servo: hangs under the cover
    sv = k.empty("Servo MG90S", root)
    drive(sv, 2, root, 34)
    w, bottom = H.SERVO_W / 2, rim - H.SERVO_BELOW
    ys = H.S_SHAFT_Y
    e0, e1 = H.SY - H.SERVO_EARS / 2, H.SY + H.SERVO_EARS / 2
    k.solid("Servo case", "black",
            H.rbox(-w, w, y0, y1, bottom, bottom + 4.2, .6), H.rbox(-w, w, y0, y1, bottom + 4.35, rim - 6, .6),
            H.rbox(-w, w, y0, y1, rim - 5.85, rim + 1.6, .6),
            H.rbox(-w + .1, w - .1, y0 + .1, y1 - .1, bottom + 1, rim, .5),
            H.cyl(0, ys, rim + 1.5, rim + 5.6, 11.6, 64), H.cyl(0, ys + 7.0, rim + 1.5, rim + 5.6, 5.4, 48), parent=sv)
    ears = H.build("Servo ears", H.rbox(-w, w, e0, e1, rim - 2.5, rim, .8), [],
                   [H.cyl(0, H.SY + s * H.SERVO_HOLES / 2, rim - 4, rim + 1, 2.1, 32) for s in (-1, 1)]
                   + [H.box(-.6, .6, e0 - 1, e0 + 2, rim - 4, rim + 1), H.box(-.6, .6, e1 - 2, e1 + 1, rim - 4, rim + 1)],
                   k.col, k.sc)
    ears.parent = sv
    smooth(ears.data)
    ears.data.materials.clear()
    ears.data.materials.append(k.m["black"])
    k.solid("Servo label", "label", H.box(w, w + .06, y0 + 1.2, y1 - 1.2, bottom + 5, rim - 6.6), parent=sv)
    k.text("Servo label text", "stripe", "TIANKONGRC\nMG90S", 3.0, (w + .09, H.SY, (bottom + rim) / 2 - .6),
           (math.pi / 2, 0, math.pi / 2), sv)
    # 21-tooth spline and horn
    gear = [(r * math.cos(a), r * math.sin(a)) for i in range(42)
            for r, a in ((2.4 if i % 2 else 2.15, 2 * math.pi * i / 42),)]
    pivot = k.empty("Servo horn", sv)
    pivot.location = (0, ys, 0)
    k.solid("Servo spline", "brass", H.prism(gear, rim + 5.5, rim + 9.2), parent=pivot)
    horn = []
    for i in range(33):  # tapered single arm pointing down (-Y)
        a = math.pi * i / 16
        c, r = (Vector((0, 0)), 3.5) if math.sin(a) > 0 else (Vector((0, -17)), 1.9)
        if i < 32:
            horn.append((c.x + r * math.cos(a), c.y + r * math.sin(a)))
    arm = H.build("Servo arm", H.prism(horn, rim + 7.0, rim + 8.8), [H.cyl(0, 0, rim + 5.8, rim + 9.8, 7, 48)],
                  [H.cyl(0, 0, rim + 9, rim + 11, 4.8, 40)]
                  + [H.cyl(0, -y, rim + 6, rim + 11, 1.1, 20) for y in (6.5, 8.6, 10.7, 12.8, 14.9, 17)], k.col, k.sc)
    arm.parent = pivot
    smooth(arm.data)
    arm.data.materials.clear()
    arm.data.materials.append(k.m["arm"])
    # the arm goes on last, so it lifts off above the cover
    drive(arm, 2, root, 36)
    drive(screw(k, "Horn screw", 0, 0, rim + 9, 2, 5, pivot), 2, root, 62)
    ring = printed(k, H.tail_ring, "PRINT tail ring", "lid", pivot)
    ring.location.y = -ys
    drive(ring, 2, root, 46)
    for y in (-8.6, -14.9):
        drive(screw(k, "Ring screw", 0, y, H.R_Z + 5, 2, 6, pivot), 2, root, 56)
    for s in (-1, 1):  # servo screws, from below through the ears into the cover
        o = screw(k, "Servo screw", 0, H.SY + s * H.SERVO_HOLES / 2, rim - 2.5, 2, 6, sv)
        o.rotation_euler = (math.pi, 0, 0)

    # Connector in the bottom wall
    plug = k.empty("Servo connector", root)
    plug.location = (0, 0, H.S_JST_Z)
    jst_plug(k, plug)
    jst_receptacle(k, plug)
    k.solid("Servo lead grommet", "black", H.box(-2.6, 2.6, y0 - 2.2, y0 + .2, bottom + 3.2, bottom + 6), parent=sv)
    for x, colour, px in ((-1.3, "orange", -2.5), (0, "red", 0), (1.3, "brown", 2.5)):
        lead = k.wire("Servo lead " + colour, colour,
                      [(px, 1.8, H.S_JST_Z), (px, 4.2, H.S_JST_Z + .4), (px * .7, 6.2, H.S_JST_Z - 1.6),
                       (x, y0 - 3.2, bottom + 4.6), (x, y0 + .5, bottom + 4.6)], .6, root)
        # last two points follow the servo when the unit opens
        for j in (3, 4):
            hk = lead.modifiers.new("follow servo", "HOOK")
            hk.object = sv
            hk.vertex_indices_set([j * 3, j * 3 + 1, j * 3 + 2])
    return root, plug


def main_unit(k):
    k.collection("Main unit")
    root = k.empty("Main unit")
    root["explode"] = 0.0
    root.id_properties_ui("explode").update(min=0.0, max=1.0)
    W, rim = H.M_WALL, H.M_RIM
    printed(k, H.main_box, "PRINT main box", "body", root)
    drive(printed(k, H.main_lid, "PRINT main lid", "lid", root), 2, root, 72)
    drive(printed(k, H.button_cap, "PRINT button cap", "lid", root), 2, root, 40)
    for i, (x, y) in enumerate(H.M_POSTS):
        drive(screw(k, f"Lid screw {i + 1}", x, y, rim + H.M_LID - 1.2, 2, 8, root), 2, root, 86)

    # Closed battery holder with 4 AAA NiMH cells, switch on the underside
    bat = k.empty("Battery holder 4x AAA", root)
    bat.location, bat.rotation_euler = (H.FIT + H.BATTERY[0], H.FIT, W), (0, 0, math.pi / 2)
    B, L, height = H.BATTERY
    tray = H.build("Holder tray", H.rbox(0, L, 0, B, 0, 13, 3), [],
                   [H.box(6.5, L - 6.5, 1.8, B - 1.8, 1.6, 14)], k.col, k.sc)
    tray.parent = bat
    smooth(tray.data)
    tray.data.materials.clear()
    tray.data.materials.append(k.m["satin"])
    k.solid("Holder dividers", "satin", *[H.box(6, L - 6, B / 2 + d - .6, B / 2 + d + .6, 1, 8) for d in (-15, 0, 15)], parent=bat)
    top = k.empty("Holder lid", bat)
    drive(top, 2, root, 27)
    k.solid("Holder lid shell", "satin", H.cplate(0, L, 0, B, 13.15, height, 3, 1.2), parent=top)
    k.solid("Holder lid arrow", "black", H.prism([(8, B / 2 - 3), (12, B / 2), (8, B / 2 + 3)], height - .1, height + .15), parent=top)
    screw(k, "Holder screw", L - 9, B / 2, height - .7, 2, 6, top)
    sw = k.empty("Slide switch", root)
    sw.location = (H.M_SW_X, H.M_Y + W - H.M_SW_SKIN, H.M_SW_Z)
    (sl, st, sd), lv = H.SWITCH, H.SWITCH_LEVER
    k.solid("Switch body", "metal", H.box(-sl / 2, sl / 2, -sd, 0, -st / 2, st / 2), parent=sw)
    k.solid("Switch lever", "white", H.box(-2.6, -.8, 0, lv, -.9, .9), parent=sw)
    k.solid("Switch pins", "solder", *[H.box(x - .25, x + .25, -sd - 3, -sd, -.15, .15) for x in (-2, 0, 2)], parent=sw)
    for i in range(4):
        cell = k.empty(f"AAA cell {i + 1}", bat)
        cell.location = (L / 2 + (-3.4 if i % 2 else 3.4), B / 2 - 22.5 + 15 * i, 7.0)
        cell.rotation_euler = (0, math.pi / 2, math.pi if i % 2 else 0)
        k.solid("Cell wrap", "cell", H.cyl(0, 0, -21.6, 9, 10.4, 64), parent=cell)
        k.solid("Cell wrap top", "cell2", H.cyl(0, 0, 9, 20.6, 10.4, 64), parent=cell)
        k.solid("Cell metal", "metal", H.cyl(0, 0, -22, -21.5, 9.4, 48), H.cyl(0, 0, 20.5, 21, 9.2, 48),
                H.cyl(0, 0, 21, 22.3, 3.8, 32), parent=cell)
        k.text("Cell text", "stripe", "AAA  1.2 V  NiMH", 3.6, (-5.26, 0, -6), (math.pi / 2, math.pi / 2, -math.pi / 2), cell)
        spring = [(2.6 * math.cos(t * .9) * (1 - t / 60), 2.6 * math.sin(t * .9) * (1 - t / 60), -22 - t * .3)
                  for t in range(27)]
        k.wire("Spring", "metal", spring, .3, cell)
        k.solid("Contact", "metal", H.box(-3.5, 3.5, -3.5, 3.5, 22.3, 22.7), parent=cell)

    # Soldered board: Nano, push button, LEDs, capacitor, PTC fuse
    brd = k.empty("Board", root)
    brd.location = (H.B_X, H.B_Y, H.B_Z)
    on = lambda xy: (xy[0] - H.B_X, xy[1] - H.B_Y, 1.6)
    pcb_model(k, brd)
    fillets = []
    for x, y in H.PCB_PADS:  # solder joints below, small fillets on top
        fillets += [H.cone(x, y, -1.3, .02, .7, 1.7, 20), H.cone(x, y, 1.58, 2.0, 1.6, .8, 20)]
    k.solid("Solder joints", "solder", *fillets, parent=brd)
    for i, x in enumerate((8.5, 18.9, 32.2)):
        r1 = k.empty(f"Resistor {i + 1} 1k", brd)
        r1.location, r1.rotation_euler = (x, 20.48, 1.6 + 1.35), (0, math.pi / 2, 0)
        k.solid("Resistor body", "resistor", H.cyl(0, 0, .75, 2.3, 2.5, 32), H.cyl(0, 0, 2.2, 5.4, 2.2, 32), H.cyl(0, 0, 5.3, 6.85, 2.5, 32), parent=r1)
        for z, d, m in ((1.3, 2.54, "brown"), (2.8, 2.24, "black"), (3.8, 2.24, "red"), (6.1, 2.54, "brass")):
            k.solid("Resistor band", m, H.cyl(0, 0, z, z + .45, d, 32), parent=r1)
        k.wire("Resistor legs", "solder", [(1.3, 0, 0), (.25, 0, .05), (0, 0, .5), (0, 0, 7.1), (.25, 0, 7.57), (1.3, 0, 7.62)], .3, r1)
    printed(k, H.led_stand, "PRINT LED stand", "lid", root)
    nano = k.empty("Arduino Nano", brd)
    nano.location = (H.NANO_X - H.B_X, H.NANO_Y - 9 - H.B_Y, 1.6 + H.NANO_LIFT)
    k.solid("Nano PCB", "pcb", H.rbox(0, 45, 0, 18, 0, 1.6, .8), parent=nano)
    rows = [(4.6 + 2.54 * i, y) for i in range(15) for y in (1.4, 16.6)]
    k.solid("Nano headers", "satin", H.box(3.3, 41.5, .15, 2.65, -H.NANO_LIFT, 0), H.box(3.3, 41.5, 15.35, 17.85, -H.NANO_LIFT, 0), parent=nano)
    k.solid("Nano pads", "copper", *[H.cyl(x, y, 1.55, 1.64, 1.9, 18) for x, y in rows], parent=nano)
    k.solid("Nano pins", "solder", *[H.cyl(x, y, 1.6, 2.5, 1.0, 12) for x, y in rows], parent=nano)
    chip = k.empty("ATmega328P", nano)
    chip.location, chip.rotation_euler = (23, 9, 1.6), (0, 0, math.pi / 4)
    k.solid("Chip body", "chip", H.box(-3.5, 3.5, -3.5, 3.5, .15, 1.2), parent=chip)
    legs = []
    for i in range(8):
        t = -2.8 + .8 * i
        legs += [H.box(t - .17, t + .17, 3.4, 4.5, .02, .2), H.box(t - .17, t + .17, -4.5, -3.4, .02, .2),
                 H.box(3.4, 4.5, t - .17, t + .17, .02, .2), H.box(-4.5, -3.4, t - .17, t + .17, .02, .2)]
    k.solid("Chip legs", "metal", *legs, parent=chip)
    k.text("Chip text", "stripe", "ATMEGA328P", .85, (0, 0, 1.22), parent=chip)
    k.solid("USB socket", "metal", H.rbox(-1.6, 7.4, 5.1, 12.9, 1.6, 5.4, .5), parent=nano)
    k.solid("USB opening", "hole", H.box(-1.65, -1, 5.8, 12.2, 2.3, 4.8), parent=nano)
    k.solid("Reset button", "metal", H.box(31.5, 35, 7.2, 10.8, 1.6, 3.2), parent=nano)
    k.solid("Reset cap", "nylon", H.cyl(33.25, 9, 3.1, 3.8, 1.8, 24), parent=nano)
    k.solid("Nano LEDs and passives", "nylon", *[H.box(37.4, 39, y - .4, y + .4, 1.6, 2.2) for y in (5, 7.6, 10.2, 12.8)],
            *[H.box(x, x + 1.6, y, y + .8, 1.6, 2.1) for x, y in ((10, 5), (10, 7), (10, 12), (14, 13.4), (29, 4.6), (29, 13))],
            parent=nano)
    k.solid("Crystal", "metal", H.rbox(12, 15.2, 4.2, 6.2, 1.6, 2.4, .4), parent=nano)
    k.text("Nano text", "stripe", "NANO", 2.0, (10.6, 9.4, 1.64), (0, 0, math.pi / 2), nano)
    cap = k.empty("Capacitor 470 uF", brd)
    cap.location = on(H.CAPACITOR)
    k.solid("Capacitor can", "sleeve", H.cyl(0, 0, .3, 12.2, 8, 64), parent=cap)
    k.solid("Capacitor top", "metal", H.cyl(0, 0, 12.1, 12.3, 6.8, 48), parent=cap)
    k.solid("Capacitor score", "hole", H.box(-2.6, 2.6, -.13, .13, 12.2, 12.33), H.box(-.13, .13, -2.6, 2.6, 12.2, 12.33), parent=cap)
    arc = [(4.03 * math.cos(math.radians(a)), 4.03 * math.sin(math.radians(a))) for a in range(-114, -65, 6)]
    k.solid("Capacitor stripe", "stripe", H.prism(arc, .8, 11.9), parent=cap)
    ptc = k.empty("PTC fuse", brd)
    ptc.location = on(H.FUSE)
    k.solid("PTC disc", "ptc", H.cyl(0, 0, .3, 3.1, 7.4, 64), parent=ptc)
    for y in (-2.55, 2.55):
        k.wire("PTC leg", "solder", [(-4.4, y, 0), (-4.4, y, 1.2), (-3.9, y * .98, 1.7), (-2.4, y * .95, 1.7)], .3, ptc)
    btn = k.empty("Push button", brd)
    btn.location = on(H.BUTTON)
    k.solid("Button body", "satin", H.box(-3, 3, -3, 3, 0, 3.2), parent=btn)
    k.solid("Button plate", "metal", H.box(-2.9, 2.9, -2.9, 2.9, 3.2, 3.5), parent=btn)
    k.solid("Button stem", "black", H.cyl(0, 0, 3.4, H.TACT_H, 3.5, 40), parent=btn)
    tip = H.M_RIM + H.M_LID + .5 - H.B_TOP
    for i, (xy, name) in enumerate(zip(H.LEDS, ("Chill", "Sport", "Freestyle"))):
        led = k.empty("LED " + name, brd)
        led.location = on(xy)
        seat = H.LED_SEAT - H.B_TOP
        prof = [(1.5, seat + .8), (1.5, tip - 1.5)] + [(1.5 * math.cos(a), tip - 1.5 + 1.5 * math.sin(a))
                                                      for a in (math.pi / 2 * q / 6 for q in range(1, 6))] + [(.05, tip)]
        k.solid("LED body " + name, "led_on" if i == 1 else "led_off", lathe(prof), H.cyl(0, 0, seat, seat + 1, H.LED_RIM, 40), parent=led)
        k.solid("LED legs", "solder", *[H.box(x - .22, x + .22, -.22, .22, -3.4, seat) for x in (-1.27, 1.27)], parent=led)

    plug = k.empty("Main connector", root)
    plug.location, plug.rotation_euler = (H.M_X + W - H.JST_PANEL, H.M_JST_Y, H.M_JST_Z), (0, 0, math.pi / 2)
    jst_plug(k, plug)
    jst_receptacle(k, plug)

    # Wires: battery to board, board to connector
    z0, side = H.B_TOP, H.BATTERY[1] + H.FIT
    at = lambda x, y, z=z0 + .3: (H.B_X + x, H.B_Y + y, z)       # hole of the PCB
    top = z0 + 9
    k.wire("Battery +", "red", [(49, side - 1, 17), (49, side + 1.2, 18.2), at(48.2, 6, 17), at(48.6, 10.6, top - 1), at(49, 11.7, z0 + 3), at(49, 11.7)], .65, root)
    k.wire("Battery -", "dark", [(57, side - 1, 17), (57, side + 1.2, 18.2), at(56.3, 7, 17), at(53, 11, top), at(51.6, 11.7, z0 + 3), at(51.54, 11.7)], .65, root)
    for x, pin, colour in ((50.5, 0, "red"), (53.04, 2, "orange")):
        a = (H.M_SW_X + pin, H.M_Y + W - H.M_SW_SKIN - H.SWITCH[2] - 2.6, H.M_SW_Z)
        k.wire("Switch lead " + colour, colour, [a, (a[0] + .3, a[1] - 1.6, a[2] - .3), (a[0] + 2, a[1] - 1.2 - pin * .5, a[2] - 3),
                                                 at(x, 22.6, z0 + 4), at(x, 23.0)], .6, root)
    # same order as at the servo: signal white, 5 V red, GND black
    for x, colour, o in ((57.4, "red", 0), (59.94, "dark", 2.5), (62.48, "white", -2.5)):
        y = H.M_JST_Y + o
        k.wire("Connector lead " + colour, colour, [(H.M_X - 1.4, y, H.M_JST_Z), (H.M_X - 3.6, y, H.M_JST_Z + .5),
                                                   (H.B_X + x - .8, (y + H.B_Y + 2) / 2 + 1, H.M_JST_Z + .2 + .3 * o),
                                                   at(x, 2.4, z0 + 4), at(x, 2.0)], .6, root)
    return root, plug


# --- Cable ---------------------------------------------------------------------
def bezier_length(obj):
    pts = []
    sp = obj.data.splines[0]
    from mathutils.geometry import interpolate_bezier
    for a, b in zip(sp.bezier_points, sp.bezier_points[1:]):
        pts += interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, 24)
    return sum((q - p).length for p, q in zip(pts, pts[1:]))


def cable(k, plug_a, plug_b, centre=None):
    k.collection("Cable 1 m")
    k.sc.view_layers[0].update()
    R = 2.4

    def port(plug, dist, side=0.0, up=0.0):
        return plug.matrix_world @ Vector((side, -dist, up))

    def route(radius):
        a, b = port(plug_a, 38), port(plug_b, 38)
        pts = [port(plug_a, 30), a]
        a_floor = port(plug_a, 78)
        b_floor = port(plug_b, 62)
        pts.append(Vector((a_floor.x, a_floor.y, R + 1)))
        turns, n = 2, 8
        start = math.atan2(a_floor.y - centre.y, a_floor.x - centre.x) + .9
        end = math.atan2(b_floor.y - centre.y, b_floor.x - centre.x) - .9
        sweep = (end - start) % (2 * math.pi) + 2 * math.pi * turns
        steps = int(n * sweep / (2 * math.pi))
        for i in range(steps + 1):
            t = i / steps
            ang = start + sweep * t
            r = radius * (1 + .07 * math.sin(2.3 * ang) - .10 * t)
            z = R + 2 * R * min(turns, t * sweep / (2 * math.pi)) * .98
            if t > .9:
                z *= (1 - t) / .1 * .75 + .25
            pts.append(Vector((centre.x + r * math.cos(ang), centre.y + r * math.sin(ang), max(z, R))))
        pts += [Vector((b_floor.x, b_floor.y, R + 1)), b, port(plug_b, 30)]
        return pts

    def hanging(radius):  # upright servo: hang down, then sweep behind the main unit
        a, b = port(plug_a, 30), port(plug_b, 38)
        return [a, port(plug_a, 45), Vector((a.x + 2, a.y + 6, a.z * .60)), Vector((a.x + 10, a.y + 24, a.z * .28)),
                Vector((a.x + 40, a.y + 62, 16)), Vector((a.x + 95, a.y + 95, R)),
                Vector((a.x + 200, a.y + 100 + radius * .55, R)), Vector((b.x - 40, b.y + 70 + radius, R)),
                Vector((b.x + 60, b.y + 60 + radius * .55, R)), Vector((b.x + 62, b.y + 30, b.z * .4)), b, port(plug_b, 30)]

    if centre is None:
        route = hanging
    lo, hi = 0.0, 260.0
    obj = None
    for _ in range(22):
        mid = (lo + hi) / 2
        if obj:
            cu = obj.data
            bpy.data.objects.remove(obj)
            bpy.data.curves.remove(cu)
        obj = k.wire("Cable jacket", "jacket", route(mid), R)
        k.sc.view_layers[0].update()
        for bp in obj.data.splines[0].bezier_points:  # lie flat, never dip into the table
            if bp.co.z < 14 and bp.co.z != obj.data.splines[0].bezier_points[-1].co.z:
                hl, hr = bp.handle_left.copy(), bp.handle_right.copy()
                bp.handle_left_type = bp.handle_right_type = "FREE"
                hl.z = hr.z = bp.co.z
                bp.handle_left, bp.handle_right = hl, hr
        length = bezier_length(obj) + 2 * 10
        lo, hi = (mid, hi) if length < CABLE_LENGTH else (lo, mid)
    for plug, tag in ((plug_a, "servo"), (plug_b, "main")):  # stripped ends
        for x, colour in ((-2.5, "white"), (0, "red"), (2.5, "dark")):
            k.wire(f"Core {tag} {colour}", colour, [(x, -20, 0), (x, -23, 0), (x * .35, -29, 0), (x * .3, -33, 0)], .75, plug)
    return length, mid


# --- Studio --------------------------------------------------------------------
def area(k, name, at, target, size, watts, color=(1, 1, 1)):
    li = bpy.data.lights.new(name, "AREA")
    li.shape, li.size, li.size_y, li.energy, li.color = "RECTANGLE", *size, watts, color
    o = k.add(bpy.data.objects.new(name, li))
    o.location = at
    o.rotation_euler = (Vector(at) - Vector(target)).to_track_quat("Z", "Y").to_euler()


def camera(k, name, at, target, lens, fstop):
    cam = bpy.data.cameras.new(name)
    cam.lens, cam.clip_start, cam.clip_end = lens, 1, 10000
    cam.dof.use_dof, cam.dof.aperture_fstop = True, fstop
    cam.dof.focus_distance = (Vector(at) - Vector(target)).length
    o = k.add(bpy.data.objects.new(name, cam))
    o.location = at
    o.rotation_euler = (Vector(at) - Vector(target)).to_track_quat("Z", "Y").to_euler()
    return o


def backdrop(k, wall_y):
    prof = [(-1400, 0), (wall_y - 260, 0)]
    prof += [(wall_y - 260 + 260 * math.sin(a), 260 - 260 * math.cos(a)) for a in (math.pi / 2 * i / 24 for i in range(1, 25))]
    prof.append((wall_y, 1600))
    me = bpy.data.meshes.new("Backdrop")
    verts = [(x, y, z) for y, z in prof for x in (-2200, 2200)]
    me.from_pydata(verts, [], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(prof) - 1)])
    smooth(me)
    me.materials.append(k.m["table"])
    k.add(bpy.data.objects.new("Backdrop", me))
    w = bpy.data.worlds.new("Studio")
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (.5, .7, 1, 1)
    bg.inputs["Strength"].default_value = .02
    k.sc.world = w


def title(k, body, size, at, rot, material, depth=5, align="LEFT"):
    """Bold slanted 3D letters, stored as a mesh so no font file is needed later."""
    cu = bpy.data.curves.new("title", "FONT")
    font = None
    path = "C:/Windows/Fonts/ariblk.ttf"
    if os.path.exists(path):
        font = bpy.data.fonts.load(path, check_existing=True)
        cu.font = font
    cu.body, cu.size, cu.shear, cu.extrude = body, size, .22, depth
    cu.align_x, cu.align_y, cu.space_character = align, "CENTER", .96
    tmp = bpy.data.objects.new("title", cu)
    k.sc.collection.objects.link(tmp)
    k.sc.view_layers[0].update()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(k.sc.view_layers[0].depsgraph))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    if font and not font.users:
        bpy.data.fonts.remove(font)
    me.materials.clear()
    me.materials.append(k.m[material])
    o = k.add(bpy.data.objects.new("Title " + body, me))
    o.location, o.rotation_euler = at, rot
    return o


def studio(k, focus):
    k.collection("Studio")
    backdrop(k, 760)
    # black on black: the shape is drawn by long soft reflections, not by brightness
    area(k, "Top softbox", (60, 330, 430), focus, (620, 200), 2.6e6, (.93, .97, 1))
    area(k, "Left strip", (-430, -40, 190), focus, (60, 520), 1.3e6, (.85, .93, 1))
    area(k, "Front fill", (60, -560, 420), focus, (600, 300), 1.0e6, (.9, .95, 1))
    area(k, "Low panel", (-430, -520, 90), focus, (420, 150), 2.4e6, (.9, .95, 1))
    area(k, "Accent light", (420, 160, 110), focus, (60, 300), 1.1e6, ACCENT)


# --- Action scene: the tail swings ----------------------------------------------
def arm_angle(t):
    """Servo angle in radians at time t of the film, same easing as moveTo() in main.cpp."""
    t -= (START - 1) / FPS
    if t <= 0:
        return 0.0                 # waits in the middle
    half, swing = SWEEP_S + REST_S, math.radians(SWING_DEG)
    n, u = int(t // half), t % half
    e = (1 - math.cos(math.pi * min(u / SWEEP_S, 1))) / 2
    if n == 0:
        return swing * e           # first sweep starts in the middle
    return swing * (1 - 2 * e) * (1 if n % 2 else -1)


def keys(owner, path, *frames, index=-1):
    """Keyframes from (frame, value) pairs."""
    for f, v in frames:
        if index < 0:
            setattr(owner, path, v)
        else:
            getattr(owner, path)[index] = v
        owner.keyframe_insert(path, index=index, frame=f)


def own_material(o):
    """Copy of the object's material, so that only this object is animated."""
    m = o.data.materials[0].copy()
    o.data.materials[0] = m
    return next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs


def film(k, unit, words):
    """Button press, LED and slogan."""
    named = lambda name: next(o for o in k.sc.collection.all_objects if o.name.startswith(name))
    cap = named("PRINT button cap")
    z = cap.location.z
    keys(cap, "location", (PRESS - 5, z), (PRESS, z - 1.3), (PRESS + 3, z - 1.3), (PRESS + 8, z), index=2)
    look = own_material(named("LED body Sport"))
    keys(look["Emission Strength"], "default_value", (PRESS, 0), (PRESS + 2, 14), (PRESS + 9, 9))
    keys(look["Base Color"], "default_value", (PRESS, (.10, .17, .02, 1)), (PRESS + 2, (*ACCENT, 1)))
    # light ripples show where the button is
    for i, delay in enumerate((0, 5)):
        cu = bpy.data.curves.new(f"Button ripple {i + 1}", "CURVE")
        cu.dimensions, cu.bevel_resolution = "3D", 3
        sp = cu.splines.new("NURBS")
        sp.points.add(15)
        for j, p in enumerate(sp.points):
            a = 2 * math.pi * j / 16
            p.co = (math.cos(a), math.sin(a), 0, 1)
        sp.use_cyclic_u = True
        cu.materials.append(k.m["glow"])
        o = k.add(bpy.data.objects.new(cu.name, cu), unit)
        o.location = (*H.BUTTON, H.M_RIM + H.M_LID + 1)
        f0 = PRESS + delay
        keys(o, "hide_render", (1, True), (f0, False), (f0 + 17, True))
        keys(o, "scale", (f0, (5.5,) * 3), (f0 + 17, (21,) * 3))
        keys(cu, "bevel_depth", (f0, .16), (f0 + 17, .002))
    for o, f in zip(words, WORDS):
        x = o.location.x
        keys(o, "location", (f, x + 46), (f + 9, x), index=0)
        keys(own_material(o)["Alpha"], "default_value", (f, 0), (f + 6, 1))
        keys(o, "hide_render", (1, True), (f, False))


def action_scene(mats):
    """Seen from behind: the servo housing sits under a high ponytail."""
    sc = fresh_scene(SCENE_ACTION)
    k = Kit(sc, mats)
    k.collection("Person")
    head = k.empty("Head")
    head.location, head.rotation_euler = (-185, 0, 600), (0, 0, math.radians(24))
    servo, plug_a = servo_unit(k)
    servo.parent = head
    servo.location, servo.rotation_euler = HAIR.SERVO_AT, (math.pi / 2, 0, 0)
    pivot = next(o for o in sc.collection.all_objects if o.name.startswith("Servo horn"))
    unit, plug_b = main_unit(k)
    unit.location, unit.rotation_euler = (120, -20, 345 + H.M_WALL), (math.pi / 2, 0, math.radians(-14))
    k.collection("Hair")
    HAIR.person(k, head)
    HAIR.ring_elastic(k, H, pivot)
    HAIR.ponytail(k, H, head, pivot, arm_angle, FILM, FPS)
    k.collection("Cable")
    # down the neck and the back, out of the picture; the other end comes out next to the main housing
    k.wire("Cable servo", "jacket", [(0, -116, -42), (0, -116, -58), (3, -100, -110), (5, -78, -165), (6, -77, -215), (6, -80, -300), (6, -80, -420)], 2.4, head)
    sc.view_layers[0].update()
    e = plug_b.matrix_world
    k.wire("Cable main", "jacket", [e @ Vector((0, -30, 0)), e @ Vector((0, -46, 0)), e @ Vector((0, -72, -26)),
                                   e @ Vector((0, -66, -110)), e @ Vector((0, -40, -260))][:2]
           + [e @ Vector((0, -46, 0)) + Vector(v) for v in ((26, 4, -26), (30, 8, -110), (20, 12, -330))], 2.4)
    for plug, tag in ((plug_a, "servo"), (plug_b, "main")):
        for x, colour in ((-2.5, "white"), (0, "red"), (2.5, "dark")):
            k.wire(f"Core {tag} {colour}", colour, [(x, -20, 0), (x, -23, 0), (x * .35, -29, 0), (x * .3, -33, 0)], .75, plug)
    k.collection("Studio")
    backdrop(k, 620)
    k.solid("Pedestal", "satin", H.rbox(95, 215, -60, 60, 0, 345, 3))
    words = [title(k, word, 66, (42 - 9 * i, 130, 672 - 61 * i), (math.pi / 2, 0, 0), "title2" if i == 2 else "title")
             for i, word in enumerate(SLOGAN)]
    film(k, unit, words)
    c = Vector((-185, 0, 560))
    area(k, "Key softbox", c + Vector((-420, -620, 330)), c, (320, 420), 9.0e6, (1, .95, .9))
    area(k, "Rim left", c + Vector((-420, 260, 160)), c, (120, 480), 2.6e6, (.85, .93, 1))
    area(k, "Rim right", c + Vector((330, 230, 220)), c, (90, 420), 3.0e6, ACCENT)
    area(k, "Hair light", c + Vector((-60, 120, 520)), c, (380, 160), 5.0e6, (1, .95, .88))
    area(k, "Housing light", (330, -420, 700), (150, 0, 400), (160, 260), 2.2e6, (.92, .96, 1))
    camera(k, "Camera action close", (-330, -520, 590), (-160, -110, 585), 50, 5.6)
    sc.camera = cam = camera(k, "Camera action", (0, -1130, 530), (0, 0, 512), 50, 8)
    # very slow drift: a little closer and to the side over the whole film
    for f, at, target in ((1, (-34, -1210, 534), (-6, 0, 507)), (FILM, (34, -1130, 524), (4, 0, 507))):
        d = Vector(at) - Vector(target)
        keys(cam, "location", (f, at))
        keys(cam, "rotation_euler", (f, d.to_track_quat("Z", "Y").to_euler()))
        keys(cam.data.dof, "focus_distance", (f, d.length - 90))
    render_setup(sc)
    sc.render.use_motion_blur, sc.render.motion_blur_shutter = True, .45
    sc.frame_start, sc.frame_end = 1, FILM
    sc.frame_set(1)
    return sc, {"film_frames": FILM}


def use_gpu():
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
        except TypeError:
            continue
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            return kind
    return None


def fresh_scene(name):
    """Empty scene with this name; other scenes are left alone."""
    sc = bpy.data.scenes.get(name)
    if sc:
        for o in list(sc.collection.all_objects):
            bpy.data.objects.remove(o)
        for c in list(sc.collection.children):
            bpy.data.collections.remove(c)
    else:
        sc = bpy.data.scenes.new(name)
    sc.unit_settings.system, sc.unit_settings.scale_length = "METRIC", .001
    sc.unit_settings.length_unit = "MILLIMETERS"
    return sc


def render_setup(sc):
    sc.render.engine = "CYCLES"
    sc.cycles.samples, sc.cycles.use_denoising = 128, True
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    sc.render.fps = FPS
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"


def product_scene(mats):
    sc = fresh_scene(SCENE)
    k = Kit(sc, mats)
    servo, plug_a = servo_unit(k)
    unit, plug_b = main_unit(k)
    servo.location, servo.rotation_euler = (-78, 8, 7), (0, 0, math.radians(18))
    turn = math.radians(158)  # LEDs and button towards the camera
    unit.rotation_euler = (0, 0, turn)
    unit.location = Vector((78, 40, 0)) - Matrix.Rotation(turn, 3, "Z") @ Vector((H.M_X / 2, H.M_Y / 2, 0))
    length, radius = cable(k, plug_a, plug_b, Vector((20, -92, 0)))
    studio(k, Vector((25, -5, 15)))
    title(k, " ".join(SLOGAN), 44, (22, 205, 17), (math.pi / 2, 0, 0), "title2", 4, "CENTER")
    sc.camera = camera(k, "Camera hero", (-70, -520, 330), (24, -14, 50), 50, 8)
    camera(k, "Camera servo", (-245, -300, 205), (-72, 14, 74), 46, 11)
    camera(k, "Camera electronics", (60, -190, 262), (76, 8, 24), 62, 11)
    camera(k, "Camera board", (76, -72, 190), (68, 4, 12), 66, 14)
    camera(k, "Camera pcb", (24, -92, 128), (64, 6, 12), 66, 14)
    camera(k, "Camera controls", (-10, -190, 120), (72, 6, 20), 72, 8)
    render_setup(sc)
    # opening animation: closed until frame 25, open at frame 100
    sc.frame_start, sc.frame_end = 1, 150
    for r in (servo, unit):
        for f, v in ((25, 0.0), (100, 1.0)):
            r["explode"] = v
            r.keyframe_insert('["explode"]', frame=f)
    sc.frame_set(1)
    return sc, {"cable_mm": round(length), "loop_radius": round(radius, 1)}


def main():
    mats = materials()
    product, a = product_scene(mats)
    if os.environ.get("ZOPF_QUICK") and "action" not in os.environ.get("ZOPF_SHOTS", "action"):
        return product, None, {"product": a}   # quick preview of the product only
    action, b = action_scene(mats)
    return product, action, {"product": a, "action": b}


if __name__ in ("__main__", "zopf_live"):
    product, action, info = main()
    print("SCENE", info)
    if bpy.app.background:
        for other in [s for s in bpy.data.scenes if s not in (product, action)]:
            bpy.data.scenes.remove(other)
        bpy.ops.outliner.orphans_purge(do_recursive=True)
        gpu = use_gpu()
        print("DEVICE", gpu)
        # ZOPF_QUICK=0.5 renders small previews and saves no .blend;
        # ZOPF_SHOTS=action,open renders only those pictures
        quick = float(os.environ.get("ZOPF_QUICK", "0"))
        out = os.environ.get("ZOPF_RENDER_DIR", HERE)
        for sc in filter(None, (product, action)):
            sc.cycles.device = "GPU" if gpu else "CPU"
            sc.render.image_settings.file_format = "PNG"
        if not quick:
            product.render.filepath = action.render.filepath = "//frames/"
            bpy.context.window.scene = action
            bpy.context.preferences.filepaths.save_version = 0
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "zopf_scene.blend"), compress=True)
        else:
            for sc in filter(None, (product, action)):
                sc.render.resolution_percentage, sc.cycles.samples = int(100 * quick), 48
                sc.render.use_motion_blur = False  # four times faster
        shots = {"action": (action, "Camera action", ACTION_FRAME),
                 "action_close": (action, "Camera action close", ACTION_FRAME),
                 "closed": (product, "Camera hero", 1), "open": (product, "Camera hero", 100),
                 "servo": (product, "Camera servo", 100), "electronics": (product, "Camera electronics", 100),
                 "controls": (product, "Camera controls", 1), "board": (product, "Camera board", 100),
                 "pcb": (product, "Camera pcb", 100)}
        wanted = os.environ.get("ZOPF_SHOTS", ",".join(shots)).split(",")
        if os.environ.get("ZOPF_FILM"):   # e.g. ZOPF_FILM=1-240 renders these frames to ZOPF_RENDER_DIR
            action.render.use_motion_blur, action.render.use_persistent_data = True, True
            action.render.resolution_x, action.render.resolution_y, action.render.resolution_percentage = 1280, 720, 100
            wanted = [f"action@{f}" for part in os.environ["ZOPF_FILM"].split(",")
                      for f in range(int(part.split("-")[0]), int(part.split("-")[-1]) + 1)]
        for name in filter(None, wanted):
            sc, cam, frame = shots[name.split("@")[0]]
            if "@" in name:  # e.g. action@7 for another frame
                frame = int(name.split("@")[1])
            bpy.context.window.scene = sc  # only the active scene renders up to date
            sc.camera = bpy.data.objects[cam]
            for o in action.collection.all_objects if action else ():  # the slogan only disturbs the close-up
                if o.name.startswith("Title "):
                    o.scale = (0 if cam == "Camera action close" else 1,) * 3  # hide_render is animated
            lids = ("PRINT main lid", "PRINT button cap", "Lid screw", "Holder lid", "Holder screw")
            for o in product.collection.all_objects:
                family = {o.name}
                q = o
                while q.parent:
                    q = q.parent
                    family.add(q.name)
                keep = o.type in ("LIGHT", "CAMERA") or o.name.startswith(("PRINT LED stand", "Tabletop", "Backdrop")) \
                    or any(n.split(".")[0] == "Board" for n in family)
                o.hide_render = (cam == "Camera board" and o.name.startswith(lids)) or (cam == "Camera pcb" and not keep)
            sc.frame_set(frame)
            sc.render.filepath = os.path.join(out, f"render_{name.replace('@', '_')}.png")
            bpy.ops.render.render(write_still=True)
