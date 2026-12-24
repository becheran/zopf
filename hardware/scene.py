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
SCENE, SCENE_ACTION = "Zopf Studio", "Zopf Action"
CABLE_LENGTH = 1000.0
SLOGAN = ("NEVER", "STOP", "MOVING")
ACCENT = (.62, 1.0, .02)           # neon yellow-green, the only colour besides black
FPS = 25
# Same movement as Sport mode in src/main.cpp: 120 degree sweep, then 100 + 100 ms rest
SWEEP_S, REST_S, SWING_DEG = .340, .200, 60
ACTION_FRAME = 11                  # best looking moment for the still picture
LOOP = round(2 * (SWEEP_S + REST_S) * FPS)  # 27 frames, repeats seamlessly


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
        "hair": mat("hair", (.022, .011, .007), .27, bevel=0),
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
    drive(screw(k, "Horn screw", 0, 0, rim + 9, 2, 5, pivot), 2, root, 46)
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
    k.solid("Holder switch", "black", H.box(12, 17, 12, 16, -1.4, .2), parent=bat)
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
    bl, bw, _ = H.BOARD
    n = 4.6
    k.solid("Perfboard", "perf", H.prism([(0, 0), (bl, 0), (bl, bw - n), (bl - n, bw - n), (bl - n, bw), (n, bw),
                                          (n, bw - n), (0, bw - n)], 0, 1.6), parent=brd)
    pads, holes = [], []
    for i in range(25):
        for j in range(9):
            if j == 8 and i in (0, 1, 23, 24):
                continue
            x, y, _ = on(H.hole(i, j))
            pads.append(H.cyl(x, y, 1.55, 1.63, 1.9, 14))
            holes.append(H.cyl(x, y, 1.55, 1.66, 1.0, 10))
    k.solid("Pads", "copper", *pads, parent=brd)
    k.solid("Pad holes", "hole", *holes, parent=brd)
    rnd = random.Random(3)
    k.solid("Solder joints", "solder", *[H.cyl(2.02 + 2.54 * rnd.randrange(2, 23), 2.34 + 2.54 * rnd.randrange(9),
                                              -1.2, .1, 1.8, 14) for _ in range(28)], parent=brd)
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
    k.solid("PTC disc", "ptc", H.cyl(0, 0, .3, 3.1, 8.4, 64), parent=ptc)
    btn = k.empty("Push button", brd)
    btn.location = on(H.BUTTON)
    k.solid("Button body", "satin", H.box(-3, 3, -3, 3, 0, 3.2), parent=btn)
    k.solid("Button plate", "metal", H.box(-2.9, 2.9, -2.9, 2.9, 3.2, 3.5), parent=btn)
    k.solid("Button stem", "black", H.cyl(0, 0, 3.4, H.TACT_H, 3.5, 40), parent=btn)
    tip = H.M_RIM + H.M_LID + .5 - H.B_TOP
    for i, (xy, name) in enumerate(zip(H.LEDS, ("Chill", "Sport", "Freestyle"))):
        led = k.empty("LED " + name, brd)
        led.location = on(xy)
        prof = [(1.5, tip - 5), (1.5, tip - 1.5)] + [(1.5 * math.cos(a), tip - 1.5 + 1.5 * math.sin(a))
                                                    for a in (math.pi / 2 * q / 6 for q in range(1, 6))] + [(.05, tip)]
        k.solid("LED body " + name, "led_on" if i == 1 else "led_off", lathe(prof), H.cyl(0, 0, tip - 5.6, tip - 4.9, 3.8, 40), parent=led)
        k.solid("LED legs", "solder", *[H.box(x - .22, x + .22, -.22, .22, -2, tip - 5) for x in (-1.27, 1.27)], parent=led)

    plug = k.empty("Main connector", root)
    plug.location, plug.rotation_euler = (H.M_X + W - H.JST_PANEL, H.M_JST_Y, H.M_JST_Z), (0, 0, math.pi / 2)
    jst_plug(k, plug)
    jst_receptacle(k, plug)

    # Wires: battery to board, board to connector
    z0, side = H.B_TOP, H.BATTERY[1] + H.FIT
    k.wire("Battery +", "red", [(57, side - 1, 7), (57.5, side + 1.6, 9.5), (59.4, side + 4.6, 11), (60.6, side + 7.2, z0)], .65, root)
    k.wire("Battery -", "dark", [(54, side - 1, 7), (55.5, side + 1.4, 10.5), (58.3, side + 2.9, 11), (59.4, side + 4, z0)], .65, root)
    for i, colour in enumerate(("red", "white", "dark")):
        o = (1 - i) * 2.5
        k.wire("Connector lead " + colour, colour,
               [(H.M_X - 1.4, H.M_JST_Y + o, H.M_JST_Z), (H.M_X - 4, H.M_JST_Y + o, H.M_JST_Z + .6),
                (H.M_X - 6 + .5 * i, H.M_JST_Y + 5.2 - i, 13.5 + i), (59.2 + 1.5 * i, H.M_JST_Y + 9.3, z0)], .65, root)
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
    """Servo angle in radians at time t, same easing as moveTo() in main.cpp."""
    half = SWEEP_S + REST_S
    n, u = int(t // half), t % half
    e = (1 - math.cos(math.pi * min(u / SWEEP_S, 1))) / 2
    a = math.radians(SWING_DEG) * (2 * e - 1)
    return a if n % 2 == 0 else -a


def tail_shapes(points, seg, r0, lag=.27, soften=.10):
    """LOOP frames of tail points. Stylised, not a physics simulation: every part
    of the tail repeats the arm movement, later and softer towards the tip."""
    period = 2 * (SWEEP_S + REST_S)
    frames = []
    for f in range(LOOP):
        t = f / LOOP * period + 2 * period
        a = arm_angle(t)
        p = Vector((math.sin(a), -math.cos(a))) * r0
        pts = [p.copy()]
        for i in range(1, points):
            u = (i - 1) / (points - 2)
            w = soften * u
            a = sum(arm_angle(t - lag * u + w * q / 6) for q in range(-6, 7)) / 13 * (1 - .18 * u)
            p = p + Vector((math.sin(a), -math.cos(a))) * seg
            pts.append(p.copy())
        frames.append(pts)
    return frames


def tail(k, root, pivot):
    """Hair strands as edge chains -> bent by a guide curve -> rendered as thin tubes."""
    k.collection("Hair tail")
    n, length, z = 10, 215.0, H.S_RIM + 13.0
    seg, r0 = length / (n - 1), 9.0
    guide = bpy.data.curves.new("Tail guide", "CURVE")
    guide.dimensions, guide.resolution_u = "2D", 24
    sp = guide.splines.new("NURBS")
    sp.points.add(n - 1)
    sp.use_endpoint_u, sp.order_u = True, 4
    go = k.add(bpy.data.objects.new("Tail guide", guide), root)
    go.location = (0, H.S_SHAFT_Y, z)
    go.hide_render = True
    frames = tail_shapes(n, seg, r0)
    for f in range(4 * LOOP + 1):
        for p, co in zip(sp.points, frames[f % LOOP]):
            p.co = (co.x, co.y, 0, 1)
            p.keyframe_insert("co", frame=f + 1)
        pivot.rotation_euler.z = arm_angle(f / FPS)
        pivot.keyframe_insert("rotation_euler", index=2, frame=f + 1)

    rnd = random.Random(7)
    verts, edges, ring = [], [], 22
    clumps = [(rnd.uniform(0, 6.283), math.sqrt(rnd.random()), rnd.uniform(0, 6.283), rnd.uniform(.80, 1.0)) for _ in range(70)]
    for _ in range(4500):
        ca, cr, cp, cl = rnd.choice(clumps)
        ja, jr = rnd.uniform(0, 6.283), math.sqrt(rnd.random())
        total = length * cl * rnd.uniform(.88, 1.0)
        fly = rnd.uniform(1.5, 3.2) if rnd.random() < .06 else 1  # a few loose strands
        base = len(verts)
        for i in range(ring):
            t = i / (ring - 1)
            width = 4.4 + 7.5 * math.sin(math.pi * t ** .55) - 1.2 * t
            loose = (.55 - .30 * t) * (1 + (fly - 1) * t)
            wave = 2.2 * t * t * math.sin(3.5 * t + cp)
            y = width * (cr * math.cos(ca) * .85 + loose * jr * math.cos(ja)) + wave
            zz = .72 * width * (cr * math.sin(ca) * .85 + loose * jr * math.sin(ja)) + wave * .5
            verts.append((t * total, y, zz))
            if i:
                edges.append((base + i - 1, base + i))
    me = bpy.data.meshes.new("Hair tail")
    me.from_pydata(verts, edges, [])
    me.materials.append(k.m["hair"])
    o = k.add(bpy.data.objects.new("Hair tail", me), root)
    o.location = go.location
    bend = o.modifiers.new("Swing", "CURVE")
    bend.object, bend.deform_axis = go, "POS_X"
    ng = bpy.data.node_groups.new("zs strands", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes.new
    gi, go2, m2c = N("NodeGroupInput"), N("NodeGroupOutput"), N("GeometryNodeMeshToCurve")
    par, taper, rad, sm = N("GeometryNodeSplineParameter"), N("ShaderNodeMapRange"), N("GeometryNodeSetCurveRadius"), N("GeometryNodeSetMaterial")
    taper.inputs["From Min"].default_value = .55
    taper.inputs["To Min"].default_value, taper.inputs["To Max"].default_value = .13, .04
    sm.inputs["Material"].default_value = k.m["hair"]
    link = ng.links.new
    link(gi.outputs[0], m2c.inputs[0])
    link(m2c.outputs[0], rad.inputs[0])
    link(par.outputs["Factor"], taper.inputs["Value"])
    link(taper.outputs[0], rad.inputs["Radius"])
    # thin tubes: native hair curves from this node tree do not show up in Cycles
    tube, ring3 = N("GeometryNodeCurveToMesh"), N("GeometryNodeCurvePrimitiveCircle")
    ring3.inputs["Resolution"].default_value, ring3.inputs["Radius"].default_value = 3, 1
    link(rad.outputs[0], tube.inputs[0])
    link(ring3.outputs[0], tube.inputs[1])
    link(tube.outputs[0], sm.inputs[0])
    link(sm.outputs[0], go2.inputs[0])
    o.modifiers.new("Strands", "NODES").node_group = ng
    # stand-in for the tail clip, which is not designed yet
    k.solid("Tail clip (placeholder)", "arm", H.rbox(-5.2, 5.2, -19, -7.5, H.S_RIM + 8.7, H.S_RIM + 17.5, 2.5), parent=pivot)


def speed_lines(k, root):
    """Neon arcs that trace the swing."""
    for i, (r, a0, a1, w) in enumerate(((232, -58, 30, 1.1), (243, -40, 52, .6), (254, -20, 60, 1.5), (222, 12, 56, .5), (263, 28, 58, .6))):
        cu = bpy.data.curves.new(f"Speed line {i + 1}", "CURVE")
        cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", w, 3
        sp = cu.splines.new("POLY")
        sp.points.add(60)
        for j, p in enumerate(sp.points):
            t = j / 60
            a = math.radians(a0 + (a1 - a0) * t)
            p.co = (r * math.sin(a), -r * math.cos(a), 0, 1)
            p.radius = max(.02, t)
        cu.materials.append(k.m["glow"])
        o = k.add(bpy.data.objects.new(cu.name, cu), root)
        o.location = (0, H.S_SHAFT_Y, -70)


def action_scene(mats):
    sc = fresh_scene(SCENE_ACTION)
    k = Kit(sc, mats)
    servo, plug_a = servo_unit(k)
    unit, plug_b = main_unit(k)
    pivot = next(o for o in sc.collection.all_objects if o.name.startswith("Servo horn"))
    servo.location, servo.rotation_euler = (-140, 0, 262), (math.pi / 2, 0, 0)
    unit.location, unit.rotation_euler = (72, 30, H.M_WALL), (math.pi / 2, 0, math.radians(-14))
    tail(k, servo, pivot)
    length, slack = cable(k, plug_a, plug_b)
    k.collection("Studio")
    backdrop(k, 620)
    speed_lines(k, servo)
    for i, word in enumerate(SLOGAN):
        title(k, word, 70, (48 - 10 * i, 200, 287 - 65 * i), (math.pi / 2, 0, 0), "title2" if i == 2 else "title")
    focus = Vector((-60, 0, 200))
    area(k, "Top softbox", (-120, 210, 620), (-120, 0, 290), (520, 160), 3.0e6, (.93, .97, 1))
    area(k, "Left strip", (-520, -60, 260), focus, (70, 560), 3.2e6, (.85, .93, 1))
    area(k, "Front panel", (-560, -780, 380), (-20, 0, 190), (200, 560), 4.5e6, (.95, .97, 1))
    area(k, "Accent light", (330, -160, 240), (60, 10, 120), (60, 380), 1.2e6, ACCENT)
    area(k, "Accent light servo", (60, 60, 330), (-150, 0, 320), (40, 200), 5.0e5, ACCENT)
    area(k, "Hair light", (-330, 160, 300), (-140, -40, 170), (100, 380), 5.0e6, (1, .92, .82))
    area(k, "Hair light right", (140, -330, 330), (-120, -40, 160), (60, 300), 1.6e6, (1, .95, .9))
    camera(k, "Camera action close", (-250, -430, 165), (-62, -20, 222), 50, 5.6)
    sc.camera = camera(k, "Camera action", (-22, -850, 162), (-14, 0, 158), 50, 8)
    render_setup(sc)
    sc.render.use_motion_blur, sc.render.motion_blur_shutter = True, .45
    sc.frame_start, sc.frame_end = 1, 4 * LOOP
    sc.frame_set(1)
    return sc, {"cable_mm": round(length), "slack": round(slack)}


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
    sc.camera = camera(k, "Camera hero", (-70, -520, 330), (24, -14, 38), 56, 8)
    camera(k, "Camera servo", (-215, -255, 175), (-76, 14, 50), 62, 11)
    camera(k, "Camera electronics", (60, -190, 262), (76, 8, 24), 62, 11)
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
        for sc in (product, action):
            sc.cycles.device = "GPU" if gpu else "CPU"
            sc.render.image_settings.file_format = "PNG"
        if not quick:
            product.render.filepath = action.render.filepath = "//frames/"
            bpy.context.window.scene = action
            bpy.context.preferences.filepaths.save_version = 0
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "zopf_scene.blend"))
        else:
            for sc in (product, action):
                sc.render.resolution_percentage, sc.cycles.samples = int(100 * quick), 48
                sc.render.use_motion_blur = False  # four times faster
        shots = {"action": (action, "Camera action", ACTION_FRAME),
                 "action_close": (action, "Camera action close", ACTION_FRAME),
                 "closed": (product, "Camera hero", 1), "open": (product, "Camera hero", 100),
                 "servo": (product, "Camera servo", 100), "electronics": (product, "Camera electronics", 100),
                 "controls": (product, "Camera controls", 1)}
        wanted = os.environ.get("ZOPF_SHOTS", ",".join(shots)).split(",")
        for name in filter(None, wanted):
            sc, cam, frame = shots[name.split("@")[0]]
            if "@" in name:  # e.g. action@7 for another frame
                frame = int(name.split("@")[1])
            bpy.context.window.scene = sc  # only the active scene renders up to date
            sc.camera = bpy.data.objects[cam]
            sc.frame_set(frame)
            sc.render.filepath = os.path.join(out, f"render_{name.replace('@', '_')}.png")
            bpy.ops.render.render(write_still=True)
