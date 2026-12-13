"""
Build the sticker close-up scene for the 3D resume, then export me.glb.

Blender coords: Z up, model faces -Y.
Run headless from the repo root:
  blender -b blender/Muxin.blend --python blender/build_orbit_camera.py

What it does
  1. decimates the bust (web payload budget)
  2. sticks 6 placeholder stickers on both cheeks, each a subdivided patch
     snapped onto the decimated skin with closest_point_on_mesh -> no floating,
     kept clear of eyes/eyebrows, arranged as a slanted cluster
  3. every focus anchor (focus-start, focus-1..5, focus-works) sits on a
     sticker, so the app's depth-of-field always focuses on a sticker
  4. bakes CameraAction: macro close-ups with alternating high/low camera
     angles (the sticker cluster fills about half the frame), blended along
     spherical arcs around the head so the camera never cuts through it
  5. exports web/public/models/me.glb with cameras + animation + DoF extras
"""
import bpy
import math
import os
from mathutils import Vector, Quaternion

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLEND_OUT = os.path.join(ROOT, "blender", "Muxin_resume.blend")
GLB_OUT = os.path.join(ROOT, "web", "public", "models", "me.glb")

FPS = 24
FRAMES_PER_NODE = 50
FOCUS_NAMES = ["focus-start", "focus-1", "focus-2", "focus-3", "focus-4", "focus-5", "focus-works"]
NODE_COUNT = 5
TOTAL_FRAMES = (NODE_COUNT + 1) * FRAMES_PER_NODE + FRAMES_PER_NODE  # 350 = 0..350
WORKS_HOLD = 300
WORKS_DRIFT = 1.10

# ---- web payload budget --------------------------------------------------
DECIMATE_RATIO = 0.25   # 1.0 = keep original mesh
TEXTURE_MAX = 1024

# ---- cheek stickers ------------------------------------------------------
STICKER_TEXTURE = os.path.join(ROOT, "blender", "stickers", "placeholder.png")
STICKER_SUBDIV = 10     # grid resolution; vertices are snapped onto the skin
# key    x       z      size   roll(deg)  surface offset (layering)
STICKER_SPECS = [
    ("R1",  0.148, 0.347, 0.065,  20.0, 0.0015),
    ("R2",  0.198, 0.329, 0.061, -25.0, 0.0030),
    ("R3",  0.168, 0.301, 0.057,  40.0, 0.0045),
    ("L1", -0.148, 0.347, 0.065, -20.0, 0.0015),
    ("L2", -0.198, 0.329, 0.061,  25.0, 0.0030),
    ("L3", -0.168, 0.301, 0.057, -40.0, 0.0045),
]

# ---- framing -------------------------------------------------------------
HEAD_CENTER = Vector((0.0, 0.0, 0.55))     # for spherical camera transitions
FACE_CENTER = Vector((0.0, -0.10, 0.50))   # aim point for the wide shots

# macro: key = sticker used as the DoF anchor, aim = "R"/"L" sticker cluster,
#        dist = metres from the cluster centre, a = elevation, b = azimuth
# wide : aim = "face", a = absolute camera height, b = azimuth around the head
STATIONS = [
    # name          mode     key   aim     dist    a      b    roll  bokeh range
    ("focus-start", "wide",  "R1", "face", 3.95,  0.12, -14.0, -5.0,  2.2,  0.75),
    ("focus-1",     "macro", "R1", "R3",   0.32,  38.0,  22.0,  7.0,  2.6,  0.50),
    ("focus-2",     "macro", "R2", "R",    0.38, -28.0,  16.0, -8.0,  2.6,  0.50),
    ("focus-3",     "macro", "L1", "L3",   0.34,  38.0, -25.0, -7.0,  2.6,  0.50),
    ("focus-4",     "macro", "L2", "L3",   0.38, -18.0, -16.0,  8.0,  2.6,  0.50),
    ("focus-5",     "macro", "R3", "R",    0.42,  16.0,  10.0,  4.0,  2.6,  0.50),
    ("focus-works", "wide",  "R1", "face", 3.85,  0.55,   0.0,  0.0,  2.2,  0.70),
]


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
    for o in list(bpy.data.objects):
        if o.type == 'EMPTY' and o.name.startswith("focus"):
            bpy.data.objects.remove(o, do_unlink=True)
    for o in list(bpy.data.objects):
        if o.name.lower().startswith("sticker"):
            bpy.data.objects.remove(o, do_unlink=True)
    cam = bpy.data.objects.get("Camera")
    if cam and cam.animation_data:
        act = cam.animation_data.action
        cam.animation_data_clear()
        if act:
            bpy.data.actions.remove(act)
    for a in list(bpy.data.actions):
        if a.name.startswith("CameraAction"):
            bpy.data.actions.remove(a)
    return cam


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


def sticker_material():
    img = bpy.data.images.load(STICKER_TEXTURE, check_existing=True)
    img.colorspace_settings.name = 'sRGB'
    mat = bpy.data.materials.get("StickerPlaceholder")
    if mat:
        return mat
    mat = bpy.data.materials.new("StickerPlaceholder")
    mat.use_nodes = True
    nt = mat.node_tree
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
    bsdf.inputs["Roughness"].default_value = 0.85
    mat.blend_method = 'CLIP'
    mat.alpha_threshold = 0.5
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'DITHERED'   # glTF alphaMode MASK (no blend halo)
    mat.use_backface_culling = False
    return mat


def tangent_basis(normal):
    up = Vector((0.0, 0.0, 1.0))
    t = up - normal * up.dot(normal)
    if t.length < 1e-6:
        t = Vector((0.0, 1.0, 0.0))
    t.normalize()
    b = normal.cross(t)
    b.normalize()
    return t, b


def create_stickers():
    """Subdivided patches snapped onto the decimated skin (no floating)."""
    mat = sticker_material()
    model = next(
        (o for o in bpy.context.scene.objects
         if o.type == 'MESH' and not o.name.lower().startswith("sticker")),
        None,
    )
    if model is None:
        raise RuntimeError("no model mesh to stick stickers onto")

    stickers = {}
    for key, x, z, size, roll, offset in STICKER_SPECS:
        hit, loc, nrm, _ = model.ray_cast(
            Vector((x, -1.0, z)), Vector((0.0, 1.0, 0.0)), distance=2.0
        )
        if not hit:
            loc = Vector((x, -0.4, z))
            nrm = Vector((0.0, -1.0, 0.0))
        nrm = nrm.normalized()
        t, b = tangent_basis(nrm)
        ca, sa = math.cos(math.radians(roll)), math.sin(math.radians(roll))
        t2 = t * ca + b * sa
        b2 = -t * sa + b * ca

        verts, uvs = [], []
        n = STICKER_SUBDIV
        for j in range(n + 1):
            for i in range(n + 1):
                u = i / n - 0.5
                v = j / n - 0.5
                probe = loc + t2 * (u * size) + b2 * (v * size)
                # project along the centre normal: stable on a curved cheek
                ok, s_loc, s_nrm, _ = model.ray_cast(probe + nrm * 0.15, -nrm, distance=0.30)
                if not ok:
                    ok2, s_loc, s_nrm, _ = model.closest_point_on_mesh(probe, distance=0.05)
                    if not ok2:
                        s_loc, s_nrm = probe, nrm
                verts.append(s_loc + s_nrm.normalized() * offset)
                uvs.append((i / n, j / n))

        faces = []
        for j in range(n):
            for i in range(n):
                a = j * (n + 1) + i
                faces.append((a, a + 1, a + n + 2, a + n + 1))

        name = f"sticker-{key}"
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        uvl = mesh.uv_layers.new(name="UVMap")
        li = 0
        for f in faces:
            for vi in f:
                uvl.data[li].uv = uvs[vi]
                li += 1

        obj = bpy.data.objects.new(name, mesh)
        obj.data.materials.append(mat)
        bpy.context.scene.collection.objects.link(obj)
        obj["is_sticker"] = True
        if hasattr(obj, "visible_shadow"):
            obj.visible_shadow = False   # no contact shadow -> looks glued on
        # the patch is already in world space; keep the object at the origin
        pos = loc + nrm * offset
        stickers[key] = {"obj": obj, "pos": pos, "normal": nrm, "size": size}
        log(f"sticker {key}: center=({pos.x:.3f},{pos.y:.3f},{pos.z:.3f}) size={size:.3f}")
    return stickers


def cluster_center(stickers, side):
    pts = [stickers[f"{side}{i}"]["pos"] for i in (1, 2, 3)]
    return sum(pts, Vector()) / len(pts)


def create_focus_empties(stickers):
    col = bpy.data.collections.get("FocusPoints")
    if not col:
        col = bpy.data.collections.new("FocusPoints")
        bpy.context.scene.collection.children.link(col)
    for name, mode, key, aim, dist, a, b, roll, bokeh, focus_range in STATIONS:
        o = bpy.data.objects.new(name, None)
        o.empty_display_type = 'PLAIN_AXES'
        o.empty_display_size = 0.08
        col.objects.link(o)
        o.location = stickers[key]["pos"]
        o["dofBokeh"] = bokeh
        o["dofFocusRange"] = focus_range
        o["dofEnabled"] = True


def station_pose(stickers, mode, key, aim_key, dist, a, b, roll):
    """macro: orbit the sticker cluster. wide: orbit the head."""
    if mode == "macro":
        if aim_key in stickers:
            p = stickers[aim_key]["pos"]
        else:
            p = cluster_center(stickers, aim_key)
        e = math.radians(a)
        az = math.radians(b)
        d = Vector((math.sin(az) * math.cos(e), -math.cos(az) * math.cos(e), math.sin(e)))
        pos = p + d * dist
        aim = p.copy()
    else:
        az = math.radians(b)
        pos = Vector((math.sin(az) * dist, -math.cos(az) * dist, a))
        aim = FACE_CENTER.copy()
    quat = (aim - pos).to_track_quat('-Z', 'Y')
    if roll:
        quat = quat @ Quaternion((0.0, 0.0, 1.0), math.radians(roll))
    return pos, quat, aim


def unwrap_deg(prev, cur):
    while cur - prev > 180.0:
        cur -= 360.0
    while cur - prev < -180.0:
        cur += 360.0
    return cur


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

    stations = []
    for name, mode, key, aim_key, dist, a, b, roll, bokeh, focus_range in STATIONS:
        pos, quat, aim = station_pose(stickers, mode, key, aim_key, dist, a, b, roll)
        dx, dy = pos.x - HEAD_CENTER.x, pos.y - HEAD_CENTER.y
        az = math.degrees(math.atan2(dx, -dy))
        r = math.hypot(dx, dy)
        if stations:
            az = unwrap_deg(stations[-1]["az"], az)
        stations.append({"az": az, "r": r, "z": pos.z, "aim": aim, "quat": quat, "pos": pos,
                         "key": key, "mode": mode, "roll": roll})
        log(f"{name}: pos=({pos.x:.2f},{pos.y:.2f},{pos.z:.2f}) az={az:.0f} r={r:.2f}")

    def sample(frame):
        if frame >= WORKS_HOLD:
            s = stations[-1]
            k = smootherstep((frame - WORKS_HOLD) / float(TOTAL_FRAMES - WORKS_HOLD))
            base = Vector((HEAD_CENTER.x + math.sin(math.radians(s["az"])) * s["r"],
                           HEAD_CENTER.y - math.cos(math.radians(s["az"])) * s["r"],
                           s["z"]))
            return base + Vector((WORKS_DRIFT * k, 0.0, 0.0)), s["quat"]
        seg = min(int(frame // FRAMES_PER_NODE), NODE_COUNT)
        u = smootherstep((frame - seg * FRAMES_PER_NODE) / float(FRAMES_PER_NODE))
        a0, a1 = stations[seg], stations[seg + 1]
        az = lerp(a0["az"], a1["az"], u)
        r = lerp(a0["r"], a1["r"], u)
        z = lerp(a0["z"], a1["z"], u)
        roll = lerp(a0["roll"], a1["roll"], u)
        aim = a0["aim"].lerp(a1["aim"], u)
        pos = Vector((HEAD_CENTER.x + math.sin(math.radians(az)) * r,
                      HEAD_CENTER.y - math.cos(math.radians(az)) * r,
                      z))
        quat = (aim - pos).to_track_quat('-Z', 'Y')
        if roll:
            quat = quat @ Quaternion((0.0, 0.0, 1.0), math.radians(roll))
        return pos, quat

    prev_q = None
    for f in range(0, TOTAL_FRAMES + 1):
        pos, quat = sample(float(f))
        if prev_q is not None and quat.dot(prev_q) < 0:
            quat.negate()
        prev_q = quat.copy()
        cam.location = pos
        cam.rotation_quaternion = quat
        cam.keyframe_insert(data_path="location", frame=f)
        cam.keyframe_insert(data_path="rotation_quaternion", frame=f)

    act = cam.animation_data.action
    act.name = "CameraAction"
    for fcu in iter_fcurves(act):
        for kp in fcu.keyframe_points:
            kp.interpolation = 'LINEAR'
    log("baked", TOTAL_FRAMES + 1, "frames")

    # report how much of the frame the focus sticker covers
    for name, mode, key, aim_key, dist, a, b, roll, bokeh, focus_range in STATIONS:
        if mode != "macro":
            log(f"frame {name}: wide shot")
            continue
        pos, quat, aim = station_pose(stickers, mode, key, aim_key, dist, a, b, roll)
        cam.location = pos
        cam.rotation_quaternion = quat
        bpy.context.view_layer.update()
        from bpy_extras.object_utils import world_to_camera_view
        xs, ys = [], []
        side = aim_key[0] if aim_key in stickers else aim_key
        for k in (f"{side}1", f"{side}2", f"{side}3"):
            s = stickers[k]
            t, tb = tangent_basis(s["normal"])
            for sx in (-0.5, 0.5):
                for sy in (-0.5, 0.5):
                    q = s["pos"] + t * (sx * s["size"]) + tb * (sy * s["size"])
                    co = world_to_camera_view(scene, cam, q)
                    xs.append(co.x)
                    ys.append(co.y)
        w = max(xs) - min(xs)
        h = max(ys) - min(ys)
        log(f"frame {name}: cluster w={w*100:.0f}% h={h*100:.0f}% area={w*h*100:.0f}%")
    return act


def iter_fcurves(action):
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


def export_glb(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format='GLB',
        use_selection=False,
        use_visible=False,
        export_apply=True,
        export_yup=True,
        export_cameras=True,
        export_animations=True,
        export_animation_mode='ACTIONS',
        export_force_sampling=True,
        export_frame_range=False,
        export_optimize_animation_size=False,
        export_lights=False,
        export_extras=True,
        export_image_format='WEBP',
        export_image_quality=85,
        export_image_add_webp=False,
        export_image_webp_fallback=True,
    )
    log("exported", path, f"{os.path.getsize(path)/1e6:.2f} MB")


def force_mask_alpha(path, material_name="StickerPlaceholder", cutoff=0.5):
    """Blender exports the sticker as alphaMode BLEND; MASK avoids edge halos."""
    import json
    import struct

    with open(path, "rb") as f:
        data = f.read()
    chunks = []
    off = 12
    while off < len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        chunks.append([ctype, data[off + 8:off + 8 + clen]])
        off += 8 + clen
    out = []
    for ctype, payload in chunks:
        if ctype == 0x4E4F534A:  # JSON
            j = json.loads(payload.decode("utf-8"))
            for m in j.get("materials", []):
                if m.get("name") == material_name:
                    m["alphaMode"] = "MASK"
                    m["alphaCutoff"] = cutoff
            raw = json.dumps(j, separators=(",", ":")).encode("utf-8")
            raw += b" " * ((4 - len(raw) % 4) % 4)
            out.append([ctype, raw])
        else:
            out.append([ctype, payload])
    body = b"".join(struct.pack("<II", len(p), t) + p for t, p in out)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)))
        f.write(body)
    log("patched alphaMode=MASK on", material_name)


def main():
    mn, mx = mesh_bbox()
    log("bbox min", tuple(round(v, 3) for v in mn), "max", tuple(round(v, 3) for v in mx))
    cam = clean_old()
    if cam is None:
        data = bpy.data.cameras.new("Camera")
        cam = bpy.data.objects.new("Camera", data)
        bpy.context.scene.collection.objects.link(cam)

    decimate_meshes(DECIMATE_RATIO)
    stickers = create_stickers()
    create_focus_empties(stickers)
    bake_camera(cam, stickers)
    optimize_images()

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    log("saved", BLEND_OUT)
    export_glb(GLB_OUT)
    force_mask_alpha(GLB_OUT)
    log("done")


if __name__ == "__main__":
    main()
