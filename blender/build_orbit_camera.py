"""
Build the orbiting-camera scene for the 3D resume, then export me.glb.

Blender coords: Z up, model faces -Y.
Run headless from the repo root:
  blender -b blender/Muxin.blend --python blender/build_orbit_camera.py

Tune the orbit in POSES below (angle / radius / height / aim point / lateral shift),
then re-run. The web app reads the glb camera animation by name (CameraAction),
so the export must keep cameras + animations on.

What it does
  1. remove old focus-* empties / old CameraAction
  2. stick placeholder sticker cards on both cheeks (sticker-R1…L3)
  3. put every focus anchor (focus-start, focus-1..5, focus-works) on a sticker,
     so the app's depth-of-field always focuses on a sticker / the face
  4. bake a 350-frame orbit for the glb Camera (CameraAction, 24 fps)
  4. save blender/Muxin_resume.blend and export web/public/models/me.glb
     with cameras + animation (the two things the previous export dropped)
"""
import bpy
import math
import os
import sys
from mathutils import Vector, Quaternion

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLEND_OUT = os.path.join(ROOT, "blender", "Muxin_resume.blend")
GLB_OUT = os.path.join(ROOT, "web", "public", "models", "me.glb")

FPS = 24
FRAMES_PER_NODE = 50
FOCUS_NAMES = ["focus-start", "focus-1", "focus-2", "focus-3", "focus-4", "focus-5", "focus-works"]
NODE_COUNT = 5
TOTAL_FRAMES = (NODE_COUNT + 1) * FRAMES_PER_NODE + FRAMES_PER_NODE  # 350 = 0..350
WORKS_HOLD = 300  # works pull-back finishes here, then lateral drift to TOTAL_FRAMES

# ---- web payload budget --------------------------------------------------
# GitHub Pages is slow from mainland China (~40 KB/s in testing), so keep the
# glb small: decimate the ~290k-vert bust and cap textures at 1K.
DECIMATE_RATIO = 0.25   # 1.0 = keep original mesh
TEXTURE_MAX = 1024      # longest edge of exported textures

# ---- placeholder stickers on both cheeks --------------------------------
# Flat cards stuck on the skin; each camera station focuses on one of them.
STICKER_TEXTURE = os.path.join(ROOT, "blender", "stickers", "placeholder.png")
STICKER_SIZE = 0.065      # plane edge in Blender units (head is ~0.5 wide)
STICKER_OFFSET = 0.015    # lift off the skin so it never clips
STICKER_SPECS = [
    # key     x      z     size   roll(deg)
    ("R1",  0.100, 0.470, 1.00,  -12.0),
    ("R2",  0.190, 0.415, 0.94,   18.0),
    ("R3",  0.135, 0.345, 0.88,  -30.0),
    ("L1", -0.100, 0.470, 1.00,   12.0),
    ("L2", -0.190, 0.415, 0.94,  -18.0),
    ("L3", -0.135, 0.345, 0.88,   30.0),
]

# ---- camera choreography -------------------------------------------------
# angle: degrees around the bust measured from the front (-Y), + = toward +X
# r: orbit radius (bust is ~1.9 tall, 1.8 wide)
# dz: camera height above the framing target
# shift: camera-space lateral aim offset -> pushes the subject left of centre
#        (leaves room for the resume timeline on the right)
# aim_dz: framing offset below the focus sticker (hero needs the face higher)
# sticker: which cheek sticker this station's DoF focuses on
# bokeh / range: per-anchor DoF strength and in-focus range (glb units)
POSES = [
    # name          angle    r    dz   shift  aim_dz  sticker bokeh range
    ("focus-start", -12.0, 4.25, 0.02, 0.00, -0.18, "R1", 2.2, 0.75),
    ("focus-1",      78.0, 3.35, 0.04, 0.06,  0.00, "R2", 2.6, 0.50),
    ("focus-2",      38.0, 3.55, 0.10, 0.06,  0.00, "R2", 2.6, 0.50),
    ("focus-3",       5.0, 3.50, 0.08, 0.06,  0.00, "R1", 2.6, 0.50),
    ("focus-4",     -40.0, 3.45, 0.06, 0.06,  0.00, "L1", 2.6, 0.50),
    ("focus-5",     -80.0, 3.45, 0.04, 0.06,  0.00, "L2", 2.6, 0.50),
    ("focus-works",   0.0, 3.90, 0.02, 0.00, -0.05, "R1", 2.2, 0.70),
]
WORKS_DRIFT = 1.10  # world +X drift while the works gallery slides in


def log(*a):
    print("[build]", *a)


def smootherstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6 - 15) + 10)


def lerp(a, b, t):
    return a + (b - a) * t


def mesh_bbox(skip_prefixes=("sticker",)):
    mn = Vector((1e18, 1e18, 1e18))
    mx = Vector((-1e18, -1e18, -1e18))
    found = False
    for o in bpy.context.scene.objects:
        if o.type != 'MESH' or o.hide_render:
            continue
        if any(o.name.lower().startswith(p) for p in skip_prefixes):
            continue
        found = True
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            for i in range(3):
                mn[i] = min(mn[i], w[i])
                mx[i] = max(mx[i], w[i])
    if not found:
        raise RuntimeError("no mesh found in scene")
    return mn, mx


def clean_old():
    for name in FOCUS_NAMES:
        o = bpy.data.objects.get(name)
        if o:
            bpy.data.objects.remove(o, do_unlink=True)
    # any stray focus-* empties
    for o in list(bpy.data.objects):
        if o.type == 'EMPTY' and o.name.startswith("focus"):
            bpy.data.objects.remove(o, do_unlink=True)

    # stickers from a previous run
    for o in list(bpy.data.objects):
        if o.name.lower().startswith("sticker"):
            bpy.data.objects.remove(o, do_unlink=True)

    cam = bpy.data.objects.get("Camera")
    if cam:
        if cam.animation_data:
            act = cam.animation_data.action
            cam.animation_data_clear()
            if act:
                bpy.data.actions.remove(act)
    for a in list(bpy.data.actions):
        if a.name.startswith("CameraAction"):
            bpy.data.actions.remove(a)
    return cam


def create_stickers():
    """Stick flat placeholder cards onto both cheeks (raycast the skin)."""
    img = bpy.data.images.load(STICKER_TEXTURE, check_existing=True)
    img.colorspace_settings.name = 'sRGB'

    mat = bpy.data.materials.get("StickerPlaceholder")
    if not mat:
        mat = bpy.data.materials.new("StickerPlaceholder")
        mat.use_nodes = True
        nt = mat.node_tree
        # node names are localized (Blender may run in Chinese), so find by type
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
            if out is not None:
                nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.interpolation = 'Linear'
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        bsdf.inputs["Roughness"].default_value = 0.8
        mat.blend_method = 'CLIP'          # -> glTF alphaMode MASK
        mat.alpha_threshold = 0.5
        mat.use_backface_culling = False

    model = None
    for o in bpy.context.scene.objects:
        if o.type == 'MESH' and not o.name.lower().startswith("sticker"):
            model = o
            break
    if model is None:
        raise RuntimeError("no model mesh to stick stickers onto")
    dg = bpy.context.evaluated_depsgraph_get()

    stickers = {}
    for key, x, z, size_mul, roll in STICKER_SPECS:
        hit, loc, nrm, _ = model.ray_cast(
            Vector((x, -1.0, z)), Vector((0.0, 1.0, 0.0)), distance=2.0, depsgraph=dg
        )
        if not hit:
            loc = Vector((x, -0.4, z))
            nrm = Vector((0.0, -1.0, 0.0))
        nrm = nrm.normalized()
        size = STICKER_SIZE * size_mul

        name = f"sticker-{key}"
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(
            [(-0.5, -0.5, 0.0), (0.5, -0.5, 0.0), (0.5, 0.5, 0.0), (-0.5, 0.5, 0.0)],
            [],
            [(0, 1, 2, 3)],
        )
        mesh.update()
        uvl = mesh.uv_layers.new(name="UVMap")
        for li, uv in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
            uvl.data[li].uv = uv

        obj = bpy.data.objects.new(name, mesh)
        obj.data.materials.append(mat)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = loc + nrm * STICKER_OFFSET
        obj.rotation_mode = 'QUATERNION'
        obj.rotation_quaternion = nrm.to_track_quat('Z', 'Y') @ Quaternion(
            (0, 0, 1), math.radians(roll)
        )
        obj.scale = (size, size, size)
        obj["is_sticker"] = True
        stickers[key] = {"obj": obj, "pos": obj.location.copy(), "normal": nrm}
        log(f"sticker {key}: surface=({loc.x:.3f},{loc.y:.3f},{loc.z:.3f}) size={size:.3f}")
    return stickers


def create_focus_empties(stickers):
    col = bpy.data.collections.get("FocusPoints")
    if not col:
        col = bpy.data.collections.new("FocusPoints")
        bpy.context.scene.collection.children.link(col)
    objs = {}
    for name, angle, r, dz, shift, aim_dz, key, bokeh, focus_range in POSES:
        o = bpy.data.objects.new(name, None)
        o.empty_display_type = 'PLAIN_AXES'
        o.empty_display_size = 0.12
        col.objects.link(o)
        # anchor sits exactly on this station's sticker: DoF focuses there
        o.location = stickers[key]["pos"]
        # per-anchor DoF (exported as glTF extras, read by Scene.tsx)
        o["dofBokeh"] = bokeh
        o["dofFocusRange"] = focus_range
        o["dofEnabled"] = True
        objs[name] = o
    return objs


def pose_camera(anchor, angle_deg, r, dz, shift, aim_dz):
    """Return (position, quaternion) for one pose. Model faces -Y."""
    a = math.radians(angle_deg)
    target = anchor + Vector((0.0, 0.0, aim_dz))
    pos = target + Vector((r * math.sin(a), -r * math.cos(a), dz))
    forward = (target - pos).normalized()
    up = Vector((0.0, 0.0, 1.0))
    right = forward.cross(up)
    if right.length < 1e-6:
        right = Vector((1.0, 0.0, 0.0))
    right.normalize()
    aim = target + right * shift
    quat = (aim - pos).to_track_quat('-Z', 'Y')
    return pos, quat


def bake_camera(cam, stickers):
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 0
    scene.frame_end = TOTAL_FRAMES
    scene.camera = cam
    cam.data.lens = 50.0
    cam.data.sensor_width = 36.0
    cam.data.sensor_fit = 'AUTO'
    cam.rotation_mode = 'QUATERNION'
    cam.animation_data_clear()

    poses = [
        pose_camera(stickers[p[6]]["pos"], p[1], p[2], p[3], p[4], p[5]) for p in POSES
    ]

    def sample(frame):
        """Analytic pose at a (float) frame."""
        if frame >= WORKS_HOLD:
            # lateral drift, orientation frozen at the works pose
            pos, quat = poses[-1]
            t = smootherstep((frame - WORKS_HOLD) / float(TOTAL_FRAMES - WORKS_HOLD))
            return pos + Vector((WORKS_DRIFT * t, 0.0, 0.0)), quat
        seg = min(int(frame // FRAMES_PER_NODE), NODE_COUNT)  # 0..5
        u = smootherstep((frame - seg * FRAMES_PER_NODE) / float(FRAMES_PER_NODE))
        p0, q0 = poses[seg]
        p1, q1 = poses[seg + 1]
        pos = p0.lerp(p1, u)
        quat = q0.slerp(q1, u)
        return pos, quat

    prev_q = None
    for f in range(0, TOTAL_FRAMES + 1):
        pos, quat = sample(float(f))
        if prev_q is not None and quat.dot(prev_q) < 0:  # keep the quaternion hemisphere
            quat.negate()
        prev_q = quat.copy()
        cam.location = pos
        cam.rotation_quaternion = quat
        cam.keyframe_insert(data_path="location", frame=f)
        cam.keyframe_insert(data_path="rotation_quaternion", frame=f)

    act = cam.animation_data.action
    act.name = "CameraAction"
    fcurves = list(iter_fcurves(act))
    for fcu in fcurves:
        for kp in fcu.keyframe_points:
            kp.interpolation = 'LINEAR'
    log("baked", len(fcurves), "fcurves,", TOTAL_FRAMES + 1, "frames")
    return act


def iter_fcurves(action):
    """Blender 5.x moved fcurves into layered action slots."""
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    out = []
    for layer in action.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                out.extend(cb.fcurves)
    return out


def optimize_images():
    max_side = TEXTURE_MAX
    for img in bpy.data.images:
        if img.type != 'IMAGE':
            continue
        # packed images are lazy: force them to load before reading .size
        if not img.has_data:
            try:
                img.reload()
            except Exception as e:
                log(f"reload failed {img.name}: {e}")
                continue
        w, h = img.size
        if w == 0 or h == 0:
            continue
        if max(w, h) > max_side:
            s = max_side / float(max(w, h))
            img.scale(max(1, int(w * s)), max(1, int(h * s)))
            log(f"resize {img.name}: {w}x{h} -> {img.size[0]}x{img.size[1]}")


def decimate_meshes(ratio):
    if not ratio or ratio >= 1.0:
        return
    for o in bpy.context.scene.objects:
        if o.type != 'MESH' or o.hide_render:
            continue
        if o.name.lower().startswith("sticker"):
            continue
        before = len(o.data.vertices)
        bpy.context.view_layer.objects.active = o
        mod = o.modifiers.new("OrbitDecimate", 'DECIMATE')
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        log(f"decimate {o.name}: {before} -> {len(o.data.vertices)} verts")


def export_glb(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format='GLB',
        use_selection=False,
        use_visible=False,
        export_apply=True,
        export_yup=True,
        export_cameras=True,            # <- the previous export dropped this
        export_animations=True,          # <- and this
        export_animation_mode='ACTIONS',
        export_force_sampling=True,
        export_frame_range=False,
        export_optimize_animation_size=False,
        export_lights=False,
        export_extras=True,             # dofBokeh / dofFocusRange on the focus anchors
        export_image_format='WEBP',
        export_image_quality=85,
        export_image_add_webp=False,
        export_image_webp_fallback=True,
    )
    log("exported", path, f"{os.path.getsize(path)/1e6:.2f} MB")


def main():
    mn, mx = mesh_bbox()
    center = (mn + mx) * 0.5
    size = mx - mn
    log("bbox min", tuple(round(v, 3) for v in mn), "max", tuple(round(v, 3) for v in mx))
    log("center", tuple(round(v, 3) for v in center), "size", tuple(round(v, 3) for v in size))
    log("model faces -Y (verified by render)")

    cam = clean_old()
    if cam is None:
        data = bpy.data.cameras.new("Camera")
        cam = bpy.data.objects.new("Camera", data)
        bpy.context.scene.collection.objects.link(cam)

    stickers = create_stickers()
    create_focus_empties(stickers)
    bake_camera(cam, stickers)
    decimate_meshes(DECIMATE_RATIO)
    optimize_images()

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    log("saved", BLEND_OUT)
    export_glb(GLB_OUT)
    log("done")


if __name__ == "__main__":
    main()
