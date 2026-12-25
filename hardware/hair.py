"""Back of a head with a high ponytail, for the action scene (pictures only, not for printing).

All positions are in mm in head space: x = right, y = forward (the back of the
head faces -y), z = up. The ponytail is simulated with Blender's own Hair Dynamics
(needs Blender 5.3 or newer): 150 guide strands collide with ring, housing and body; thousands of rendered hairs follow them through geometry nodes.
"""
import hashlib
import math
import os
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

SKULL_C, SKULL_R = np.array((0.0, 5.0, 15.0)), np.array((77.0, 97.0, 99.0))
TIE_EL = math.radians(42)              # how high the ponytail sits
SERVO_AT = (0.0, -103.0, -12.0)        # servo housing under the ponytail, comb pushed into the hair
TAIL_LENGTH, GUIDES, POINTS = 400.0, 150, 28

TIE_DIR = np.array((0.0, -math.cos(TIE_EL), math.sin(TIE_EL)))
_n = TIE_DIR / SKULL_R
TIE_N = _n / np.linalg.norm(_n)        # surface normal at the hair tie
TIE_AT = SKULL_C + SKULL_R * TIE_DIR + TIE_N * 10


# --- Materials -----------------------------------------------------------------
def hair_material(mat):
    m = mat("hair", (.09, .042, .02), .30, bevel=0)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    at, ramp = nt.nodes.new("ShaderNodeAttribute"), nt.nodes.new("ShaderNodeValToRGB")
    at.attribute_name = "tint"
    ramp.color_ramp.elements[0].color = (.030, .013, .006, 1)
    ramp.color_ramp.elements[1].color = (.23, .115, .052, 1)
    nt.links.new(at.outputs["Fac"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], b.inputs["Base Color"])
    b.inputs["Specular IOR Level"].default_value = .6
    return m


def skin_material(mat):
    m = mat("skin", (.56, .31, .215), .55, bevel=0, sss=.25)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Subsurface Radius"].default_value = (3.0, 1.2, .6)
    noise, bump, co = (nt.nodes.new("ShaderNode" + n) for n in ("TexNoise", "Bump", "TexCoord"))
    noise.inputs["Scale"].default_value = .9
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = .12, .15
    nt.links.new(co.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], b.inputs["Normal"])
    return m


def cloth_material(mat):
    m = mat("sports shirt", (.012, .012, .013), .92, bevel=0)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Specular IOR Level"].default_value = .15
    b.inputs["Sheen Weight"].default_value, b.inputs["Sheen Roughness"].default_value = .12, .5
    fine, folds, b1, b2, co = (nt.nodes.new("ShaderNode" + n) for n in ("TexNoise", "TexNoise", "Bump", "Bump", "TexCoord"))
    fine.inputs["Scale"].default_value, folds.inputs["Scale"].default_value = 1.4, .018
    b1.inputs["Distance"].default_value, b2.inputs["Distance"].default_value = .25, 9
    b1.inputs["Strength"].default_value, b2.inputs["Strength"].default_value = .5, .6
    for t, bu in ((fine, b1), (folds, b2)):
        nt.links.new(co.outputs["Object"], t.inputs["Vector"])
        nt.links.new(t.outputs[0], bu.inputs["Height"])
    nt.links.new(b2.outputs[0], b1.inputs["Normal"])
    nt.links.new(b1.outputs[0], b.inputs["Normal"])
    return m


# --- Head and shoulders ----------------------------------------------------------
class Balls:
    """Collects ellipsoids and turns them into one mesh (much faster than bmesh operators)."""
    def __init__(self, seg=32, rings=20):
        a = np.arange(seg) * 2 * np.pi / seg
        b = np.arange(1, rings) * np.pi / rings
        ring = np.stack((np.outer(np.sin(b), np.cos(a)), np.outer(np.sin(b), np.sin(a)),
                         np.repeat(np.cos(b)[:, None], seg, 1)), -1).reshape(-1, 3)
        self.unit = np.vstack((ring, (0, 0, 1), (0, 0, -1)))
        top, bottom, faces = len(ring), len(ring) + 1, []
        for r in range(rings - 2):
            for i in range(seg):
                n = (i + 1) % seg
                faces.append((r * seg + i, (r + 1) * seg + i, (r + 1) * seg + n, r * seg + n))
        last = (rings - 2) * seg
        faces += [(top, i, (i + 1) % seg) for i in range(seg)]
        faces += [(bottom, last + (i + 1) % seg, last + i) for i in range(seg)]
        self.faces, self.parts = faces, []

    def add(self, m):
        m = np.array(m)
        self.parts.append(self.unit @ m[:3, :3].T + m[:3, 3])

    def mesh(self, name):
        n = len(self.unit)
        me = bpy.data.meshes.new(name)
        me.from_pydata(np.vstack(self.parts).tolist(), [], [tuple(v + n * i for v in f) for i in range(len(self.parts)) for f in self.faces])
        return me


def _ball(balls, at, radii, rot=None):
    balls.add(Matrix.Translation(at) @ (rot or Matrix()) @ Matrix.Diagonal((*radii, 1)))


def _limb(bm, a, b, ra, rb, n=14):
    a, b = Vector(a), Vector(b)
    for i in range(n + 1):
        r = ra + (rb - ra) * i / n
        _ball(bm, a.lerp(b, i / n), (r, r, r))


def _remesh(k, obj, voxel, rounds):
    for kind in ("REMESH", "SMOOTH"):
        md = obj.modifiers.new(kind, kind)
        if kind == "REMESH":
            md.mode, md.voxel_size = "VOXEL", voxel
        else:
            md.factor, md.iterations = .5, rounds
    vl = k.sc.view_layers[0]
    vl.update()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(vl.depsgraph))
    old = obj.data
    obj.modifiers.clear()
    obj.data = me
    bpy.data.meshes.remove(old)


def hairline(az):
    """Lowest elevation with hair (radians); az = 0 at the back, pi at the forehead."""
    return np.radians(np.interp(np.abs(az), np.radians([0, 25, 55, 72, 84, 98, 108, 125, 180]),
                                [-57, -51, -47, -37, 2, 10, -6, 22, 44]))


def _az_el(d):
    return np.arctan2(d[:, 0], -d[:, 1]), np.arcsin(np.clip(d[:, 2], -1, 1))


def person(k, parent):
    bm = Balls()
    _ball(bm, (0, 5, 15), (75, 95, 97))
    _ball(bm, (0, 48, -42), (54, 52, 70))
    _limb(bm, (0, 16, -50), (0, 0, -190), 42, 43)
    for s in (-1, 1):
        _limb(bm, (s * 10, -2, -186), (s * 134, 2, -242), 33, 37)
        _limb(bm, (s * 140, 4, -248), (s * 158, 8, -430), 39, 33)
        _ball(bm, (s * 50, -14, -310), (66, 52, 105))
    _ball(bm, (0, 4, -370), (134, 72, 175))
    body = k.add(bpy.data.objects.new("Skin", bm.mesh("Skin")), parent)
    _remesh(k, body, 4.0, 60)
    shirt = body.copy()
    shirt.data = body.data.copy()
    # ears
    bm = Balls()
    for s in (-1, 1):
        rot = Matrix.Rotation(s * math.radians(20), 4, "Z") @ Matrix.Rotation(math.radians(-10), 4, "X")
        at = Vector((s * 77, 6, -22))
        _ball(bm, at, (3.6, 13, 24), rot)
        for i in range(30):
            a = 2 * math.pi * i / 30
            taper = .80 if math.sin(a) < -.3 else 1
            p = at + (rot.to_3x3() @ Vector((s * 2.5, 14.5 * taper * math.cos(a), 26.5 * math.sin(a))))
            _ball(bm, p, (3.2, 3.2, 3.2))
        _ball(bm, (s * 74, 10, -22), (9, 9, 18))
    ears, join = bm.mesh("Ears"), bmesh.new()
    join.from_mesh(body.data)
    join.from_mesh(ears)
    join.to_mesh(body.data)
    join.free()
    bpy.data.meshes.remove(ears)
    _remesh(k, body, 2.2, 5)
    me = body.data
    me.materials.clear()
    me.materials.append(k.m["skin"])
    me.materials.append(k.m["scalp"])
    n = len(me.polygons)
    c = np.empty(n * 3)
    me.polygons.foreach_get("center", c)
    q = (c.reshape(-1, 3) - SKULL_C) / SKULL_R
    r = np.linalg.norm(q, axis=1)
    az, el = _az_el(q / r[:, None])
    ear = np.abs(c.reshape(-1, 3)[:, 0]) > 77.5
    me.polygons.foreach_set("material_index", ((el > hairline(az) + .10) & (r > .9) & ~ear).astype(np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(n, bool))
    # shirt: the same body cut off at the neckline and thickened
    k.add(shirt, parent)
    shirt.name = "Sports shirt"
    bm = bmesh.new()
    bm.from_mesh(shirt.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, -30, -190),
                           plane_no=(0, -.30, 1), clear_outer=True)
    bm.to_mesh(shirt.data)
    bm.free()
    shirt.data.materials.clear()
    shirt.data.materials.append(k.m["shirt"])
    for p in shirt.data.polygons:
        p.use_smooth = True
    thick = shirt.modifiers.new("Cloth", "SOLIDIFY")
    thick.thickness, thick.offset = 2.6, 1
    _head_hair(k, parent)
    # hair tie
    u, v = _basis(TIE_N)
    pts = []
    for i in range(72):
        a = 2 * math.pi * 3 * i / 72
        pts.append(TIE_AT + (u * math.cos(a) + v * math.sin(a)) * (11.2 + .5 * math.sin(a / 3)) + TIE_N * 2.6 * math.cos(a / 3))
    k.wire("Hair tie", "tie", pts, 1.9, parent, cyclic=True)


def _basis(n):
    u = np.cross(n, (0, 1, 0) if abs(n[1]) < .9 else (1, 0, 0))
    u = u / np.linalg.norm(u)
    return u, np.cross(n, u)


def _strand_mesh(k, name, pts, tint, parent):
    """pts: strands x points x 3 -> edge chains."""
    s, n, _ = pts.shape
    me = bpy.data.meshes.new(name)
    me.vertices.add(s * n)
    me.vertices.foreach_set("co", pts.astype(np.float32).ravel())
    idx = np.arange(s * n).reshape(s, n)
    e = np.stack((idx[:, :-1], idx[:, 1:]), -1).reshape(-1, 2)
    me.edges.add(len(e))
    me.edges.foreach_set("vertices", e.astype(np.int32).ravel())
    me.attributes.new("tint", "FLOAT", "POINT").data.foreach_set("value", np.repeat(tint, n).astype(np.float32))
    me.materials.append(k.m["hair"])
    me.update()
    return k.add(bpy.data.objects.new(name, me), parent)


def _head_hair(k, parent):
    """Hair combed from the hairline over the skull into the hair tie."""
    rng = np.random.default_rng(3)
    d = rng.normal(size=(90000, 3))
    d /= np.linalg.norm(d, axis=1)[:, None]
    az, el = _az_el(d)
    edge = hairline(az) + .035 * np.sin(9 * az + 1) * np.sin(23 * az) + np.abs(rng.normal(0, .05, len(d))) - .03
    keep = el > edge
    near = np.clip((el - edge) / .25, 0, 1)      # more roots along the hairline
    keep &= rng.random(len(d)) < (.42 + .58 * (1 - near))
    d = d[keep][:24000]
    s, n = len(d), 24
    t = np.linspace(0, 1, n)[None, :, None]
    ang = np.arccos(np.clip(d @ TIE_DIR, -1, 1))[:, None, None]
    path = (np.sin((1 - t) * ang) * d[:, None] + np.sin(t * ang) * TIE_DIR) / np.sin(np.maximum(ang, 1e-3))
    u, v = _basis(TIE_DIR)
    phi = np.arctan2(d @ v, d @ u)               # direction from which a hair reaches the tie
    ridge = 1.1 * np.sin(23 * phi + 1.3) + .9 * np.sin(41 * phi) + .6 * np.sin(67 * phi + 2)
    lift = 2.5 + 4.5 * rng.random(s) + ridge
    stray = rng.random(s) < .012
    lift = np.where(stray, lift + rng.uniform(2, 6, s), lift)
    up = np.clip(t / .30, 0, 1) ** .8
    wob = .5 * np.sin(t * rng.uniform(4, 9, (s, 1, 1)) + rng.uniform(0, 6.3, (s, 1, 1)))
    normal = path / SKULL_R
    normal /= np.linalg.norm(normal, axis=2)[..., None]
    pts = SKULL_C + path * SKULL_R + normal * ((lift[:, None, None] + wob) * up)
    w = np.clip((t - .80) / .20, 0, 1)
    w = w * w * (3 - 2 * w)
    a, r = phi + rng.normal(0, .15, s), 10 * np.sqrt(rng.uniform(.35, 1, s))
    uu, vv = _basis(TIE_N)
    end = TIE_AT + (np.cos(a) * r)[:, None] * uu + (np.sin(a) * r)[:, None] * vv
    # arrive from the matching side: uu/vv and u/v only differ by a small tilt
    pts = pts * (1 - w) + end[:, None] * w
    tint = np.clip(.42 + .16 * np.sin(17 * phi) + rng.normal(0, .17, s), 0, 1)
    o = _strand_mesh(k, "Head hair", pts, tint, parent)
    o.modifiers.new("Strands", "NODES").node_group = strand_nodes(k, .13, .07)


# --- Ponytail ----------------------------------------------------------------------
def ring_pose(H, a):
    """Centre and direction of the ring for an arm angle (0 = straight down)."""
    pivot = np.array(SERVO_AT) + (0, -H.R_CZ, H.S_SHAFT_Y)
    radial = np.array((math.sin(a), 0, -math.cos(a)))
    return pivot + radial * H.R_ARM, radial


RING_R = 4.5     # the strands are simulated in a tighter ring; volume() then fills the real one


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def rest_shape(H, g, n, length):
    """Combed ponytail at rest: hair tie -> ring -> hanging down (mm)."""
    rng = np.random.default_rng(5)
    a, rr = np.arange(g) * 2.39996, np.sqrt((np.arange(g) + .5) / g)
    disc = np.stack((np.cos(a) * rr, np.sin(a) * rr), 1)
    c, axis = ring_pose(H, 0)
    p0, p1 = TIE_AT, c
    d = np.linalg.norm(p1 - p0)
    t = np.linspace(0, 1, 200)[:, None]
    h = lambda t: ((2*t**3 - 3*t**2 + 1) * p0 + (t**3 - 2*t**2 + t) * TIE_N * d * 1.15
                   + (-2*t**3 + 3*t**2) * p1 + (t**3 - t**2) * axis * d * 1.0)
    top = h(t)
    low = p1 + np.linspace(0, 1, 401)[1:, None] * np.array((0, 0, -1.0)) * length
    line = np.vstack((top, low))
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    ring_s = s[199]
    want = np.linspace(0, length, n)
    mid = np.stack([np.interp(want, s, line[:, i]) for i in range(3)], 1)
    tan = np.gradient(mid, axis=0)
    tan /= np.linalg.norm(tan, axis=1)[:, None]
    e1 = np.tile(np.array((1.0, 0, 0)), (n, 1))
    e2 = np.cross(tan, e1)
    x = want / ring_s
    low = np.clip((want - ring_s) / (length - ring_s), 0, 1)
    r = np.where(x < 1, 8 + 9 * np.sin(np.pi * np.clip(x, 0, 1)) ** 1.2 + (RING_R - 9) * np.clip(x, 0, 1) ** 2, RING_R - 1 + 18 * _smooth(low / .45) - 8 * _smooth((low - .5) / .5))
    clump = rng.integers(0, 14, g)
    ph, am = rng.uniform(0, 6.3, (14, 2)), rng.uniform(.5, 1.4, 14)
    wave = (low ** 1.2)[None] * am[clump][:, None] * 7
    k = rng.uniform(5, 8, 14)[clump][:, None]
    wx, wy = wave * np.sin(k * low + ph[clump, :1]), wave * np.sin(k * low + ph[clump, 1:])
    p = mid[None] + (disc[:, :1] * r + wx)[..., None] * e1 + (disc[:, 1:] * r + wy)[..., None] * e2
    # different hair lengths: thinner towards the tip
    cut = np.where(rng.random(g) < .45, rng.uniform(.78, .97, g), rng.uniform(.95, 1.03, g))
    out = np.empty_like(p)
    for i in range(g):
        q = np.vstack((p[i], p[i, -1] + (p[i, -1] - p[i, -2]) * 3))
        ss = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
        w = np.linspace(0, length * cut[i], n)
        for j in range(3):
            out[i, :, j] = np.interp(w, ss, q[:, j])
    return out


def simulate(H, arm_angle, frames, fps, g, n, length, settle=2.0, oversample=6):
    """Blender's Hair Dynamics (rods with stiffness, twist and collisions), in metres.
    arm_angle(t): servo angle, t < 0 is the settling time. Returns frames x g x n x 3 in mm."""
    old = bpy.context.window.scene
    sc = bpy.data.scenes.new("Ponytail simulation")
    bpy.context.window.scene = sc
    sc.render.fps = fps * oversample
    lib = os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "assets", "nodes", "geometry_nodes_dynamics_assets.blend")
    with bpy.data.libraries.load(lib, link=False, assets_only=True) as (_, to):
        to.node_groups = ["Hair Dynamics", "Collider"]
    dyn, coll = to.node_groups
    names = {ng: {i.name: i.identifier for i in ng.interface.items_tree if i.item_type == "SOCKET" and i.in_out == "INPUT"} for ng in (dyn, coll)}

    def setup(o, ng, **kw):
        md = o.modifiers.new(ng.name, "NODES")
        md.node_group = ng
        for key, v in kw.items():
            getattr(md.properties.inputs, names[ng].get(key, key)).value = v
        return md

    eff = bpy.data.collections.new("Hair colliders")
    sc.collection.children.link(eff)

    def collider(name, verts, faces, margin, friction, **kw):
        me = bpy.data.meshes.new(name)
        me.from_pydata((np.asarray(verts) / 1000).tolist(), [], faces)
        o = bpy.data.objects.new(name, me)
        eff.objects.link(o)
        setup(o, coll, Margin=margin / 1000, Friction=friction, **kw)
        return o

    # head, neck, shoulders and back as simple closed shapes
    def ball(at, r, seg=40, rings=24):
        b = Balls(seg, rings)
        return b.unit * np.array(r) + np.array(at), b.faces
    for name, at, r in (("head", SKULL_C, SKULL_R + 6), ("neck", (0, 8, -120), (45, 45, 95)),
                        ("back", (0, 4, -370), (138, 78, 180)), ("shoulders", (0, 2, -226), (165, 42, 42))):
        collider(name, *ball(at, r), 2 if name == "head" else 9, .1)
    x, y0, y1, z0, z1 = 21, SERVO_AT[1] - H.S_RIM - 8, SERVO_AT[1], -30, 38
    v = [(sx * x, y, z) for z in (z0, z1) for sx, y in ((-1, y0), (1, y0), (1, y1), (-1, y1))]
    collider("servo box", v, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], 4, .1, **{"Edge Contacts": True})
    # the ring: a rounded tube around the hair
    pivot = np.array(SERVO_AT) + (0, -H.R_CZ, H.S_SHAFT_Y)
    A, B, vs, fs = 40, 14, [], []
    ri, tube_r, tube_h = RING_R, 8.0, H.R_DEPTH / 2 + 5
    for i in range(A):
        a = 2 * math.pi * i / A
        for j in range(B):
            b = 2 * math.pi * j / B
            rad, z = ri + tube_r - tube_r * math.cos(b), tube_h * math.sin(b)
            vs.append((rad * math.cos(a), rad * math.sin(a), -H.R_ARM + z))
            fs.append((i * B + j, ((i + 1) % A) * B + j, ((i + 1) % A) * B + (j + 1) % B, i * B + (j + 1) % B))
    ring = collider("ring", vs, fs, 1, .02, **{"Edge Contacts": True})
    for o in eff.objects:                      # normals must point outwards
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(o.data)
        bm.free()
    ring.location = pivot / 1000
    zero = 1 + round(settle * fps * oversample)   # simulations only run on positive frames
    total = zero + (frames - 1) * oversample

    cu = bpy.data.hair_curves.new("Guides")
    cu.add_curves([n] * g)
    p = rest_shape(H, g, n, length)
    cu.position_data.foreach_set("vector", (p / 1000).astype(np.float32).ravel())
    o = bpy.data.objects.new("Guides", cu)
    sc.collection.objects.link(o)
    kw = dict(Substeps=4, Mass=.01, Friction=.1, Stretchiness=0.0, Bendiness=.65, Randomness=True, Linear=.5, Angular=3.0)
    kw["Root Bendiness"] = .1
    kw["Constraint Steps"] = 12
    kw["Effectors Collection"] = eff
    md = setup(o, dyn, **kw)
    getattr(md.properties.inputs, names[dyn]["Mode"]).value = "Physics (Experimental)"
    drag = getattr(md.properties.inputs, names[dyn]["Linear"])   # calm down quickly before the film starts
    for f, v in ((1, 14.0), (zero - 8 * oversample, 14.0), (zero - 2 * oversample, .5)):
        drag.value = v
        drag.keyframe_insert("value", frame=f)
    # "Gravity" is the name of a switch and of a vector; both defaults are right
    out, buf, t0 = [], np.empty(g * n * 3, np.float32), time.time()
    sc.frame_start, sc.frame_end = 1, total
    for f in range(1, total + 1):
        ring.rotation_euler = (0, -arm_angle((f - zero) / oversample / fps), 0)
        ring.keyframe_insert("rotation_euler", frame=f)
    for f in range(1, total + 1):
        sc.frame_set(f)
        if f >= zero and (f - zero) % oversample == 0:
            ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            ev.position_data.foreach_get("vector", buf)
            out.append(buf.reshape(g, n, 3) * 1000.0)
    print("HAIR DYNAMICS", len(out), "frames in", round(time.time() - t0), "s")
    bpy.context.window.scene = old
    for ob in list(sc.collection.all_objects):
        bpy.data.objects.remove(ob)
    bpy.data.collections.remove(eff)
    bpy.data.scenes.remove(sc)
    return np.array(out)


def volume(H, r, arm):
    """The solver has no contact between hairs, so the ponytail can collapse: give it its thickness back."""
    F, g, n, _ = r.shape
    a, rr = np.arange(g) * 2.39996, np.sqrt((np.arange(g) + .5) / g)
    disc = np.stack((np.cos(a) * rr, np.sin(a) * rr), 1)
    s = np.linspace(0, 1, n)
    rest = np.array([np.interp(x, (0, .12, .24, .37, .43, .62, .85, 1), (8, 13, 16, 11, 12, 23, 19, 11)) for x in s])
    out = np.empty_like(r)
    for f in range(F):
        c, axis = ring_pose(H, arm[f])
        mid = np.median(r[f], 0)
        tan = np.gradient(mid, axis=0)
        tan /= np.linalg.norm(tan, axis=1)[:, None]
        e1 = np.cross((0, 1.0, 0), tan)
        e1 /= np.linalg.norm(e1, axis=1)[:, None]
        e2 = np.cross(tan, e1)
        dev = r[f] - mid
        along = np.einsum("gnk,nk->gn", dev, tan)
        res = mid + along[..., None] * tan
        # radius allowed near the ring
        near = np.exp(-(((mid - c) @ axis) / 16) ** 2)
        want = rest * (1 - near) + np.minimum(rest, H.R_IN - 2) * near
        for e, d, flat in ((e1, disc[:, 0], 1.0), (e2, disc[:, 1], .8)):
            x = np.einsum("gnk,nk->gn", dev, e)
            goal = want * flat * .5                     # rms of a filled disc = radius / 2
            x = np.tanh(x / (3.2 * goal)) * 3.2 * goal   # keep single hairs from flying far away
            x = x * (.75 - .35 * near)
            # smallest spread that gives the wanted thickness, also where hairs cross over
            vd, cov = (d ** 2).mean(), (x * d[:, None]).mean(0)
            add = (-cov + np.sqrt(cov ** 2 + vd * np.maximum(0, goal ** 2 - (x ** 2).mean(0)))) / vd
            add = np.maximum(0, add)
            for _ in range(2):
                add = np.convolve(np.pad(add, 1, "edge"), (.25, .5, .25), "valid")
            res = res + (x + d[:, None] * add)[..., None] * e
        res[:, 0] = r[f][:, 0]
        out[f] = res
    # tiny smoothing over time removes solver jitter without softening the swing
    k = out.copy()
    k[1:-1] = .15 * out[:-2] + .7 * out[1:-1] + .15 * out[2:]
    return k


def cached_simulation(H, arm_angle, frames, fps):
    """The simulation takes minutes, so the result is kept until this file or the movement changes."""
    arm = np.array([arm_angle(f / fps) for f in range(frames)])
    with open(os.path.abspath(__file__), "rb") as fh:
        code = fh.read()
    ring = repr((H.R_ARM, H.R_IN, H.R_CZ, H.R_DEPTH, H.S_SHAFT_Y, H.S_RIM))
    part = code[code.index(b"# --- Ponytail"):code.index(b"def cached_simulation")]
    key = hashlib.md5(part + arm.round(5).tobytes() + ring.encode() + repr((GUIDES, POINTS, TAIL_LENGTH, fps)).encode()).hexdigest()
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ponytail_cache.npz")
    if os.path.exists(path):
        with np.load(path) as d:
            if str(d["key"]) == key:
                return d["shape"].astype(float)
    shape = volume(H, simulate(H, arm_angle, frames, fps, GUIDES, POINTS, TAIL_LENGTH), arm)
    np.savez_compressed(path, shape=shape.astype(np.float32), key=key)
    return shape


def ponytail(k, H, parent, pivot, arm_angle, frames, fps):
    shape = cached_simulation(H, arm_angle, frames, fps)
    g, n = GUIDES, POINTS
    # guides: a small point mesh with one shape key per frame
    me = bpy.data.meshes.new("Ponytail guides")
    me.from_pydata(shape[0].reshape(-1, 3).tolist(), [], [])
    guide = k.add(bpy.data.objects.new("Ponytail guides", me), parent)
    guide.hide_render = True
    guide.shape_key_add(name="Basis")
    pref = bpy.context.preferences.edit
    old, pref.keyframe_new_interpolation_type = pref.keyframe_new_interpolation_type, "LINEAR"
    for f in range(1, frames):
        if np.abs(shape[f] - shape[0]).max() < .2:     # still at rest
            continue
        key = guide.shape_key_add(name=f"Frame {f}")
        key.data.foreach_set("co", shape[f].astype(np.float32).ravel())
        for df, val in ((-1, 0), (0, 1), (1, 0)):
            key.value = val
            key.keyframe_insert("value", frame=1 + f + df)
    for f in range(frames):
        pivot.rotation_euler.z = arm_angle(f / fps)
        pivot.keyframe_insert("rotation_euler", index=2, frame=f + 1)
    pref.keyframe_new_interpolation_type = old

    # rendered hairs: each one follows three neighbouring guides
    rng = np.random.default_rng(11)
    count, m = 16000, 40
    a = np.arange(g) * 2.39996
    rr = np.sqrt((np.arange(g) + .5) / g)
    disc = np.stack((np.cos(a) * rr, np.sin(a) * rr), 1)
    q = rng.normal(size=(count, 2))
    q = q / np.linalg.norm(q, axis=1)[:, None] * np.sqrt(rng.random(count))[:, None]
    near = np.argsort(np.linalg.norm(q[:, None] - disc[None], axis=2), axis=1)[:, :3]
    w = rng.dirichlet((1.3, 1.3, 1.3), count)
    reach = np.where(rng.random(count) < .3, rng.uniform(.62, .95, count), rng.uniform(.90, 1.0, count))  # layered tips
    t = np.linspace(0, 1, m)[None] * reach[:, None]
    x = t * (n - 1)
    i = np.minimum(x.astype(int), n - 2)
    fr = x - i
    base = near[:, None, :] * n + i[..., None]
    clump = rng.integers(0, 90, count)               # locks with a common wave
    ph, am = rng.uniform(0, 6.3, (90, 2)), rng.uniform(.6, 1.5, 90)
    k1 = 9 + 2 * rng.random(90)
    wave = am[clump][:, None] * 3.4 * t ** 1.3
    off = np.stack((wave * np.sin(k1[clump][:, None] * t + ph[clump, 0][:, None]),
                    wave * np.sin(k1[clump][:, None] * t + ph[clump, 1][:, None]),
                    np.zeros_like(t)), 2)
    fly = np.where(rng.random(count) < .05, rng.uniform(2, 5, count), 1)
    off += (rng.normal(0, 1.5, (count, 3)) * fly[:, None])[:, None] * (t ** .8)[..., None]
    pts = np.zeros((count, m, 3))
    flat = shape[0].reshape(-1, 3)
    for c in range(3):
        pts += w[:, None, c, None] * (flat[base[..., c]] * (1 - fr)[..., None] + flat[base[..., c] + 1] * fr[..., None])
    tint = np.clip(.45 + .13 * np.sin(clump * 1.7) + rng.normal(0, .17, count), 0, 1)
    o = _strand_mesh(k, "Ponytail", pts + off, tint, parent)
    me = o.data
    for c in range(3):
        me.attributes.new(f"g{c}", "INT", "POINT").data.foreach_set("value", base[..., c].astype(np.int32).ravel())
    me.attributes.new("gw", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", np.repeat(w, m, 0).astype(np.float32).ravel())
    me.attributes.new("gf", "FLOAT", "POINT").data.foreach_set("value", fr.astype(np.float32).ravel())
    me.attributes.new("off", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", off.astype(np.float32).ravel())
    o.modifiers.new("Follow guides", "NODES").node_group = follow_nodes(guide)
    o.modifiers.new("Strands", "NODES").node_group = strand_nodes(k, .15, .05)
    speed_lines(k, H, parent, shape, fps)


SPEED_LINES = ((236, .7, .30), (247, 1.7, .40), (257, .9, .26), (266, 2.1, .36), (276, .8, .30))  # radius, thickness, seconds


def speed_lines(k, H, parent, shape, fps):
    """Neon arcs behind the tail: they trace where the tail has just been and vanish at rest."""
    frames, m, ns = len(shape), 48, 6
    cx, cz = 0.0, SERVO_AT[2] + H.S_SHAFT_Y
    mid = np.median(shape, 1)                                    # frames x points x 3
    ang = np.arctan2(mid[..., 0] - cx, cz - mid[..., 2])
    dist = np.hypot(mid[..., 0] - cx, mid[..., 2] - cz)
    times = np.arange(frames) / fps
    speed = np.abs(np.gradient(ang[:, -3], 1 / fps))
    co = np.empty((frames, len(SPEED_LINES), m, ns, 3))
    b = np.arange(ns) * 2 * np.pi / ns
    for i, (r, w, tail) in enumerate(SPEED_LINES):
        path = np.array([np.interp(min(r, d[-1]), d[12:], a[12:]) for a, d in zip(ang, dist)]) * 1.12
        u = np.linspace(0, 1, m)                                 # 0 = old end, 1 = at the tail
        for f in range(frames):
            t = f / fps - (1 - u) * tail
            a = np.interp(t, times, path)
            wide = w * u ** .8 * np.clip((1 - u) / .04, 0, 1) ** .5 * np.clip(np.interp(t, times, speed) / 2.2, 0, 1)
            rad = r + wide[:, None] * np.cos(b)
            co[f, i, ..., 0] = cx + rad * np.sin(a)[:, None]
            co[f, i, ..., 1] = -138 + wide[:, None] * np.sin(b)
            co[f, i, ..., 2] = cz - rad * np.cos(a)[:, None]
    faces = [(i * m * ns + j * ns + q, i * m * ns + j * ns + (q + 1) % ns, i * m * ns + (j + 1) * ns + (q + 1) % ns, i * m * ns + (j + 1) * ns + q)
             for i in range(len(SPEED_LINES)) for j in range(m - 1) for q in range(ns)]
    me = bpy.data.meshes.new("Speed lines")
    me.from_pydata(co[0].reshape(-1, 3).tolist(), [], faces)
    me.materials.append(k.m["glow"])
    o = k.add(bpy.data.objects.new("Speed lines", me), parent)
    o.visible_shadow = False
    o.shape_key_add(name="Basis")
    pref = bpy.context.preferences.edit
    old, pref.keyframe_new_interpolation_type = pref.keyframe_new_interpolation_type, "LINEAR"
    for f in range(1, frames):
        if np.abs(co[f] - co[0]).max() < .2:
            continue
        key = o.shape_key_add(name=f"Frame {f}")
        key.data.foreach_set("co", co[f].astype(np.float32).ravel())
        for df, val in ((-1, 0), (0, 1), (1, 0)):
            key.value = val
            key.keyframe_insert("value", frame=1 + f + df)
    pref.keyframe_new_interpolation_type = old


def _group(name):
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    return ng, ng.nodes.new, ng.links.new, ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")


def follow_nodes(guide):
    """Position = weighted guide positions + own offset."""
    ng, N, link, gi, go = _group("zs follow guides")

    def attr(name, kind):
        a = N("GeometryNodeInputNamedAttribute")
        a.data_type = kind
        a.inputs["Name"].default_value = name
        return a.outputs["Attribute"]

    def vec(op, a, b=None, scale=None):
        nd = N("ShaderNodeVectorMath")
        nd.operation = op
        link(a, nd.inputs[0])
        if b:
            link(b, nd.inputs[1])
        if scale:
            link(scale, nd.inputs["Scale"])
        return nd.outputs[0]

    info = N("GeometryNodeObjectInfo")
    info.inputs["Object"].default_value = guide
    info.transform_space = "ORIGINAL"
    pos, sep, frac = N("GeometryNodeInputPosition").outputs[0], N("ShaderNodeSeparateXYZ"), attr("gf", "FLOAT")
    link(attr("gw", "FLOAT_VECTOR"), sep.inputs[0])

    def sample(index):
        s = N("GeometryNodeSampleIndex")
        s.data_type, s.domain = "FLOAT_VECTOR", "POINT"
        link(info.outputs["Geometry"], s.inputs["Geometry"])
        link(pos, s.inputs["Value"])
        link(index, s.inputs["Index"])
        return s.outputs[0]

    total = attr("off", "FLOAT_VECTOR")
    for c in range(3):
        idx = attr(f"g{c}", "INT")
        nxt = N("ShaderNodeMath")
        nxt.inputs[1].default_value = 1
        link(idx, nxt.inputs[0])
        a, b = sample(idx), sample(nxt.outputs[0])
        both = vec("ADD", a, vec("SCALE", vec("SUBTRACT", b, a), scale=frac))
        total = vec("ADD", total, vec("SCALE", both, scale=sep.outputs[c]))
    sp = N("GeometryNodeSetPosition")
    link(gi.outputs[0], sp.inputs["Geometry"])
    link(total, sp.inputs["Position"])
    link(sp.outputs[0], go.inputs[0])
    return ng


def strand_nodes(k, root, tip):
    """Edge chains -> thin tubes (native hair curves from geometry nodes do not show up in Cycles here)."""
    ng, N, link, gi, go = _group("zs strands")
    m2c, rad, par, taper = N("GeometryNodeMeshToCurve"), N("GeometryNodeSetCurveRadius"), N("GeometryNodeSplineParameter"), N("ShaderNodeMapRange")
    taper.inputs["From Min"].default_value = .6
    taper.inputs["To Min"].default_value, taper.inputs["To Max"].default_value = root, tip
    tube, ring, sm = N("GeometryNodeCurveToMesh"), N("GeometryNodeCurvePrimitiveCircle"), N("GeometryNodeSetMaterial")
    ring.inputs["Resolution"].default_value, ring.inputs["Radius"].default_value = 3, 1
    sm.inputs["Material"].default_value = k.m["hair"]
    link(gi.outputs[0], m2c.inputs[0])
    link(m2c.outputs[0], rad.inputs[0])
    link(par.outputs["Factor"], taper.inputs["Value"])
    link(taper.outputs[0], rad.inputs["Radius"])
    link(rad.outputs[0], tube.inputs[0])
    link(ring.outputs[0], tube.inputs[1])
    if "Scale" in tube.inputs:  # newer Blender: the radius is a separate input
        r = N("GeometryNodeInputRadius")
        link(r.outputs[0], tube.inputs["Scale"])
    link(tube.outputs[0], sm.inputs[0])
    link(sm.outputs[0], go.inputs[0])
    return ng


def ring_elastic(k, H, pivot):
    """Small hair elastic that closes the open side of the printed ring."""
    a, r = math.radians(sum(H.R_GROOVE) / 2), H.R_IN + H.R_WALL - .9
    x, z, d = r * math.cos(a), H.R_CZ + r * math.sin(a), H.R_DEPTH / 2 + .8
    pts = [(sx * x * f, -H.R_ARM + sy * d * g, z + 2.2 * (1 - f)) for sx, sy, f, g in
           ((1, -1, .8, 1), (1, -1, 1, .6), (1, 1, 1, .6), (1, 1, .8, 1), (-1, 1, .8, 1), (-1, 1, 1, .6), (-1, -1, 1, .6), (-1, -1, .8, 1))]
    k.wire("Ring elastic", "tie", pts, .8, pivot, cyclic=True)
