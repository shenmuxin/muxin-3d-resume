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
  2. measure the bust, place 7 focus anchors (focus-start, focus-1..5, focus-works)
  3. bake a 350-frame 360° orbit for the glb Camera (CameraAction, 24 fps)
  4. save blender/Muxin_resume.blend and export web/public/models/me.glb
     with cameras + animation (the two things the previous export dropped)
"""
import bpy
import math
import os
import sys
from mathutils import Vector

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

# ---- camera choreography -------------------------------------------------
# angle: degrees around the bust measured from the front (-Y), + = toward +X
# r: orbit radius (bust is ~1.9 tall, 1.8 wide)
# dz: camera height above the aim point
# aim_z: what the camera looks at (face / chest), also where DoF focuses
# shift: camera-space lateral aim offset -> pushes the subject left of centre
#        (leaves room for the resume timeline on the right)
POSES = [
    # name          angle   r     dz    aim_z  shift
    ("focus-start", -12.0, 4.25, 0.02, 0.45, 0.00),
    ("focus-1",      38.0, 3.60, 0.10, 0.58, 0.22),
    ("focus-2",      86.0, 3.40, 0.02, 0.60, 0.22),
    ("focus-3",     148.0, 3.70, 0.12, 0.62, 0.22),
    ("focus-4",     238.0, 3.40, 0.04, 0.58, 0.22),
    ("focus-5",     318.0, 3.55, 0.10, 0.60, 0.22),
    ("focus-works", 360.0, 3.90, 0.02, 0.58, 0.00),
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


def create_focus_empties():
    col = bpy.data.collections.get("FocusPoints")
    if not col:
        col = bpy.data.collections.new("FocusPoints")
        bpy.context.scene.collection.children.link(col)
    objs = {}
    for name, angle, r, dz, aim_z, shift in POSES:
        o = bpy.data.objects.new(name, None)
        o.empty_display_type = 'PLAIN_AXES'
        o.empty_display_size = 0.12
        col.objects.link(o)
        # anchor sits on the model axis, at the point the camera focuses on
        o.location = (0.0, 0.0, aim_z)
        objs[name] = o
    return objs


def pose_camera(name, angle_deg, r, dz, aim_z, shift):
    """Return (position, quaternion) for one pose. Model faces -Y."""
    a = math.radians(angle_deg)
    target = Vector((0.0, 0.0, aim_z))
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


def bake_camera(cam):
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

    poses = [pose_camera(*p) for p in POSES]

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
        export_extras=False,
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

    create_focus_empties()
    bake_camera(cam)
    decimate_meshes(DECIMATE_RATIO)
    optimize_images()

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    log("saved", BLEND_OUT)
    export_glb(GLB_OUT)
    log("done")


if __name__ == "__main__":
    main()
