"""Builds the shared race car in Blender: python tools/car/model.py SOURCE.glb OUT.glb DETAIL

DETAIL is high, mid or low. Needs `pip install bpy`; see tools/car/README.md.

SOURCE is "F1 2022 concept car" by The_3D_Dude (CC BY 4.0, see apps/web/public/models/CREDITS.md).
Its bodywork, floor, front wing and suspension arms are kept. Wheels, cockpit, rear wing elements,
mirrors, fin, exhaust, rain light, floor edges, driver and power unit are modelled here.
Adapted from the generator in patelpratyush.github.io, split into parts the app can animate.

Metres: x forward, y to the car's left, z up, ground at 0. Every mesh is `<part>__<material>`
under an empty named `<part>`, whose origin is the part's pivot.
"""

import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

SOURCE, OUT, DETAIL = [a for a in sys.argv[1:] if not a.startswith("--")][-3:]
LEVEL = {"high": 0, "mid": 1, "low": 2}[DETAIL]
SCALE = 3.6 / 2.72  # to a real 3.6 m wheelbase
TAU = 2 * math.pi
FRONT, REAR = 1.315, -2.287  # axles

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
groups = {}  # (part, material) -> objects
part = "tub"  # the part new geometry belongs to


def level(high, mid, low):
    return (high, mid, low)[LEVEL]


def fine():
    return LEVEL < 2


def add(name, obj):
    groups.setdefault((part, name), []).append(obj)
    return obj


def mesh(name, material, verts, faces, smooth=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata([tuple(v) for v in verts], [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(data)
    bm.free()
    if smooth:
        data.shade_smooth()
        data.set_sharp_from_angle(angle=math.radians(38))
    return add(material, obj)


def grid(name, material, rows, close=False, caps=False):
    """Skins a list of equally long point rows. `close` joins each row into a loop."""
    n = len(rows[0])
    verts = [p for row in rows for p in row]
    faces = []
    for i in range(len(rows) - 1):
        for j in range(n if close else n - 1):
            k = (j + 1) % n
            faces.append((i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j))
    if caps:
        faces += [tuple(range(n)), tuple(range((len(rows) - 1) * n, len(rows) * n))]
    return mesh(name, material, verts, faces)


def modify(obj, kind, **settings):
    mod = obj.modifiers.new(kind, kind)
    for key, value in settings.items():
        setattr(mod, key, value)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    return obj


def lathe(name, material, profile, centre, steps=96):
    """Turns (radius, y) points about an axle through `centre`."""
    cx, cy, cz = centre
    steps = max(16, int(steps * level(1, 0.6, 0.3)))
    rows = []
    for r, y in profile:
        rows.append(
            [
                (cx + r * math.cos(a), cy + y, cz + r * math.sin(a))
                for a in np.linspace(0, TAU, steps, endpoint=False)
            ]
        )
    return grid(name, material, rows, close=True)


def smooth_path(points, per=8):
    """Catmull-Rom through the points."""
    per = max(2, int(per * level(1, 0.7, 0.35)))
    pts = [Vector(p) for p in points]
    pts = [pts[0] * 2 - pts[1], *pts, pts[-1] * 2 - pts[-2]]
    out = []
    for a, b, c, d in zip(pts, pts[1:], pts[2:], pts[3:], strict=False):
        for i in range(per):
            t = i / per
            out.append(
                0.5
                * (
                    2 * b
                    + (c - a) * t
                    + (2 * a - 5 * b + 4 * c - d) * t * t
                    + (3 * b - a - 3 * c + d) * t**3
                )
            )
    return [*out, pts[-2]]


def tube(name, material, path, radius, steps=12, flat=1.0, up=(0, 0, 1), closed=False):
    """A pipe along a path; `flat` squashes it along `up`."""
    path = [Vector(p) for p in path]
    steps = max(5, int(steps * level(1, 0.7, 0.45)))
    if LEVEL == 2 and len(path) > 8 and not closed:
        path = [*path[::3], path[-1]]
    rows = []
    for i, p in enumerate(path):
        before = path[i - 1] if i or closed else p
        after = path[(i + 1) % len(path)] if i < len(path) - 1 or closed else p
        t = (after - before).normalized()
        side = t.cross(Vector(up)).normalized()
        over = side.cross(t)
        r = radius(i / (len(path) - 1)) if callable(radius) else radius
        rows.append(
            [
                p + side * r * math.cos(a) + over * r * flat * math.sin(a)
                for a in np.linspace(0, TAU, steps, endpoint=False)
            ]
        )
    if closed:
        rows.append(rows[0])
    return grid(name, material, rows, close=True, caps=not closed)


def box(name, material, centre, size, bevel=0.01, segments=3):
    x, y, z = (s / 2 for s in size)
    v = [(a, b, c) for a in (-x, x) for b in (-y, y) for c in (-z, z)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    obj = mesh(name, material, v, f, smooth=False)
    if bevel and LEVEL < 2:
        modify(obj, "BEVEL", width=bevel, segments=min(segments, level(9, 2, 1)))
    obj.data.shade_smooth()
    obj.data.set_sharp_from_angle(angle=math.radians(50))
    obj.data.transform(Matrix.Translation(centre))
    return obj


def foil(chord_start, chord_end, thick, camber):
    """Aerofoil loop in the x-z plane from leading to trailing edge."""
    n = level(22, 14, 7)
    a, b = Vector(chord_start), Vector(chord_end)
    along = b - a
    normal = Vector((-along.y, along.x)).normalized()
    if normal.y < 0:
        normal = -normal
    top, bottom = [], []
    for i in range(n + 1):
        t = (1 - math.cos(math.pi * i / n)) / 2
        half = (
            5
            * thick
            * (0.2969 * math.sqrt(t) - 0.126 * t - 0.3516 * t**2 + 0.2843 * t**3 - 0.1015 * t**4)
            + 0.0012
        )
        line = -camber * 4 * t * (1 - t)  # wings push down, so they belly downwards
        top.append(a + along * t + normal * (line + half))
        bottom.append(a + along * t + normal * (line - half))
    return top + bottom[::-1]


def bvh(obj):
    return BVHTree.FromPolygons(
        [v.co[:] for v in obj.data.vertices], [p.vertices[:] for p in obj.data.polygons]
    )


def drop(tree, x, y, z=2.0):
    hit = tree.ray_cast(Vector((x, y, z)), Vector((0, 0, -1)))[0]
    return hit.z if hit else None


def cut(obj, doomed):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if doomed(f)], context="FACES")
    bm.to_mesh(obj.data)
    bm.free()


# ---------------------------------------------------------------- the kept parts
bpy.ops.import_scene.gltf(filepath=SOURCE)
kept = {}
for obj in [o for o in scene.objects if o.type == "MESH"]:
    n = int(obj.name.split("_")[1])
    kept.setdefault("body" if n < 21 else "floor" if 32 <= n <= 37 else n, []).append(obj)
source = {}
for key, objs in kept.items():
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        world = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = world
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj = bpy.context.object
    obj.data.transform(Matrix.Translation((0, -0.007, 0)) @ Matrix.Scale(SCALE, 4))
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-5)
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    source[key] = sorted(bpy.context.selected_objects, key=lambda o: -len(o.data.polygons))
for obj in [o for o in scene.objects if o.type != "MESH"]:
    bpy.data.objects.remove(obj)


def halve(obj):
    """The source's halves overlap in slivers along the middle; mirror the left one instead."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.bisect_plane(
        bm,
        geom=[*bm.verts, *bm.edges, *bm.faces],
        plane_co=(0, 0.004, 0),
        plane_no=(0, 1, 0),
        clear_inner=True,
    )
    for v in bm.verts:
        if v.co.y < 0.0042:
            v.co.y = 0
    bm.to_mesh(obj.data)
    bm.free()
    return modify(
        obj, "MIRROR", use_axis=(False, True, False), use_clip=True, merge_threshold=0.0005
    )


def slim(obj, faces, borrow=True, low=0.085):
    """Fewer triangles, but shaded with the full model's normals unless it is a thin shell."""
    faces *= level(1, 0.36, low)
    full = obj.copy()
    full.data = obj.data.copy()
    scene.collection.objects.link(full)
    obj.data.materials.clear()
    modify(
        obj,
        "DECIMATE",
        ratio=min(1, faces / (2 * len(obj.data.polygons))),
        use_collapse_triangulate=True,
    )
    obj.data.shade_smooth()
    if not borrow:
        obj.data.set_sharp_from_angle(angle=math.radians(35))
        bpy.data.objects.remove(full)
        return modify(obj, "WEIGHTED_NORMAL", keep_sharp=True)
    mod = obj.modifiers.new("n", "DATA_TRANSFER")
    mod.object = full
    mod.use_loop_data = True
    mod.data_types_loops = {"CUSTOM_NORMAL"}
    mod.loop_mapping = "POLYINTERP_NEAREST"
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier="n")
    bpy.data.objects.remove(full)
    return obj


body, wing = source["body"][:2]
floor = source["floor"][0]
# The floor is a subdivided cage: undoing two levels keeps its flow, where decimating streaks it.
bpy.context.view_layer.objects.active = floor
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.tris_convert_to_quads(
    face_threshold=math.radians(60), shape_threshold=math.radians(60)
)
bpy.ops.object.mode_set(mode="OBJECT")
print("FLOOR quads", len(floor.data.polygons))
modify(floor, "DECIMATE", decimate_type="UNSUBDIV", iterations=2)
print("FLOOR cage", len(floor.data.polygons))
for obj in (body, wing, floor):
    halve(obj)
body_tree, floor_tree = bvh(body), bvh(floor)

# The source closes the cockpit with a flat lid. Open it.
A, B = 0.41, 0.232  # half length and half width of the opening


def in_opening(x, y, grow=0.0):
    return (abs(x) / (A + grow)) ** 2.6 + (abs(y) / (B + grow)) ** 2.6 < 1


cut(
    body,
    lambda f: (
        abs(f.calc_center_median().z - 0.7253) < 0.012 and in_opening(*f.calc_center_median().xy)
    ),
)

# Swap the one-piece rear wing for a main plane and a DRS flap; keep its end plates.
cut(
    wing,
    lambda f: (
        lambda c: (
            abs(c.y) < 0.605 and c.z > 0.78 + 0.08 * (abs(c.y) / 0.6) ** 2 + 0.3 * (-2.45 - c.x)
        )
    )(f.calc_center_median()),
)


def is_front_wing(c):
    return (c.x > 1.95 and abs(c.y) > 0.165) or (c.x > 1.7 and abs(c.y) > 0.4)


def region(f):
    """Which part a face of the bodywork belongs to, and whether it is always bare carbon."""
    c, n = f.calc_center_median(), f.normal
    if is_front_wing(c):
        return "front_wing", "paint"
    # Only faces out of sight are bare here: visible paint edges are drawn by the livery shader,
    # which is sharper than any line of triangles.
    bare = "carbon" if n.z < -0.75 and c.z < 0.30 else "paint"
    if c.x > 1.62:
        return "nose", bare
    if (0.02 < c.x < 0.75 and c.z > 0.745 and abs(c.y) < 0.32) or (
        -0.42 < c.x <= 0.02 and c.z > 0.868
    ):
        return "halo", "paint"
    if abs(c.y) > 0.30 and -1.75 < c.x < 0.25:
        return "sidepods", bare
    if c.x < -0.42:
        return "engine_cover", bare
    return "tub", bare


slim(body, 62000, low=0.2)
bm = bmesh.new()
bm.from_mesh(body.data)
keys = [region(f) for f in bm.faces]
bm.free()
for key in sorted(set(keys)):
    piece = body.copy()
    piece.data = body.data.copy()
    scene.collection.objects.link(piece)
    bm = bmesh.new()
    bm.from_mesh(piece.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(
        bm, geom=[f for f, k in zip(bm.faces, keys, strict=False) if k != key], context="FACES"
    )
    bm.to_mesh(piece.data)
    bm.free()
    part = key[0]
    add(key[1], piece)
bpy.data.objects.remove(body)
part = "rear_wing"
add("paint", slim(wing, 7000, low=0.2))
part = "floor"
add("carbon", slim(floor, 60000, borrow=False, low=0.05))
LOOSE = {}
for n in (41, 45, 47, 26, 28, 30):  # what is where, to name the parts
    for obj in source[n]:
        xs, ys, zs = zip(*[v.co for v in obj.data.vertices], strict=False)
        print(
            "LOOSE",
            n,
            len(obj.data.polygons),
            [round(f(a), 2) for a in (xs, ys, zs) for f in (min, max)],
        )


def middle(obj):
    xs, ys, _ = zip(*[v.co for v in obj.data.vertices], strict=False)
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def nearest(obj):
    """The part a loose carbon piece bolts to."""
    x, y = middle(obj)
    if x < -2.2:
        return "rear_wing"
    if abs(y) > 0.55 and abs(x - FRONT) < 0.6:
        return "upright_fl" if y > 0 else "upright_fr"
    return "engine_cover" if x < -0.3 else "tub"


for obj in source[41]:
    part = nearest(obj)
    add("carbon", slim(obj, 1500, borrow=False))
for obj in source[45] + source[47]:
    part = nearest(obj)
    add("carbon", obj)
for obj in source[26]:
    obj.data.transform(Matrix.Translation((0, 0, -0.05)))
    part = nearest(obj)
    add("carbon", obj)
part = "suspension_front"
for obj in source[28]:  # the front wheels sit a little lower than the source's
    for v in obj.data.vertices:
        v.co.z -= 0.045 * max(0, (abs(v.co.y) - 0.12) / 0.5)
    add("arms", obj)
part = "suspension_rear"
for obj in source[30]:
    add("arms", obj)
for obj in (
    source["body"][2:] + source["floor"][1:] + source[22] + source[24] + source[39] + source[43]
):
    bpy.data.objects.remove(obj)
for obj in source[28] + source[30] + source[26] + source[45] + source[47]:
    obj.data.materials.clear()
    obj.data.shade_smooth()
    obj.data.set_sharp_from_angle(angle=math.radians(40))

# ---------------------------------------------------------------- wheels
for x, y, half, wide in ((FRONT, 0.835, 0.165, 0.0), (REAR, 0.800, 0.205, 0.02)):
    for s in (1, -1):
        c = (x, s * y, 0.36)
        corner = ("f" if x > 0 else "r") + ("l" if s > 0 else "r")
        part = "wheel_" + corner
        # Half a slick's section, from the inner bead over the tread: (radius, share of half width)
        side = [
            (0.226, 0.80),
            (0.236, 0.90),
            (0.252, 0.965),
            (0.272, 0.995),
            (0.292, 1.0),
            (0.311, 0.985),
            (0.327, 0.955),
            (0.340, 0.905),
            (0.3492, 0.835),
            (0.3552, 0.74),
            (0.3582, 0.60),
            (0.3596, 0.40),
            (0.36, 0.0),
        ]
        side = [(r, k * half) for r, k in side]
        lathe(
            "tyre", "rubber", [*side, *[(r, -k) for r, k in side[-2::-1]]], c, level(112, 112, 130)
        )
        for start in (0.35, 0.35 + math.pi):  # a painted arc either side of the sidewall
            rows = []
            for a in np.linspace(start, start + 1.75, level(40, 26, 12)):
                rows.append(
                    [
                        (x + r * math.cos(a), s * (y + k * half + 0.0007), 0.36 + r * math.sin(a))
                        for r, k in ((0.2945, 1.0005), (0.3065, 0.9905))
                    ]
                )
            grid("stripe", "compound", rows)
        out = s * half
        lathe(
            "rim",
            "metal",
            [
                (0.20, out * 0.55),
                (0.222, out * 0.8),
                (0.2295, out * 0.86),
                (0.2325, out * 0.90),
                (0.2305, out * 0.925),
                (0.2255, out * 0.925),
                (0.2215, out * 0.89),
                (0.2205, out * 0.80),
            ],
            c,
            112,
        )
        # The cover: a dished disc with ten swept blades pressed into it.
        rows = []
        for r in [0.034, 0.05, 0.06, *np.linspace(0.068, 0.206, level(16, 9, 3)), 0.212, 0.2175]:
            t = (r - 0.034) / 0.1835
            row = []
            for a in np.linspace(0, TAU, level(160, 100, 30), endpoint=False):
                turn = (a * 10 / TAU) % 1
                press = min(1, max(0, (0.27 - abs(turn - 0.5)) / 0.13)) * min(
                    1, max(0, min(t - 0.16, 0.95 - t) / 0.06)
                )
                press = press * press * (3 - 2 * press)
                dish = 0.80 + 0.10 * math.sin(math.pi * min(1, t * 1.05))
                b = s * (a - 1.1 * t)  # the grid sweeps with the blades
                row.append(
                    (
                        x + r * math.cos(b),
                        s * (y + half * dish - 0.009 * press),
                        0.36 + r * math.sin(b),
                    )
                )
            rows.append(row)
        grid("cover", "satin", rows, close=True)
        lathe("hub", "carbon", [(0.036, out * 0.84), (0.036, out * 0.74), (0.0, out * 0.74)], c, 48)
        lathe(
            "nut",
            "metal",
            [
                (0.024, out * 0.72),
                (0.024, out * 0.86),
                (0.021, out * 0.885),
                (0.012, out * 0.885),
                (0.011, out * 0.80),
                (0, out * 0.80),
            ],
            c,
            36,
        )
        lathe(
            "nut ring",
            "trim",
            [
                (0.0245, out * 0.80),
                (0.029, out * 0.80),
                (0.029, out * 0.845),
                (0.0245, out * 0.845),
            ],
            c,
            36,
        )
        # Brake drum and duct on the car's side of the wheel: they steer but do not spin.
        part = "upright_" + corner
        inner = -s * half
        drum = 0.055 + wide
        lathe(
            "drum",
            "carbon",
            [
                (0.224, inner * 0.55),
                (0.222, inner),
                (0.216, inner - s * drum),
                (0.205, inner - s * (drum + 0.012)),
                (0.10, inner - s * (drum + 0.02)),
                (0.0, inner - s * (drum + 0.02)),
            ],
            c,
            72,
        )
        lathe("back", "carbon", [(0.232, inner * 0.80), (0.215, inner * 0.72)], c, 72)
        yy = s * (y - half - drum - 0.018)
        scoop = [
            [
                (x + 0.02 + dx, yy - s * (w * (0.5 + 0.5 * math.cos(a))), 0.36 + h * math.sin(a))
                for a in np.linspace(0, TAU, 28, endpoint=False)
            ]
            for dx, w, h in (
                (0.0, 0.012, 0.09),
                (0.09, 0.035, 0.105),
                (0.17, 0.05, 0.115),
                (0.172, 0.044, 0.108),
                (0.10, 0.028, 0.095),
            )
        ]
        grid("duct", "carbon", scoop, close=True, caps=False)


# ---------------------------------------------------------------- rear wing
def wing_element(name, material, lead, trail, thick, camber, half, lift):
    rows = []
    for y in np.linspace(-half, half, level(33, 21, 9)):
        k = (abs(y) / half) ** 2.2
        a = (lead[0], lead[1] + lift[0] * k)
        b = (trail[0], trail[1] + lift[1] * k)
        rows.append([(p.x, y, p.y) for p in foil(a, b, thick, camber)])
    return grid(name, material, rows, close=True, caps=True)


part = "rear_wing"
wing_element(
    "main plane",
    "paint",
    (-2.425, 0.826),
    (-2.675, 0.945),
    0.115 * 0.27,
    0.026,
    0.645,
    (0.062, 0.026),
)
part = "rear_flap"
wing_element(
    "flap", "paint", (-2.662, 0.968), (-2.838, 1.066), 0.10 * 0.2, 0.014, 0.645, (0.026, 0.012)
)
part = "rear_wing"
tube(
    "drs pod",
    "carbon",
    smooth_path([(-2.44, 0, 0.905), (-2.52, 0, 0.945), (-2.62, 0, 0.985), (-2.70, 0, 1.03)]),
    lambda t: 0.006 + 0.02 * math.sin(math.pi * min(1, t * 0.9 + 0.1)) ** 0.7,
    16,
)
tube("drs rod", "metal", [(-2.66, 0, 1.005), (-2.75, 0, 1.032)], 0.0055, 10)
for s in (1, -1):  # flap pivots
    tube("pivot", "metal", [(-2.70, s * 0.625, 1.015), (-2.70, s * 0.655, 1.017)], 0.011, 14)


# ---------------------------------------------------------------- tail
def rounded(cx, cy, cz, w, h, n=28, power=4.0):
    ring = []
    for a in np.linspace(0, TAU, n, endpoint=False):
        c, s_ = math.cos(a), math.sin(a)
        ring.append(
            (
                cx,
                cy + w * abs(c) ** (2 / power) * (1 if c > 0 else -1),
                cz + h * abs(s_) ** (2 / power) * (1 if s_ > 0 else -1),
            )
        )
    return ring


part = "rear_structure"
grid(
    "crash box",
    "carbon",
    [
        rounded(x, 0, z, w, h)
        for x, z, w, h in (
            (-2.2, 0.43, 0.10, 0.09),
            (-2.45, 0.425, 0.065, 0.062),
            (-2.72, 0.42, 0.05, 0.05),
            (-2.90, 0.42, 0.045, 0.048),
            (-2.915, 0.42, 0.040, 0.043),
        )
    ],
    close=True,
    caps=True,
)
box("rain lamp", "carbon", (-2.918, 0, 0.42), (0.02, 0.078, 0.082), 0.006)
if not fine():
    box("led", "lamp", (-2.929, 0, 0.42), (0.006, 0.06, 0.07), 0)
for i in range(5 if fine() else 0):
    for j in range(3):
        box(
            "led",
            "lamp",
            (-2.929, (j - 1) * 0.021, 0.42 + (i - 2) * 0.0145),
            (0.006, 0.017, 0.0105),
            0.002,
            1,
        )
part = "exhaust"
lathe_pipe = [
    (0.052, 0.0),
    (0.050, 0.22),
    (0.053, 0.40),
    (0.0545, 0.405),
    (0.0505, 0.402),
    (0.047, 0.30),
    (0.046, 0.05),
    (0, 0.05),
]
rows = [
    [
        (-2.22 - y, r * math.cos(a), 0.585 + 0.10 * y + r * math.sin(a))
        for a in np.linspace(0, TAU, 40, endpoint=False)
    ]
    for r, y in lathe_pipe
]
grid("exhaust", "exhaust", rows, close=True)
for s in (1, -1):
    rows = [
        [
            (
                -2.22 - y,
                s * 0.075 + 0.36 * r * math.cos(a),
                0.60 + 0.10 * y + 0.36 * r * math.sin(a),
            )
            for a in np.linspace(0, TAU, 20, endpoint=False)
        ]
        for r, y in [(r, y * 0.8) for r, y in lathe_pipe]
    ]
    grid("wastegate", "exhaust", rows, close=True)

# Shark fin: a blade standing on the engine cover's spine.
part = "engine_cover"
top = smooth_path(
    [(-0.98, 0, 1.050), (-1.25, 0, 1.045), (-1.6, 0, 1.012), (-1.95, 0, 0.945), (-2.10, 0, 0.900)],
    7,
)
rows = []
for p in top:
    foot = drop(body_tree, p.x, 0.007) - 0.02
    t = (p.x + 0.98) / (-2.10 + 0.98)
    lean = 0.055 * t  # the trailing edge leans back
    half = 0.0065
    height = max(p.z, foot + 0.021) - foot
    col = []
    for h in (0, 0.25, 0.5, 0.75, 0.94, 0.985):
        col.append((p.x - lean * h, half * (1 - 0.35 * h), foot + height * h))
    col.append((p.x - lean, 0, foot + height))
    rows.append(col + [(a, -b, c) for a, b, c in col[-2::-1]])
grid("fin", "paint", rows, caps=False)
last = rows[-1]
mesh("fin edge", "paint", last, [tuple(range(len(last)))])

# ---------------------------------------------------------------- cockpit
part = "cockpit"
ANGLES = np.linspace(0, TAU, level(96, 56, 28), endpoint=False)


def opening(k, z, dx=0.0, wide=1.0):
    ring = []
    for a in ANGLES:
        c, s_ = math.cos(a), math.sin(a)
        e = 2 / 2.6
        ring.append(
            (
                dx + A * k * abs(c) ** e * (1 if c > 0 else -1),
                B * k * wide * abs(s_) ** e * (1 if s_ > 0 else -1),
                z,
            )
        )
    return ring


grid(
    "tub",
    "carbon",
    [
        opening(1.03, 0.722),
        opening(1.0, 0.70),
        opening(0.98, 0.60),
        opening(0.96, 0.48, 0.01, 0.97),
        opening(0.90, 0.385, 0.02, 0.92),
        opening(0.6, 0.36, 0.03, 0.9),
        opening(0.05, 0.36, 0.03),
    ],
    close=True,
)
tube(
    "rim",
    "upholstery",
    [Vector(p) for p in opening(1.012, 0.729)],
    0.0125,
    14,
    flat=1.0,
    closed=True,
)

# Seat: a moulded shell, high at the shoulders.
spine = smooth_path(
    [
        (-0.30, 0, 0.735),
        (-0.275, 0, 0.62),
        (-0.20, 0, 0.50),
        (-0.08, 0, 0.42),
        (0.08, 0, 0.40),
        (0.24, 0, 0.445),
    ],
    6,
)
rows = []
for i, p in enumerate(spine):
    t = i / (len(spine) - 1)
    w = 0.175 - 0.02 * math.cos(t * TAU)
    wrap = 0.10 * (0.55 + 0.45 * math.sin(math.pi * t))
    rows.append(
        [
            (
                p.x + (0.75 * wrap * abs(u) ** 3 if t < 0.5 else 0),
                w * u,
                p.z + wrap * abs(u) ** 3 * (0.35 if t < 0.35 else 1),
            )
            for u in np.linspace(-1, 1, 21)
        ]
    )
seat = grid("seat", "upholstery", rows)
modify(seat, "SOLIDIFY", thickness=0.018)
# Headrest: a horseshoe of padding round the back of the opening.
path = [(0.10, 0.212), (-0.05, 0.214), (-0.20, 0.205), (-0.31, 0.165), (-0.365, 0.09), (-0.38, 0)]
path = smooth_path([(x, y, 0.752 + 0.03 * max(0, -x - 0.05)) for x, y in path], 7)
path = path + [Vector((p.x, -p.y, p.z)) for p in path[-2::-1]]
rows = []
for i, p in enumerate(path):
    t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
    side = t.cross(Vector((0, 0, 1))).normalized()
    edge = min(1, 0.35 + min(i, len(path) - 1 - i) / 5)
    ring = []
    for a in np.linspace(0, TAU, 20, endpoint=False):
        c, s_ = math.cos(a), math.sin(a)
        q = 2 / 3.2
        ring.append(
            p
            + side * 0.030 * edge * abs(c) ** q * math.copysign(1, c)
            + Vector((0, 0, 0.052 * edge * abs(s_) ** q * math.copysign(1, s_)))
        )
    rows.append(ring)
grid("headrest", "upholstery", rows, close=True, caps=True)
for s in (1, -1) if fine() else ():  # shoulder and lap belts
    for pts, w in (
        (
            [
                (-0.285, s * 0.07, 0.735),
                (-0.245, s * 0.065, 0.63),
                (-0.165, s * 0.055, 0.525),
                (-0.05, s * 0.028, 0.455),
                (0.0, 0, 0.44),
            ],
            0.022,
        ),
        ([(-0.12, s * 0.165, 0.50), (-0.05, s * 0.09, 0.452), (0.0, 0, 0.443)], 0.018),
    ):
        path = smooth_path(pts, 7)
        rows = [[p + Vector((0.012, y * w, 0.012)) for y in (-1, 1)] for p in path]
        if abs(pts[0][1]) > 0.1:
            rows = [[p + Vector((x * w, 0, 0.012)) for x in (-1, 1)] for p in path]
        modify(grid("belt", "trim", rows), "SOLIDIFY", thickness=0.003)
part = "cockpit"
lathe_buckle = [(0.0, 0.468), (0.02, 0.467), (0.026, 0.461), (0.026, 0.45)]
grid(
    "buckle",
    "metal",
    [
        [
            (0.012 + r * math.cos(a), r * math.sin(a), z)
            for a in np.linspace(0, TAU, 24, endpoint=False)
        ]
        for r, z in lathe_buckle
    ],
    close=True,
)

# Steering wheel, built flat in y-z and then leaned towards the driver.
part = "steering_wheel"
before = {name: len(objs) for name, objs in groups.items()}
box("wheel body", "carbon", (0, 0, 0), (0.022, 0.20, 0.115), 0.010, 4)
box("wheel lower", "carbon", (0, 0, -0.045), (0.020, 0.13, 0.05), 0.009, 3)
box("screen", "screen", (-0.0125, 0, 0.018), (0.003, 0.092, 0.050), 0.0012, 2)
for s in (1, -1):
    tube(
        "grip",
        "upholstery",
        smooth_path(
            [
                (0, s * 0.092, 0.058),
                (0, s * 0.128, 0.050),
                (0, s * 0.140, 0.010),
                (0, s * 0.134, -0.035),
                (0, s * 0.098, -0.060),
            ],
            6,
        ),
        lambda t: 0.0125 + 0.003 * math.sin(math.pi * t),
        14,
        up=(1, 0, 0),
    )
    for dy, dz, m in (
        ()
        if not fine()
        else (
            (0.064, 0.036, "trim"),
            (0.064, 0.012, "metal"),
            (0.080, 0.024, "metal"),
            (0.064, -0.014, "trim"),
            (0.046, -0.034, "metal"),
            (0.022, -0.040, "metal"),
        )
    ):
        tube("button", m, [(-0.010, s * dy, dz), (-0.017, s * dy, dz)], 0.0062, 12)
    box("paddle", "metal", (0.018, s * 0.085, 0.01), (0.004, 0.05, 0.05), 0.0018, 2)
place = Matrix.Translation((0.235, 0, 0.672)) @ Matrix.Rotation(math.radians(-22), 4, "Y")
for name, objs in groups.items():
    for obj in objs[before.get(name, 0) :]:
        obj.data.transform(place)
part = "cockpit"
tube("column", "carbon", [(0.25, 0, 0.668), (0.42, 0, 0.60)], 0.022, 16)
# Dash cowl between the rim and the halo's foot.
rows = []
for x in np.linspace(0.36, 0.66, 9):
    w = 0.20 - 0.30 * max(0, x - 0.42)
    h = 0.022 * math.sin(math.pi * min(1, (x - 0.33) / 0.40))
    rows.append([(x, w * u, 0.724 + h * (1 - abs(u) ** 3)) for u in np.linspace(-1, 1, 17)])
grid("cowl", "carbon", rows)

# ---------------------------------------------------------------- mirrors
part = "mirrors"
for s in (1, -1):
    shell, glass = [], []
    centre = Vector((0.325, s * 0.545, 0.80))
    for x, k in (
        (0.060, 0.05),
        (0.058, 0.35),
        (0.050, 0.62),
        (0.036, 0.82),
        (0.015, 0.95),
        (-0.012, 1.0),
        (-0.036, 1.0),
        (-0.038, 0.97),
        (-0.030, 0.90),
    ):
        shell.append(
            [
                centre + Vector((px * 0 + x, py, pz))
                for px, py, pz in rounded(0, 0, 0, 0.098 * k, 0.038 * k, 40, 3.4)
            ]
        )
    grid("mirror", "paint", shell, close=True)
    glass = [
        centre + Vector((-0.031, py, pz)) for _, py, pz in rounded(0, 0, 0, 0.090, 0.0345, 40, 3.4)
    ]
    mesh("mirror glass", "mirror", glass, [tuple(range(40))])
    for x in (0.355, 0.315):
        foot = drop(body_tree, x - 0.06, s * 0.40) or 0.70
        tube(
            "stalk",
            "carbon",
            smooth_path(
                [
                    (x - 0.06, s * 0.40, foot - 0.01),
                    (x - 0.03, s * 0.45, foot + 0.045),
                    (x, s * 0.50, 0.785),
                ],
                5,
            ),
            0.0075,
            10,
            flat=0.5,
        )

# ---------------------------------------------------------------- floor and small aero parts
part = "floor"


def floor_edge(x):
    y = 0.95
    while y > 0.3:
        if drop(floor_tree, x, y + 0.007) is not None:
            return y, drop(floor_tree, x, y - 0.02) or drop(floor_tree, x, y + 0.007)
        y -= 0.004
    return None


for start, end in ((0.12, -0.42), (-0.46, -0.98), (-1.02, -1.50)):  # edge wings, in three lengths
    for s in (1, -1):
        rows = []
        for x in np.linspace(start, end, level(18, 10, 5)):
            hit = floor_edge(x)
            if not hit:
                continue
            y, z = hit
            rows.append(
                [
                    (x, s * (y - 0.030), z + 0.016),
                    (x, s * (y - 0.004), z + 0.019),
                    (x, s * (y + 0.014), z + 0.030),
                    (x, s * (y + 0.020), z + 0.052),
                ]
            )
        modify(grid("edge wing", "carbon", rows), "SOLIDIFY", thickness=0.005)
        for x in np.linspace(start - 0.03, end + 0.03, 4) if LEVEL == 0 else ():
            y, z = floor_edge(x)
            box("bracket", "metal", (x, s * (y - 0.022), z + 0.009), (0.018, 0.005, 0.02), 0.001, 1)
for s in (1, -1):  # fences at the mouth of the floor
    part = "floor"
    for y, out in ((0.33, 0.02), (0.41, 0.045), (0.49, 0.075)):
        rows = []
        for t in np.linspace(0, 1, 12):
            x = 0.70 - 0.42 * t
            roof = drop(floor_tree, min(x, 0.60), s * y) or 0.33
            rows.append(
                [
                    (x, s * (y + out * t * t), 0.115 + 0.03 * (1 - t)),
                    (x, s * (y + 0.6 * out * t * t), 0.21),
                    (x, s * (y + 0.3 * out * t * t), max(0.24, roof - 0.004)),
                ]
            )
        modify(grid("fence", "carbon", rows), "SOLIDIFY", thickness=0.006)
    part = "nose"
    tube(
        "nose camera",
        "carbon",
        smooth_path(
            [
                (1.99, s * 0.155, 0.415),
                (1.94, s * 0.158, 0.418),
                (1.86, s * 0.158, 0.424),
                (1.80, s * 0.152, 0.428),
            ],
            5,
        ),
        lambda t: 0.004 + 0.017 * math.sin(math.pi * min(1, 0.12 + t * 0.85)) ** 0.6,
        14,
    )
part = "floor"
box("plank", "carbon", (-0.85, 0, 0.098), (2.6, 0.30, 0.012), 0.004)
part = "nose"
tube(
    "pitot",
    "metal",
    [(1.62, 0, 0.58), (1.62, 0, 0.655), (1.632, 0, 0.665), (1.70, 0, 0.665)],
    0.0042,
    8,
)
part = "tub"
for x, h in ((0.98, 0.05), (1.06, 0.035)):
    tube(
        "aerial",
        "carbon",
        [(x, 0, drop(body_tree, x, 0.007) - 0.005), (x - 0.02, 0, drop(body_tree, x, 0.007) + h)],
        lambda t: 0.008 - 0.004 * t,
        10,
        flat=0.4,
        up=(0, 1, 0),
    )
part = "rear_structure"
mesh(
    "jack hook",
    "metal",
    *(lambda p: (p, [(0, 1, 2, 3)]))(
        [(-2.86, -0.02, 0.36), (-2.86, 0.02, 0.36), (-2.90, 0.02, 0.372), (-2.90, -0.02, 0.372)]
    ),
)

# ---------------------------------------------------------------- driver
part = "driver"
HEAD = Vector((-0.115, 0, 0.812))


def skull(az, el, grow=0.0):
    """A point on the helmet: azimuth 0 faces forward, elevation in radians."""
    ca, ce, se = math.cos(az), math.cos(el), math.sin(el)
    length = 0.146 if ca > 0 else 0.138
    x = (length + grow) * ca * ce
    y = (0.122 + grow) * math.sin(az) * ce
    z = (0.128 + grow) * se
    if ca > 0 and el < 0:  # the chin bar juts forward and stays narrow
        x += 0.020 * ca * min(1, -el / 0.5)
    if el < -0.35:
        k = (-el - 0.35) / 1.2
        x, y = x * (1 - 0.18 * k), y * (1 - 0.12 * k)
    return HEAD + Vector((x, y, z))


na, ne = level(64, 36, 18), level(30, 18, 9)
grid(
    "helmet",
    "helmet",
    [
        [skull(a, e) for a in np.linspace(0, TAU, na, endpoint=False)]
        for e in np.linspace(-0.95, 1.5705, ne)
    ],
    close=True,
)
VISOR = 1.38
rows = [
    [skull(a, e, 0.0035) for a in np.linspace(-VISOR, VISOR, level(48, 28, 12))]
    for e in np.linspace(-0.13, 0.42, level(12, 8, 4))
]
grid("visor", "visor", rows)
if fine():
    for e in (-0.145, 0.435):  # the seal round the visor
        tube(
            "seal", "trim", [skull(a, e, 0.002) for a in np.linspace(-VISOR, VISOR, 28)], 0.0032, 8
        )
    for s in (1, -1):
        rows = [
            [
                HEAD
                + Vector((-0.02 + 0.014 * math.cos(a), s * (0.119 + d), 0.03 + 0.014 * math.sin(a)))
                for a in np.linspace(0, TAU, 16, endpoint=False)
            ]
            for d in (0.0, 0.007)
        ]
        grid("visor pivot", "metal", rows, close=True, caps=True)
    rows = []  # the lip at the back of the crown
    for a in np.linspace(math.pi - 0.75, math.pi + 0.75, 20):
        edge = 1 - abs((a - math.pi) / 0.75) ** 3
        p = skull(a, 0.62)
        rows.append([p, p + Vector((-0.026 * edge, 0, 0.012 * edge)), skull(a, 0.48)])
    grid("helmet lip", "helmet", rows)
rows = []  # shoulders and chest, mostly hidden by the cockpit's edge
for x, w, z, h in (
    (-0.27, 0.06, 0.63, 0.05),
    (-0.25, 0.165, 0.63, 0.085),
    (-0.17, 0.185, 0.62, 0.095),
    (-0.07, 0.175, 0.585, 0.095),
    (0.03, 0.15, 0.53, 0.085),
    (0.10, 0.10, 0.49, 0.05),
):
    rows.append(rounded(x, 0, z, w, h, level(32, 20, 12), 2.6))
grid("torso", "suit", rows, close=True, caps=True)
for s in (1, -1):
    tube(
        "arm",
        "suit",
        smooth_path(
            [
                (-0.17, s * 0.165, 0.64),
                (-0.03, s * 0.185, 0.575),
                (0.10, s * 0.172, 0.60),
                (0.185, s * 0.145, 0.665),
            ],
            5,
        ),
        lambda t: 0.043 - 0.014 * t,
        14,
    )
    rows = [
        rounded(x, s * y, z, w, h, level(20, 14, 8), 2.4)
        for x, y, z, w, h in (
            (0.165, 0.147, 0.655, 0.018, 0.022),
            (0.185, 0.142, 0.668, 0.029, 0.036),
            (0.215, 0.136, 0.680, 0.030, 0.040),
            (0.243, 0.130, 0.684, 0.025, 0.034),
            (0.262, 0.126, 0.682, 0.010, 0.014),
        )
    ]
    grid("glove", "glove", rows, close=True, caps=True)

# ---------------------------------------------------------------- power unit
# Schematic: the layout and rough proportions are right, the detail is not any manufacturer's.
if LEVEL == 0:

    def pipe(name, material, points, r):
        tube(name, material, smooth_path(points, 6), r, 14)

    part = "pu_battery"
    box("energy store", "pu", (-0.60, 0, 0.165), (0.34, 0.52, 0.085), 0.012)
    part = "pu_fuel"
    rows = [
        rounded(x, 0, 0.42, w, h, 32, 5)
        for x, w, h in (
            (-0.45, 0.16, 0.15),
            (-0.47, 0.20, 0.19),
            (-0.76, 0.21, 0.20),
            (-0.78, 0.17, 0.16),
        )
    ]
    grid("fuel cell", "suit", rows, close=True, caps=True)
    part = "pu_ice"
    box("crankcase", "pu", (-1.11, 0, 0.245), (0.50, 0.24, 0.17), 0.02)
    for s in (1, -1):
        rows = [
            [
                (x, s * (0.055 + 0.62 * v + u * 0.055), 0.30 + 0.62 * v * 0.95 - s * s * u * 0.045)
                for u, v in (
                    (-1, 0.0),
                    (1, 0.0),
                    (1.1, 0.10),
                    (1.5, 0.12),
                    (1.5, 0.235),
                    (1.1, 0.26),
                    (-1.1, 0.26),
                    (-1.5, 0.235),
                    (-1.5, 0.12),
                    (-1.1, 0.10),
                )
            ]
            for x in (-1.355, -1.35, -0.875, -0.87)
        ]
        grid("cylinder bank", "pu", rows, close=True, caps=True)
        rows = [
            [
                (x, s * (0.225 + dy), 0.515 + dz)
                for dy, dz in (
                    (-0.05, 0.02),
                    (0.05, -0.025),
                    (0.062, 0.0),
                    (0.0, 0.045),
                    (-0.045, 0.045),
                )
            ]
            for x in np.linspace(-1.33, -0.89, 12)
        ]
        grid("cam cover", "trim", rows, close=True, caps=True)
        for i in range(3):
            x = -0.96 - 0.15 * i
            pipe(
                "inlet runner",
                "metal",
                [(x, s * 0.10, 0.555), (x, s * 0.16, 0.58), (x, s * 0.20, 0.535)],
                0.019,
            )
            pipe(
                "primary",
                "exhaust",
                [
                    (x, s * 0.27, 0.42),
                    (x - 0.03, s * 0.345, 0.385),
                    (x - 0.12, s * 0.35, 0.37),
                    (-1.42, s * 0.24, 0.41),
                    (-1.50, s * 0.09, 0.44),
                ],
                0.017,
            )
    rows = [
        rounded(x, 0, 0.575, w, h, 28, 3)
        for x, w, h in (
            (-0.87, 0.04, 0.025),
            (-0.89, 0.075, 0.042),
            (-1.32, 0.075, 0.042),
            (-1.34, 0.04, 0.025),
        )
    ]
    grid("plenum", "carbon", rows, close=True, caps=True)
    part = "pu_turbo"
    for x, r, m in (
        (-0.835, 0.085, "metal"),
        (-1.52, 0.092, "exhaust"),
    ):  # split compressor and turbine
        ring = [
            (x, r * 0.62 * math.cos(a), 0.44 + r * 0.62 * math.sin(a))
            for a in np.linspace(0.0, 4.9, 26)
        ]
        tube("volute", m, ring, lambda t: 0.022 + 0.020 * t, 16, up=(1, 0, 0))
        grid(
            "turbo housing",
            m,
            [
                [
                    (x + d, k * r * math.cos(a), 0.44 + k * r * math.sin(a))
                    for a in np.linspace(0, TAU, 32, endpoint=False)
                ]
                for d, k in ((-0.05, 0.38), (-0.03, 0.62), (0.03, 0.62), (0.055, 0.38))
            ],
            close=True,
            caps=True,
        )
    part = "pu_mgu_h"
    grid(
        "mgu-h",
        "pu_electric",
        [
            [
                (x, r * math.cos(a), 0.44 + r * math.sin(a))
                for a in np.linspace(0, TAU, 32, endpoint=False)
            ]
            for x, r in ((-1.27, 0.02), (-1.27, 0.047), (-1.43, 0.047), (-1.43, 0.02))
        ],
        close=True,
        caps=True,
    )
    part = "pu_mgu_k"
    grid(
        "mgu-k",
        "pu_electric",
        [
            [
                (x, 0.19 + r * math.cos(a), 0.215 + r * math.sin(a))
                for a in np.linspace(0, TAU, 36, endpoint=False)
            ]
            for x, r in (
                (-1.10, 0.02),
                (-1.10, 0.062),
                (-1.115, 0.068),
                (-1.335, 0.068),
                (-1.35, 0.062),
                (-1.35, 0.02),
            )
        ],
        close=True,
        caps=True,
    )
    part = "pu_gearbox"
    rows = [
        rounded(x, 0, z, w, h, 32, 4)
        for x, z, w, h in (
            (-1.63, 0.33, 0.15, 0.17),
            (-1.66, 0.33, 0.165, 0.185),
            (-1.95, 0.36, 0.11, 0.15),
            (-2.28, 0.38, 0.105, 0.14),
            (-2.42, 0.41, 0.07, 0.08),
        )
    ]
    grid("gear case", "carbon", rows, close=True, caps=True)
    for s in (1, -1):
        tube("driveshaft", "metal", [(REAR, s * 0.10, 0.37), (REAR, s * 0.56, 0.36)], 0.021, 16)

# ---------------------------------------------------------------- join by part and material
PIVOTS = {
    "rear_flap": (-2.834, 0, 1.062),
    "steering_wheel": (0.235, 0, 0.672),
    "driver": tuple(HEAD),
}
for corner, x, y in (
    ("fl", FRONT, 0.835),
    ("fr", FRONT, -0.835),
    ("rl", REAR, 0.8),
    ("rr", REAR, -0.8),
):
    PIVOTS["wheel_" + corner] = PIVOTS["upright_" + corner] = (x, y, 0.36)
ALIAS = {"accent": "trim"}
merged = {}
for (owner, material), objs in groups.items():
    merged.setdefault((owner, ALIAS.get(material, material)), []).extend(o for o in objs if o)
total = 0
final = []
for (owner, material), objs in sorted(merged.items()):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
        obj.data.materials.clear()
        for uv in [u.name for u in obj.data.uv_layers]:
            obj.data.uv_layers.remove(obj.data.uv_layers[uv])
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = obj.data.name = f"{owner}__{material}"
    slot = bpy.data.materials.get(material) or bpy.data.materials.new(material)
    slot.use_nodes = True
    obj.data.materials.clear()
    obj.data.materials.append(slot)
    pivot = Vector(PIVOTS.get(owner, (0, 0, 0)))
    obj.data.transform(Matrix.Translation(-pivot))
    root = bpy.data.objects.get(owner)
    if root is None:
        root = bpy.data.objects.new(owner, None)
        scene.collection.objects.link(root)
        root.location = pivot
    obj.parent = root
    tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    total += tris
    print("PART", obj.name, tris)
    final.append(obj)
bpy.context.view_layer.update()
print("TRIANGLES", total)

# ---------------------------------------------------------------- bake occlusion into the vertices
bpy.ops.mesh.primitive_plane_add(size=9)
ground = bpy.context.object
world = bpy.data.worlds.new("w")
scene.world = world
world.light_settings.distance = 0.9
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.use_denoising = False
scene.cycles.samples = level(64, 48, 48)
inside = ("pu_",)  # the power unit is shown on its own, so the bodywork must not darken it
for obj in final:
    owner = obj.name.split("__")[0]
    # Wheels turn: only their own shape may shade them, or a shadow would spin with the tyre.
    alone = owner.startswith("wheel_") or owner.startswith(inside)
    for other in [*final, ground]:
        mate = other is not ground and other.name.split("__")[0]
        family = mate and (mate == owner or (owner.startswith(inside) and mate.startswith(inside)))
        other.hide_render = bool(
            mate and mate.startswith(inside) and not owner.startswith(inside)
        ) or (alone and not family)
    obj.data.color_attributes.new("ao", "BYTE_COLOR", "POINT")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.bake(type="AO", target="VERTEX_COLORS")
for obj in final:
    obj.hide_render = False
bpy.data.objects.remove(ground)
if "--blend" in sys.argv:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.splitext(OUT)[0] + ".blend")
bpy.ops.export_scene.gltf(
    filepath=OUT,
    export_format="GLB",
    export_vertex_color="ACTIVE",
    export_all_vertex_colors=False,
    export_image_format="NONE",
    export_yup=True,
    export_texcoords=False,
)
