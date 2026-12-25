"""Zopf housings: parametric 3D-print models, built with Blender 5.x.

Rebuild everything (hardware/zopf_housings.blend, hardware/stl/*.stl, preview):
    blender --background --factory-startup --python hardware/housings.py

All dimensions in mm. Values marked MEASURE are typical sizes, not taken from
the real parts: check them with calipers before printing.
"""
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

# --- Parts -----------------------------------------------------------------
# TIANKONGRC MG90S: 23 x 12 x 28 mm body (TinyTronics listing); ears from the
# Tower Pro MG90S drawing. That drawing can be read as 21 mm to the bottom or the
# top of the ears, so the box is deep enough for both.
SERVO_L, SERVO_W = 23.0, 12.2
SERVO_EARS = 32.5                  # length over the mounting ears
SERVO_HOLES = 28.0                 # MEASURE: distance between the two ear holes
SERVO_BELOW = 21.0                 # body bottom to top of the ears (up to 23.5 fits)
# MEASURE: single plastic servo arm: hub diameter, shaft to centre of the round tip, tip diameter, thickness
HORN_HUB, HORN_L, HORN_TIP, HORN_T = 7.0, 17.0, 3.8, 1.8
SERVO_SHAFT = 6.0                  # shaft centre to the nearer body end
BATTERY = (65.0, 68.0, 19.0)       # closed 4x AAA holder; its own switch stays ON
SWITCH = (10.0, 3.5, 3.5)          # slide switch: length, thickness; MEASURE: body depth without pins and lever
SWITCH_LEVER = 4.0                 # MEASURE: how far the lever sticks out of the body
BOARD = (65.0, 25.0, 1.6)          # perfboard with Nano, button, LEDs, fuse, capacitor
TACT_H = 5.0                       # MEASURE: 6x6 mm push button, board to top of its stem
LED_H, LED_RIM = 5.3, 3.8         # MEASURE: 3 mm LED from the underside of its rim to the tip; rim diameter
NANO_LIFT = 2.5                    # MEASURE: gap between perfboard and Nano (pin header plastic)
# JST SM plug (SMP-03V), panel cutout from the JST datasheet, 1.5-2.0 mm panel
JST_A, JST_B, JST_HA, JST_HB, JST_KEY_W, JST_KEY_H = 8.2, 12.5, 5.15, 4.15, 4.0, 1.6
JST_PANEL = 1.8

# --- Print settings --------------------------------------------------------
WALL = 2.4
FIT = 0.3                          # clearance per side around parts
M3_PILOT, M3_CLEAR, M3_HEAD = 2.6, 3.4, 6.4
M2_PILOT, M2_CLEAR, M2_HEAD = 1.7, 2.4, 4.4

HERE = os.path.dirname(os.path.abspath(__file__))
SCENE = "Zopf Housings"


# --- Geometry helpers ------------------------------------------------------
def prism(points, z0, z1):
    """Solid from a counter-clockwise outline."""
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in points]
    hi = [bm.verts.new((x, y, z1)) for x, y in points]
    bm.faces.new(reversed(lo))
    bm.faces.new(hi)
    for i in range(len(points)):
        j = (i + 1) % len(points)
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    return bm


def box(x0, x1, y0, y1, z0, z1):
    return prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)


def rbox(x0, x1, y0, y1, z0, z1, r, n=10):
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return prism(pts, z0, z1)


def cplate(x0, x1, y0, y1, z0, z1, r, ch, n=10):
    """Rounded plate with a 45 degree bevel around its top edge."""
    bm = rbox(x0, x1, y0, y1, z0, z1, r, n)
    bm.verts.ensure_lookup_table()
    m = len(bm.verts) // 2
    inner = rbox(x0 + ch, x1 - ch, y0 + ch, y1 - ch, 0, 1, r - ch, n)
    inner.verts.ensure_lookup_table()
    lo = [bm.verts[i] for i in range(m)]
    low = [v.co.copy() for v in lo]
    top = [inner.verts[i].co.copy() for i in range(m)]
    inner.free()
    bm.free()
    bm = bmesh.new()
    rings = [[bm.verts.new((c.x, c.y, z)) for c in ring]
             for ring, z in ((low, z0), (low, z1 - ch), (top, z1))]
    bm.faces.new(reversed(rings[0]))
    bm.faces.new(rings[2])
    for a, b in zip(rings, rings[1:]):
        for i in range(m):
            j = (i + 1) % m
            bm.faces.new((a[i], a[j], b[j], b[i]))
    return bm


def slot(x, y0, y1, width, slant, z0, z1):
    """Slanted parallelogram slot, a speed-stripe look."""
    return prism([(x, y0), (x + width, y0), (x + width + slant, y1), (x + slant, y1)], z0, z1)


def cyl(x, y, z0, z1, d, n=40):
    return prism([(x + d / 2 * math.cos(2 * math.pi * i / n),
                   y + d / 2 * math.sin(2 * math.pi * i / n)) for i in range(n)], z0, z1)


def cone(x, y, z0, z1, d0, d1, n=40):
    bm = cyl(0, 0, z0, z1, d0, n)
    for v in bm.verts:
        if v.co.z > (z0 + z1) / 2:
            v.co.x, v.co.y = v.co.x * d1 / d0, v.co.y * d1 / d0
    return moved(bm, Matrix.Translation((x, y, 0)))


def moved(bm, matrix):
    bm.transform(matrix)
    return bm


def new_object(name, bm, collection):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def combine(obj, bm, operation, scene):
    """Boolean one solid into obj."""
    tool = new_object("tmp", bm, scene.collection)
    mod = obj.modifiers.new("b", "BOOLEAN")
    mod.operation, mod.solver, mod.object = operation, "MANIFOLD", tool
    with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
        scene.view_layers[0].update()
        deps = scene.view_layers[0].depsgraph
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(deps))
    old = obj.data
    obj.modifiers.clear()
    obj.data = mesh
    bpy.data.meshes.remove(old)
    mesh.name = obj.name
    tool_mesh = tool.data
    bpy.data.objects.remove(tool)
    bpy.data.meshes.remove(tool_mesh)


def build(name, base, adds, cuts, collection, scene):
    obj = new_object(name, base, collection)
    for bm in adds:
        combine(obj, bm, "UNION", scene)
    for bm in cuts:
        combine(obj, bm, "DIFFERENCE", scene)
    return obj


def jst_cutout(depth0, depth1):
    """JST SM panel hole in the XY plane, key towards +Y, cut along Z."""
    c = 0.1  # extra per side for printing
    return [
        box(-JST_A / 2 - c, JST_A / 2 + c, -JST_HA / 2 - c, JST_HA / 2 + c, depth0, depth1),
        box(-JST_B / 2 - c, JST_B / 2 + c, -JST_HB / 2 - c, JST_HB / 2 + c, depth0, depth1),
        box(-JST_KEY_W / 2 - c, JST_KEY_W / 2 + c, 0, JST_HA / 2 + JST_KEY_H + c, depth0, depth1),
    ]


# --- Layout: servo housing ---------------------------------------------------
# z = away from the head, y = up, shaft at x = 0. The servo stands upright with
# the shaft (and its lead) at the lower end, directly above the connector.
S_X = 7.0                          # inside half width
S_Y1 = 39.3                        # inside height; bottom inside face is y = 0
S_SIDE = 2.0                       # side walls; the bottom wall is the 1.8 mm JST panel
SY = 22.5                          # servo centre
S_SHAFT_Y = SY - SERVO_L / 2 + SERVO_SHAFT
S_RIM = WALL + 24.0
COVER = 4.0
S_BOSS_R = 2.75
S_BOSSES = [(-10.6, 4.5), (10.6, 4.5), (0, S_Y1 + S_SIDE + 1.2)]
S_PLATE = 3.0                      # base plate: elastic slots and comb screws
S_PLATE_X, S_PLATE_Y1 = 21.0, 46.0
COMB_SCREWS = [(-15.5, 38.0), (15.5, 38.0)]
S_JST_Z = WALL + 11.0

# --- Layout: main box --------------------------------------------------------
# Battery holder (y = 0..68), electronics bay behind it. Switch, LEDs and button share one end.
M_WALL, M_LID = 2.0, 2.4
M_X, M_Z = BATTERY[0] + 2 * FIT, 21.0           # inside
M_BAY = BATTERY[1] + 2 * FIT + 1.2              # start of the electronics bay
M_Y = M_BAY + BOARD[1] + 1.0
M_RIM = M_WALL + M_Z
M_POSTS = [(2.3, M_Y - 2.3), (M_X - 2.3, M_Y - 2.3)]
M_POST_R = 2.3
M_HOOKS = (18.0, M_X - 18.0)
B_X, B_Y, B_Z = 0.3, M_BAY + 0.5, M_WALL + 2.5  # board corner, underside
B_TOP = B_Z + BOARD[2]


def hole(col, row):
    """Position of a perfboard hole (2.54 mm grid, 25 x 9 holes)."""
    return B_X + 2.02 + 2.54 * col, B_Y + 2.34 + 2.54 * row


LEDS = [hole(c, 8) for c in (4.5, 8.5, 12.5)]   # Chill, Sport, Freestyle
BUTTON = hole(20.5, 6)
NANO_Y = hole(0, 3)[1]
NANO_X = hole(9, 3)[0] - 22.5      # socket ends 1 mm before the wall, so the board drops straight in
CAPACITOR, FUSE = (B_X + 51.5, B_Y + 4.5), (B_X + 61.0, B_Y + 9.8)   # from hardware/pcb/zopf.kicad_pcb
# all soldered holes of the PCB (board coordinates), for checking the space below the board
PCB_PADS = [(7.1 + 2.54 * i, y) for i in range(15) for y in (2.34, 17.58)] + [
    (53.25, 4.5), (49.75, 4.5), (49.0, 11.7), (51.54, 11.7), (50.5, 23.0), (53.04, 23.0),
    (50.84, 19.83), (57.34, 19.83), (50.84, 15.33), (57.34, 15.33), (57.4, 2.0), (59.94, 2.0), (62.48, 2.0),
    (56.6, 12.35), (56.6, 7.25), (26.52, 20.48), (18.9, 20.48), (16.12, 20.48), (8.5, 20.48), (32.2, 20.48),
    (39.82, 20.48)] + [(c + s, 22.66) for c in (13.45, 23.61, 33.77) for s in (-1.27, 1.27)]
LED_TIP = 0.5                      # LEDs stick out of the lid by this much
LED_SEAT = M_RIM + M_LID + LED_TIP - LED_H     # underside of the LED rim
STAND_TOP, SHELF_TOP = LED_SEAT + 1.0, B_TOP + 14.0
M_JST_Y, M_JST_Z = NANO_Y - 1.0, 14.6
M_SW_X, M_SW_Z, M_SW_SKIN = 44.4, 16.4, 1.0     # switch in the end wall, 1 mm of wall in front of it


def servo_box(col, sc):
    obj = build("Servo box", rbox(-S_X - S_SIDE, S_X + S_SIDE, -JST_PANEL, S_Y1 + S_SIDE, 0, S_RIM, 1.8),
                [rbox(-S_PLATE_X, S_PLATE_X, 0.5, S_PLATE_Y1, 0, S_PLATE, 3)]
                + [cyl(x, y, 0, S_RIM, 2 * S_BOSS_R) for x, y in S_BOSSES],
                [box(-S_X, S_X, 0, S_Y1, WALL, S_RIM + 1)]
                + [cyl(x, y, S_RIM - 9, S_RIM + 1, M2_PILOT, 24) for x, y in S_BOSSES]
                + [cyl(x, y, -1, S_PLATE + 1, M3_CLEAR) for x, y in COMB_SCREWS]
                # slots for a 20 mm elastic band
                + [rbox(x, x + 4, 3, 25, -1, S_PLATE + 1, 1.2) for x in (-18.2, 14.2)], col, sc)
    to_wall = Matrix.Translation((0, 0, S_JST_Z)) @ Matrix.Rotation(math.radians(90), 4, "X")
    for bm in jst_cutout(-1, JST_PANEL + 1):
        combine(obj, moved(bm, to_wall), "DIFFERENCE", sc)
    return obj


def servo_cover(col, sc):
    z0, z1 = S_RIM, S_RIM + COVER
    cuts = [box(-SERVO_W / 2 - FIT, SERVO_W / 2 + FIT,
                SY - SERVO_L / 2 - FIT, SY + SERVO_L / 2 + FIT, z0 - 1, z1 + 1)]
    cuts += [cyl(0, SY + d, z0 - 1, z1 + 1, M2_PILOT, 24) for d in (-SERVO_HOLES / 2, SERVO_HOLES / 2)]
    for x, y in S_BOSSES:
        cuts += [cyl(x, y, z0 - 1, z1 + 1, M2_CLEAR), cyl(x, y, z0 + 2, z1 + 1, M2_HEAD)]
    return build("Servo cover", cplate(-S_X - S_SIDE, S_X + S_SIDE, -JST_PANEL, S_Y1 + S_SIDE, z0, z1, 1.8, 1.0),
                 [cyl(x, y, z0, z1, 2 * S_BOSS_R) for x, y in S_BOSSES], cuts, col, sc)


def comb(col, sc):
    y0, y1, back = 29.0, S_PLATE_Y1, -7.0
    obj = build("Hair comb", rbox(-S_PLATE_X, S_PLATE_X, y0, y1, back, 0, 3), [], [], col, sc)
    count, length, thick = 8, 45.0, 2.6
    for i in range(count):
        x = -19 + 38 * i / (count - 1)
        root, tip = 1.6, 0.9
        tooth = [(x - root, y0 + 2)]
        tooth += [(x + tip * math.cos(a), y0 - length + tip + tip * math.sin(a))
                  for a in (math.pi * (1 + k / 8) for k in range(9))]
        tooth += [(x + root, y0 + 2)]
        combine(obj, prism(tooth, back, back + thick), "UNION", sc)
    for x, y in COMB_SCREWS:
        combine(obj, cyl(x, y, back + 1, 1, M3_PILOT), "DIFFERENCE", sc)
    return obj


# --- Ponytail ring: extends the servo arm, the hair lies in an open ring -----
R_Z = S_RIM + 7.0                  # underside, level with the underside of the servo arm
R_IN, R_WALL, R_DEPTH = 13.0, 4.0, 8.0
R_ARM = 38.0                       # shaft to the middle of the ring
R_CZ = R_Z + R_IN + R_WALL         # centre height of the ring
R_GROOVE = (30, 38)                # degrees; notch for the small hair elastic


def horn_outline(gap):
    """Outline of the servo arm pointing down (-y), widened by gap."""
    hub, tip, pts = HORN_HUB / 2 + gap, HORN_TIP / 2 + gap, []
    for i in range(33):
        a = math.pi * i / 32
        pts.append((hub * math.cos(a), hub * math.sin(a)))
    for i in range(33):
        a = math.pi * (1 + i / 32)
        pts.append((tip * math.cos(a), -HORN_L + tip * math.sin(a)))
    return pts


def ring_section(inset):
    """Open ring seen along the ponytail; 45 degree flanks below, so it prints without support."""
    ri, ro, k = R_IN + inset, R_IN + R_WALL - inset, math.tan(math.radians(22.5))
    pol = lambda r, deg: (r * math.cos(math.radians(deg)), r * math.sin(math.radians(deg)))
    side = []                      # right outer side, bottom to top
    for deg in range(0, 47, 2):
        side.append(pol(ro - (1.6 if R_GROOVE[0] <= deg <= R_GROOVE[1] else 0), deg))
    outer = [(ro * k, -ro), (ro, -ro * k)] + side
    inner = [pol(ri, 46 - 272 * i / 68) for i in range(69)]
    return outer + inner + [(-x, z) for x, z in reversed(outer)]


def tail_ring(col, sc):
    y = S_SHAFT_Y
    ring = bmesh.new()
    loops = []
    for dy, inset in ((-R_DEPTH / 2, 1.2), (-R_DEPTH / 2 + 1.2, 0), (R_DEPTH / 2 - 1.2, 0), (R_DEPTH / 2, 1.2)):
        loops.append([ring.verts.new((x, y - R_ARM + dy, R_CZ + z)) for x, z in ring_section(inset)])
    ring.faces.new(loops[0])
    ring.faces.new(reversed(loops[-1]))
    for a, b in zip(loops, loops[1:]):
        for i in range(len(a)):
            j = (i + 1) % len(a)
            ring.faces.new((a[i], a[j], b[j], b[i]))
    pocket = lambda gap, z0, z1: moved(prism(horn_outline(gap), z0, z1), Matrix.Translation((0, y, 0)))
    adds = [cplate(-6.5, 6.5, y - 20, y + 6.5, R_Z, R_Z + 5, 4, 1),
            rbox(-6.5, 6.5, y - R_ARM + 1, y, R_Z, R_Z + R_WALL, .5)]
    cuts = [pocket(.2, R_Z - 1, R_Z + HORN_T + .1),                # the servo arm lies in here
            cyl(0, y, R_Z - 1, R_Z + 6, HORN_HUB + .5, 64),        # hub, and access to its screw
            rbox(-M2_CLEAR / 2, M2_CLEAR / 2, y - 16.5, y - 6.5, R_Z, R_Z + 6, 1.1)]  # two M2x6 into the arm
    return build("Tail ring", ring, adds, cuts, col, sc)


def main_box(col, sc):
    w, rim = M_WALL, M_RIM
    cuts = [box(0, M_X, 0, M_Y, w, rim + 1)]
    obj = build("Main box", rbox(-w, M_X + w, -w, M_Y + w, 0, rim, 3), [], cuts, col, sc)
    adds = [box(x0, x1, M_BAY - 1.2, M_BAY, w - 1, w + 9) for x0, x1 in ((12, 24), (M_X - 24, M_X - 12))]
    # rails under the board: both ends and next to the push button
    adds += [box(x0, x1, B_Y, B_Y + BOARD[1], w - 1, B_Z) for x0, x1 in ((-1, 1.5), (M_X - 1.5, M_X + 1))]
    adds += [box(46.0, 47.2, B_Y + 2, B_Y + BOARD[1] - 2, w - 1, B_Z)]
    # ribs that locate the board: 0.15 mm play on every side
    for x0, x1 in ((12, 24), (M_X - 24, M_X - 12)):
        adds += [box(x0, x1, M_BAY - 0.5, B_Y - 0.15, w - 1, B_TOP), box(x0, x1, B_Y + BOARD[1] + 0.15, M_Y + 1, w - 1, B_TOP)]
    adds += [box(x0, x1, B_Y + 5, B_Y + 15, w - 1, B_TOP) for x0, x1 in ((-1, B_X - 0.15), (B_X + BOARD[0] + 0.15, M_X + 1))]
    for x, y in M_POSTS:
        wx = -1 if x < M_X / 2 else M_X + 1
        adds += [cyl(x, y, w - 1, rim, 2 * M_POST_R), box(min(x, wx), max(x, wx), y - M_POST_R, M_Y + 1, w - 1, rim),
                 box(x - M_POST_R, x + M_POST_R, y, M_Y + 1, w - 1, rim)]
    half, t = SWITCH[0] / 2 + 0.2, SWITCH[1] / 2 + 0.2
    for bm in adds:
        combine(obj, bm, "UNION", sc)
    cuts = [cyl(x, y, rim - 10, rim + 1, M2_PILOT, 24) for x, y in M_POSTS]
    cuts += [box(x - 6.4, x + 6.4, -1.2, 0.1, rim - 2.1, rim - 0.85) for x in M_HOOKS]
    # shallow switch recess inside (nothing may stick out over the board), slot for the lever
    cuts += [box(M_SW_X - half, M_SW_X + half, M_Y - 6, M_Y + w - M_SW_SKIN, M_SW_Z - t, M_SW_Z + t),
             box(M_SW_X - 3.0, M_SW_X + 3.0, M_Y, M_Y + w + 1, M_SW_Z - 1.2, M_SW_Z + 1.2)]
    # connector
    cuts += [box(M_X - 0.1, M_X + w - JST_PANEL, M_JST_Y - 8.5, M_JST_Y + 8.5, M_JST_Z - 5.5, M_JST_Z + 5.5)]
    to_wall = Matrix(((0, 0, 1, M_X), (1, 0, 0, M_JST_Y), (0, 1, 0, M_JST_Z), (0, 0, 0, 1)))
    cuts += [moved(bm, to_wall) for bm in jst_cutout(-1, w + 1)]
    for bm in cuts:
        combine(obj, bm, "DIFFERENCE", sc)
    return obj


def main_lid(col, sc):
    z, top = M_RIM, M_RIM + M_LID
    adds = []
    for x in M_HOOKS:  # hooks into the wall at the battery end, screws at the other end
        adds += [box(x - 6, x + 6, 0.25, 1.6, z - 1.9, z + 1), box(x - 6, x + 6, -0.9, 1.0, z - 1.9, z - 1.05)]
    adds += [box(6, M_X - 6, y, y + 1.6, z - 1.6, z + 1) for y in (14, 34, 54)]     # press on the holder
    # fork that presses the slide switch against the wall
    behind = M_Y + M_WALL - M_SW_SKIN - SWITCH[2] - 0.15
    adds += [box(min(a, b), max(a, b), behind - 1.8, behind, M_SW_Z - 1.6, z + 1)
             for a, b in ((M_SW_X + e * (SWITCH[0] / 2 - 1.7), M_SW_X + e * (SWITCH[0] / 2 - 0.1)) for e in (-1, 1))]
    adds += [box(M_SW_X + 7, M_X - 6, M_Y - 1.5, M_Y - 0.3, z - 1.2, z + 1)]        # locating lip
    # hold the board down at three corners and through the LED stand
    adds += [cyl(6.7, LEDS[0][1], B_TOP + 0.2, z + 1, 3.2), cyl(63.6, 88.8, B_TOP + 0.2, z + 1, 3.2),
             box(0.3, 2.3, B_Y + 0.3, B_Y + 3.6, B_TOP + 0.2, z + 1),
             cyl((LEDS[1][0] + LEDS[2][0]) / 2, LEDS[0][1], SHELF_TOP + 0.2, z + 1, 3.2)]
    cuts = []
    for x, y in M_POSTS:
        cuts += [cyl(x, y, z - 1, top + 1, M2_CLEAR), cyl(x, y, top - 1.2, top + 1, M2_HEAD)]
    cuts += [cyl(x, y, z - 3, top + 1, 3.3) for x, y in LEDS]
    cuts += [cone(x, y, z - 0.01, z + 1.2, 5.4, 3.3) for x, y in LEDS]              # guides the LEDs into their holes
    cuts += [cyl(*BUTTON, z - 3, top + 1, 9.2)]
    # engraved: 1, 2 and 3 slashes for the modes, speed stripes over the battery
    e = top - 0.6
    for n, (x, y) in enumerate(LEDS, 1):
        cuts += [slot(x - 1.35 * n - 0.6 + 2.7 * i, y - 9.5, y - 4, 1.4, 1.5, e, top + 1) for i in range(n)]
    cuts += [slot(8 + 6.2 * i, 9, 58 - 7 * i, 3.0, (49 - 7 * i) * .25, e, top + 1) for i in range(6)]
    return build("Main lid", cplate(-M_WALL, M_X + M_WALL, -M_WALL, M_Y + M_WALL, z, top, 3, 1.4),
                 adds, cuts, col, sc)


def led_stand(col, sc):
    """Stands on the board and stays in: holds the three LEDs at the right height, their legs apart.

    Printed lying on its back, so the leg slots are open towards the top."""
    back, front, foot = B_Y + 24.8, B_Y + 20.4, B_Y + 22.0     # the foot leaves room for the resistors
    adds, cuts = [], []
    for x, y in LEDS:
        adds += [box(x - 3, x + 3, foot, back, B_TOP, STAND_TOP), box(x - 3, x + 3, front, back, B_TOP + 3.4, STAND_TOP)]
        cuts += [box(x + s - .5, x + s + .5, front - 1, y + .5, B_TOP - 1, STAND_TOP + 1) for s in (-1.27, 1.27)]
        cuts += [box(x - 2.4, x + 2.4, front - 1, y + 1.2, B_TOP - 1, B_TOP + .8),             # solder joints
                 cyl(x, y, LED_SEAT, STAND_TOP + 1, LED_RIM + .4, 48),
                 box(x - LED_RIM / 2 - .2, x + LED_RIM / 2 + .2, front - 1, y, LED_SEAT, STAND_TOP + 1)]
    adds.append(box(LEDS[1][0], LEDS[2][0], front + .4, back, SHELF_TOP - 2, SHELF_TOP))       # the lid presses here
    return build("LED stand", box(LEDS[0][0] - 1, LEDS[2][0] + 1, B_Y + 23.4, back, B_TOP, SHELF_TOP), adds, cuts, col, sc)


def button_cap(col, sc):
    """Sits loosely on the push button and sticks out 1 mm above the lid."""
    x, y = BUTTON
    stem = B_TOP + TACT_H
    return build("Button cap", cyl(x, y, stem - 1.1, M_RIM + M_LID + 1, 8.6, 64),
                 [cyl(x, y, M_RIM - 1.6, M_RIM - 0.4, 11, 64)], [cyl(x, y, stem - 2, stem + 0.1, 4.0)], col, sc)


def fit_test(col, sc):
    """Small coupon: check connector snap, M3 pilot and servo pilot first."""
    cuts = [moved(bm, Matrix.Translation((12, 9, 0))) for bm in jst_cutout(-1, 5)]
    cuts += [cyl(27, 4, -1, 9, M3_PILOT), cyl(28, 14.5, -1, 9, M2_PILOT, 24), cyl(24.5, 10, -1, 9, 3.3)]  # M3, M2, LED
    return build("Fit test", box(0, 31, 0, 18, 0, JST_PANEL),
                 [box(22, 31, 0, 18, 0, 6)], cuts, col, sc)


def dummies(col):
    """Simplified components, only for checking the fit."""
    z = S_RIM
    servo = [box(-SERVO_W / 2, SERVO_W / 2, SY - SERVO_L / 2, SY + SERVO_L / 2, z - 23.5, z + 1.5),
             box(-SERVO_W / 2, SERVO_W / 2, SY - SERVO_EARS / 2, SY + SERVO_EARS / 2, z - 2.5, z),
             cyl(0, S_SHAFT_Y, z + 1.5, z + 9.5, 4.8)]
    bx, by = B_X, B_Y
    (cx, cy), (fx, fy), (tx, ty) = CAPACITOR, FUSE, BUTTON
    out = {
        "Battery holder 4x AAA": box(FIT, FIT + BATTERY[0], FIT, FIT + BATTERY[1], M_WALL, M_WALL + BATTERY[2]),
        "Perfboard": prism([(bx, by), (bx + BOARD[0], by), (bx + BOARD[0], by + 20.4), (bx + BOARD[0] - 4.6, by + 20.4),
                            (bx + BOARD[0] - 4.6, by + BOARD[1]), (bx + 4.6, by + BOARD[1]), (bx + 4.6, by + 20.4),
                            (bx, by + 20.4)], B_Z, B_TOP),
        "USB socket": box(NANO_X - 1.6, NANO_X + 7.4, NANO_Y - 3.9, NANO_Y + 3.9, B_TOP + NANO_LIFT + 1.6, B_TOP + NANO_LIFT + 5.5),
        "Nano": box(NANO_X, NANO_X + 45, NANO_Y - 9, NANO_Y + 9, B_TOP, B_TOP + NANO_LIFT + 5.5),
        "Capacitor": cyl(cx, cy, B_TOP, B_TOP + 12.5, 8),
        "Slide switch": box(M_SW_X - SWITCH[0] / 2, M_SW_X + SWITCH[0] / 2, M_Y + M_WALL - M_SW_SKIN - SWITCH[2],
                            M_Y + M_WALL - M_SW_SKIN, M_SW_Z - SWITCH[1] / 2, M_SW_Z + SWITCH[1] / 2),
        "Slide switch pins": box(M_SW_X - 3, M_SW_X + 3, M_Y + M_WALL - M_SW_SKIN - SWITCH[2] - 3.5,
                                 M_Y + M_WALL - M_SW_SKIN - SWITCH[2], M_SW_Z - 0.3, M_SW_Z + 0.3),
        "Fuse": cyl(fx, fy, B_TOP, B_TOP + 3.2, 7.4),
        "Push button": box(tx - 3, tx + 3, ty - 3, ty + 3, B_TOP, B_TOP + 3.5),
        "Push button stem": cyl(tx, ty, B_TOP + 3.5, B_TOP + TACT_H, 3.5),
        **{f"LED {i + 1}": cyl(x, y, LED_SEAT + 1, LED_SEAT + LED_H, 3.0) for i, (x, y) in enumerate(LEDS)},
        **{f"LED rim {i + 1}": cyl(x, y, LED_SEAT, LED_SEAT + 1, LED_RIM) for i, (x, y) in enumerate(LEDS)},
        **{f"LED leg {i + 1}{s}": box(x + d - .25, x + d + .25, y - .25, y + .25, B_Z - 1.9, LED_SEAT)
           for i, (x, y) in enumerate(LEDS) for s, d in (("+", -1.27), ("-", 1.27))},
        **{f"Joint {i}": cyl(bx + x, by + y, B_Z - 2, B_Z, 2.0, 12) for i, (x, y) in enumerate(PCB_PADS) if i < len(PCB_PADS) - 6},
        **{f"Resistor {i + 1}": box(bx + x, bx + x + 7.6, by + 19.2, by + 21.75, B_TOP, B_TOP + 2.7) for i, x in enumerate((8.5, 18.9, 32.2))},
        "Servo body": servo[0], "Servo ears": servo[1], "Servo shaft": servo[2],
        "Servo horn": moved(prism(horn_outline(0), R_Z, R_Z + HORN_T), Matrix.Translation((0, S_SHAFT_Y, 0))),
        "Servo plug flange": box(-5.25, 5.25, 0, 2.5, S_JST_Z - 3.7, S_JST_Z + 3.7),
        "Main plug flange": box(M_X - 2.3, M_X + 0.1, M_JST_Y - 5.25, M_JST_Y + 5.25, M_JST_Z - 3.7, M_JST_Z + 3.7),
    }
    return [new_object(k, v, col) for k, v in out.items()]


# --- Checks and export -----------------------------------------------------
def insertion_check(comps, box_part):
    """Move the soldered board into the box: connector side first and tilted, then down. Returns collisions."""
    from mathutils.bvhtree import BVHTree
    moving = ("Perfboard", "Nano", "USB", "Capacitor", "Fuse", "Push", "LED", "Resistor", "Joint")
    tree = lambda o, m=Matrix(): BVHTree.FromPolygons([m @ v.co for v in o.data.vertices], [p.vertices[:] for p in o.data.polygons])
    still = {"main_box": tree(box_part), **{o.name: tree(o) for o in comps if o.name.startswith("Main plug")}}
    corner = Vector((B_X + BOARD[0], 0, B_Z))
    side = lambda deg: min(0, 0.4 - 5 * math.sin(math.radians(deg)))   # parts lean over the edge while tilted
    steps = [(25, -4.6, 40 - 2 * i) for i in range(20)] + [(25, -4.6 + (side(25) + 4.6) * i / 12, .4) for i in range(13)]
    steps += [(25 - i, side(25 - i), .4) for i in range(25)] + [(0, 0, .3), (0, 0, .05)]
    hits = {}
    for deg, dx, dz in steps:
        m = Matrix.Translation(corner + Vector((dx, 0, dz))) @ Matrix.Rotation(math.radians(deg), 4, "Y") @ Matrix.Translation(-corner)
        for o in comps + [bpy.data.objects["LED stand"]]:
            if o.name.startswith(moving):
                t = tree(o, m)
                for k, other in still.items():
                    if t.overlap(other):
                        hits.setdefault(f"{o.name} / {k}", (deg, dx, dz))
    return hits


def mesh_report(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bad = sum(1 for e in bm.edges if not e.is_manifold)
    seen, shells = set(), 0
    for v in bm.verts:
        if v in seen:
            continue
        shells += 1
        stack = [v]
        while stack:
            w = stack.pop()
            if w not in seen:
                seen.add(w)
                stack += [e.other_vert(w) for e in w.link_edges]
    vol = bm.calc_volume(signed=True)
    bm.free()
    return {"open_edges": bad, "shells": shells, "cm3": round(vol / 1000, 1),
            "size": [round(d, 1) for d in obj.dimensions]}


def overlap(a, b, scene):
    probe = bpy.data.objects.new("probe", a.data.copy())
    scene.collection.objects.link(probe)
    bm = bmesh.new()
    bm.from_mesh(b.data)
    combine(probe, bm, "INTERSECT", scene)
    bm = bmesh.new()
    bm.from_mesh(probe.data)
    vol = bm.calc_volume() if bm.faces else 0.0
    bm.free()
    mesh = probe.data
    bpy.data.objects.remove(probe)
    bpy.data.meshes.remove(mesh)
    return round(vol, 2)


def export_stl(obj, path, flip, back=False):
    """Write a binary STL (mm) lying in its print orientation."""
    import struct
    mesh = obj.data.copy()
    if back:  # lies on its +y side
        mesh.transform(Matrix.Rotation(-math.pi / 2, 4, "X"))
    if flip:
        mesh.transform(Matrix.Rotation(math.pi, 4, "X"))
    low = Vector([min(v.co[i] for v in mesh.vertices) for i in range(3)])
    mesh.transform(Matrix.Translation(-low))
    mesh.calc_loop_triangles()
    with open(path, "wb") as fh:
        fh.write(b"zopf".ljust(80, b" ") + struct.pack("<I", len(mesh.loop_triangles)))
        for tri in mesh.loop_triangles:
            fh.write(struct.pack("<3f", *tri.normal))
            for i in tri.vertices:
                fh.write(struct.pack("<3f", *mesh.vertices[i].co))
            fh.write(b"\0\0")
    bpy.data.meshes.remove(mesh)


def material(name, rgba):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = rgba
    return mat


def main():
    old = bpy.data.scenes.get(SCENE)
    if old:  # rebuild only our own scene
        for obj in list(old.collection.all_objects):
            bpy.data.objects.remove(obj)
        for col in list(old.collection.children):
            bpy.data.collections.remove(col)
    sc = old or bpy.data.scenes.new(SCENE)
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 0.001
    sc.unit_settings.length_unit = "MILLIMETERS"
    cols = {}
    for name in ("Print parts", "Components (reference)"):
        cols[name] = bpy.data.collections.new(name)
        sc.collection.children.link(cols[name])
    p = cols["Print parts"]

    parts = {f.__name__: f(p, sc) for f in
             (servo_box, servo_cover, comb, tail_ring, main_box, main_lid, led_stand, button_cap, fit_test)}
    comps = dummies(cols["Components (reference)"])
    report = {k: mesh_report(o) for k, o in parts.items()}

    names = list(parts)
    clashes = {}
    everything = [(k, parts[k]) for k in names if k != "fit_test"] + [(o.name, o) for o in comps]
    bounds = {k: ([min(v.co[q] for v in o.data.vertices) for q in range(3)],
                  [max(v.co[q] for v in o.data.vertices) for q in range(3)]) for k, o in everything}
    servo_side = lambda k: "ervo" in k or k in ("comb", "tail_ring")
    for i, (ka, a) in enumerate(everything):
        for kb, b in everything[i + 1:]:
            if servo_side(ka) != servo_side(kb):
                continue
            (la, ha), (lb, hb) = bounds[ka], bounds[kb]
            if ka == "Perfboard" and kb.startswith("LED leg") or {ka, kb} == {"Nano", "USB socket"}:
                continue  # legs go through the holes
            if any(la[q] >= hb[q] or lb[q] >= ha[q] for q in range(3)):
                continue
            v = overlap(a, b, sc)
            if v > 0.01:
                clashes[f"{ka} / {kb}"] = v

    # turn the ring through the whole swing (60 degrees each way, plus reserve for the arm's teeth)
    probe = parts["tail_ring"].copy()
    fixed = [(k, o) for k, o in everything if servo_side(k) and k not in ("tail_ring", "Servo horn", "Servo shaft")]
    axis = Matrix.Translation((0, S_SHAFT_Y, 0))
    for deg in range(-75, 76, 15):
        probe.data = parts["tail_ring"].data.copy()
        probe.data.transform(axis @ Matrix.Rotation(math.radians(deg), 4, "Z") @ axis.inverted())
        for k, o in fixed:
            v = overlap(probe, o, sc)
            if v > 0.01:
                clashes[f"tail_ring at {deg} / {k}"] = v
    bpy.data.objects.remove(probe)

    clashes.update({"INSERT " + k: v for k, v in insertion_check(comps, parts["main_box"]).items()})

    os.makedirs(os.path.join(HERE, "stl"), exist_ok=True)
    for k, o in parts.items():
        export_stl(o, os.path.join(HERE, "stl", k + ".stl"), flip=(k == "main_lid"), back=(k == "led_stand"))

    colors = {"servo_box": (.12, .35, .6, 1), "servo_cover": (.35, .65, .9, 1), "comb": (.9, .45, .2, 1), "tail_ring": (.9, .45, .2, 1),
              "main_box": (.12, .35, .6, 1), "main_lid": (.35, .65, .9, 1), "button_cap": (.9, .45, .2, 1), "led_stand": (.9, .45, .2, 1), "fit_test": (.5, .5, .5, 1)}
    for k, o in parts.items():
        o.data.materials.clear()
        o.data.materials.append(material("zopf " + k, colors[k]))
    for o in comps:
        o.data.materials.append(material("zopf component", (.95, .8, .25, 1)))
    # Exploded view, servo side left, main box right
    for o in list(parts.values()) + comps:
        o.location = (0, 0, 0) if servo_side(o.name.lower()) or o in (parts["comb"], parts["tail_ring"]) else (62, -25, 0)
    parts["comb"].location.z = -14
    parts["servo_cover"].location.z = 30
    parts["tail_ring"].location.z = 46
    for o in comps:
        if o.name.startswith("Servo"):
            o.location.z = 30
    parts["main_lid"].location.z = 45
    parts["button_cap"].location.z = 30
    parts["led_stand"].location.z = 24
    parts["fit_test"].location = (0, -65, 0)
    return sc, report, clashes


if __name__ in ("__main__", "zopf_live"):
    scene, report, clashes = main()
    print("REPORT", report)
    print("CLASHES", clashes)
    if bpy.app.background:
        for other in [s for s in bpy.data.scenes if s != scene]:
            bpy.data.scenes.remove(other)
        bpy.ops.outliner.orphans_purge(do_recursive=True)
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        scene.collection.objects.link(cam)
        scene.camera = cam
        cam.data.type, cam.data.ortho_scale, cam.data.clip_end = "ORTHO", 228, 2000
        scene.world = bpy.data.worlds.new("World")
        scene.world.color = (.85, .85, .85)
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "MATERIAL"
        scene.display.shading.show_cavity = True
        scene.render.resolution_x, scene.render.resolution_y = 1500, 1000
        scene.render.image_settings.file_format = "PNG"
        out = os.environ.get("ZOPF_RENDER_DIR", HERE)
        views = {"preview": (.45, -.8, .75), "bottom": (.5, -.7, -.7)} if "ZOPF_RENDER_DIR" in os.environ \
            else {"preview": (.45, -.8, .75)}
        for name, d in views.items():
            d = Vector(d).normalized()
            cam.location = Vector((66, 26, 22)) + d * 500
            cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
            scene.render.filepath = os.path.join(out, name + ".png")
            bpy.ops.render.render(write_still=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "zopf_housings.blend"))
