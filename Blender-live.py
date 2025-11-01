bl_info = {
    "name": "Blender-Live",
    "author": "by Vincent Ilagan",
    "version": (1, 3, 6),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar > Blender-Live",
    "description": "Live phone/web camera feed (4K) with chroma key, gyro, focal presets, auto camera projection. First-click safe. Blender 4/5 group-interface compatible.",
    "category": "3D View",
}

import bpy, os, ssl, urllib.request, json, math, tempfile
from bpy.props import StringProperty, IntProperty, BoolProperty, FloatProperty, FloatVectorProperty

# ---------- runtime state ----------
_SSL = ssl.create_default_context()
_SSL.check_hostname = False
_SSL.verify_mode = ssl.CERT_NONE

_STATE = {
    "live_running": False,
    "gyro_running": False,
    "img_name": "BlenderLive_Image",
    "mat_name": "BlenderLive_Material",
    "last_err": "",
}

# ---------- net/image helpers ----------
def _fetch_bytes(url: str, timeout=2, skip_verify=True) -> bytes:
    ctx = _SSL if skip_verify else None
    req = urllib.request.Request(url, headers={
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "User-Agent": "Blender-Live/1.3.6"
    })
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as r:
        return r.read()

def _ensure_image():
    img = bpy.data.images.get(_STATE["img_name"])
    if not img:
        img = bpy.data.images.new(_STATE["img_name"], 640, 360, alpha=False)
    return img

def ensure_active_camera():
    sc = bpy.context.scene
    if sc.camera and sc.camera.type == 'CAMERA':
        return sc.camera
    bpy.ops.object.camera_add(location=(0, -6, 3), rotation=(math.radians(75), 0, 0))
    cam = bpy.context.active_object
    sc.camera = cam
    return cam

# ---------- group-interface utils (4/5 safe, 3.x fallback) ----------
def _add_group_socket(ng, name, socket_type, in_out):
    """
    Prefer Blender 4.0+/5.x: ng.interface.new_socket(...)
    Fallback for 3.x: ng.inputs/outputs.new(...)
    """
    # Try new API first
    try:
        iface = getattr(ng, "interface")
        return iface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
    except Exception:
        # Old API (≤3.x)
        if in_out == 'INPUT':
            if hasattr(ng, "inputs"):
                return ng.inputs.new(socket_type, name)
        else:
            if hasattr(ng, "outputs"):
                return ng.outputs.new(socket_type, name)
        # If we reach here on 4/5, never attempt old attributes
        raise

def _find_sock(node, name, is_output=True):
    lst = node.outputs if is_output else node.inputs
    for s in lst:
        if s.name == name:
            return s
    return lst[0] if lst else None

# ---------- chroma key group ----------
def ensure_chroma_key_group():
    name = "BL_ChromaKeyGroup"
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng

    ng = bpy.data.node_groups.new(name, 'ShaderNodeTree')

    # define the interface (names must match Group I/O sockets)
    _add_group_socket(ng, "Image",        "NodeSocketColor",  'INPUT')
    _add_group_socket(ng, "Key Color",    "NodeSocketColor",  'INPUT')
    _add_group_socket(ng, "Threshold",    "NodeSocketFloat",  'INPUT')
    _add_group_socket(ng, "Smooth",       "NodeSocketFloat",  'INPUT')
    _add_group_socket(ng, "Spill Reduce", "NodeSocketFloat",  'INPUT')
    _add_group_socket(ng, "Shader",       "NodeSocketShader", 'OUTPUT')

    n_in  = ng.nodes.new('NodeGroupInput');  n_in.location  = (-650, 0)
    n_out = ng.nodes.new('NodeGroupOutput'); n_out.location = ( 520, 0)

    dist  = ng.nodes.new('ShaderNodeVectorMath'); dist.operation='DISTANCE'; dist.location=(-420, 0)
    mapr  = ng.nodes.new('ShaderNodeMapRange');   mapr.clamp=True;           mapr.location=(-180, 0)
    invt  = ng.nodes.new('ShaderNodeInvert');     invt.location=(  40, 0)
    transp= ng.nodes.new('ShaderNodeBsdfTransparent'); transp.location=(240, 110)
    emis  = ng.nodes.new('ShaderNodeEmission');   emis.location=(240, -35)
    mixs  = ng.nodes.new('ShaderNodeMixShader');  mixs.location=(460, 45)

    # links by name (GroupInput sockets follow the interface names)
    ng.links.new(_find_sock(n_in, "Image", True),     dist.inputs[0])
    ng.links.new(_find_sock(n_in, "Key Color", True), dist.inputs[1])
    ng.links.new(dist.outputs[0],                     mapr.inputs[0])
    ng.links.new(mapr.outputs[0],                     invt.inputs["Color"])
    ng.links.new(invt.outputs["Color"],               mixs.inputs["Fac"])
    ng.links.new(transp.outputs[0],                   mixs.inputs[1])
    ng.links.new(emis.outputs[0],                     mixs.inputs[2])
    ng.links.new(mixs.outputs[0],                     _find_sock(n_out, "Shader", False))
    return ng

def ensure_material_with_key(image, key_color=(0,1,0,1), thr=0.25, smooth=0.05, spill=0.5):
    ng = ensure_chroma_key_group()
    mat = bpy.data.materials.get(_STATE["mat_name"]) or bpy.data.materials.new(_STATE["mat_name"])
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location=(430,0)
    grp = nt.nodes.new('ShaderNodeGroup'); grp.node_tree = ng;  grp.location=(120,0)
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.location=(-260,0); tex.image = image

    # defaults (guard names)
    if "Key Color" in grp.inputs:    grp.inputs["Key Color"].default_value = key_color
    if "Threshold" in grp.inputs:    grp.inputs["Threshold"].default_value = thr
    if "Smooth" in grp.inputs:       grp.inputs["Smooth"].default_value = smooth
    if "Spill Reduce" in grp.inputs: grp.inputs["Spill Reduce"].default_value = spill

    co = tex.outputs.get("Color") or (tex.outputs[0] if tex.outputs else None)
    gi = grp.inputs.get("Image")   or (grp.inputs[0] if grp.inputs else None)
    so = grp.outputs.get("Shader") or (grp.outputs[0] if grp.outputs else None)
    si = out.inputs.get("Surface") or (out.inputs[0] if out.inputs else None)
    if co and gi: nt.links.new(co, gi)
    if so and si: nt.links.new(so, si)

    return mat

def ensure_plane_with(mat):
    bpy.ops.mesh.primitive_plane_add(size=2, location=(0,0,0))
    plane = bpy.context.active_object
    plane.data.materials.clear()
    plane.data.materials.append(mat)
    return plane

# ---------- live feed ----------
def _update_image_from_jpeg(img, data: bytes):
    path = os.path.join(tempfile.gettempdir(), "bl_live.jpg")
    with open(path, "wb") as f: f.write(data)
    new = bpy.data.images.load(path, check_existing=False)
    try:
        if (img.size[0], img.size[1]) != (new.size[0], new.size[1]):
            img.scale(new.size[0], new.size[1])
        img.pixels = new.pixels[:]
        img.update()
    finally:
        bpy.data.images.remove(new)

def _live_timer():
    if not _STATE["live_running"]:
        return None
    sc = bpy.context.scene
    url = sc.blive_snapshot_url.strip()
    if not url:
        _STATE["last_err"] = "No Snapshot URL."
        return 1.0
    try:
        data = _fetch_bytes(url, timeout=sc.blive_timeout, skip_verify=sc.blive_skip_verify)
        img = _ensure_image()
        _update_image_from_jpeg(img, data)
        _STATE["last_err"] = ""
    except Exception as e:
        _STATE["last_err"] = f"{type(e).__name__}: {e}"
    return max(0.01, 1.0 / max(1, sc.blive_fps))

# ---------- gyro ----------
_RAD = math.pi/180.0
_OFF = {"alpha":0.0,"beta":0.0,"gamma":0.0}

def _get_pose(url, timeout, skip_verify):
    try:
        data = _fetch_bytes(url, timeout=timeout, skip_verify=skip_verify)
        return json.loads(data.decode())
    except Exception:
        return None

def _apply_pose(cam, pose, smooth):
    a,b,g = [(pose.get(k,0)-_OFF[k])*_RAD for k in ("alpha","beta","gamma")]
    cx,cy,cz = cam.rotation_euler
    cam.rotation_euler[0] = cx + (b - cx) * smooth
    cam.rotation_euler[1] = cy + (g - cy) * smooth
    cam.rotation_euler[2] = cz + (-a - cz) * smooth

def _gyro_timer():
    if not _STATE["gyro_running"]:
        return None
    sc = bpy.context.scene
    cam = sc.camera
    if cam:
        pose = _get_pose(sc.blive_pose_url, sc.blive_timeout, sc.blive_skip_verify)
        if pose:
            _apply_pose(cam, pose, sc.blive_gyro_smooth)
    return max(0.01, 1.0 / max(10, sc.blive_gyro_hz))

# ---------- operators ----------
class BLIVE_OT_start(bpy.types.Operator):
    bl_idname = "blive.start"
    bl_label  = "Start Live"
    def execute(self, ctx):
        if _STATE["live_running"]:
            return {'FINISHED'}

        cam = ensure_active_camera()

        img = _ensure_image()
        mat = ensure_material_with_key(
            img,
            key_color=ctx.scene.blive_key_color,
            thr=ctx.scene.blive_key_thresh,
            smooth=ctx.scene.blive_key_smooth,
            spill=ctx.scene.blive_spill_reduce
        )

        plane = ensure_plane_with(mat)
        if cam:
            plane.parent = cam
            plane.matrix_parent_inverse = cam.matrix_world.inverted()
            plane.location = (0, 0, -1.0)

            sc = ctx.scene
            aspect = sc.render.resolution_x / sc.render.resolution_y
            fov = cam.data.angle_y if cam.data.type == 'PERSP' else math.radians(50)
            h = 2 * math.tan(fov/2) * abs(plane.location.z)
            w = h * aspect
            plane.scale = (w/2, h/2, 1)

        bpy.context.view_layer.update()

        # Ensure viewport shows textures
        for area in bpy.context.window.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.shading.type = 'MATERIAL'
                break

        _STATE["live_running"] = True
        bpy.app.timers.register(_live_timer, first_interval=0.1)
        self.report({'INFO'}, "Blender-Live started.")
        return {'FINISHED'}

class BLIVE_OT_stop(bpy.types.Operator):
    bl_idname="blive.stop"; bl_label="Stop Live"
    def execute(self,ctx):
        _STATE["live_running"]=False
        self.report({'INFO'},"Blender-Live stopped.")
        return {'FINISHED'}

class BLIVE_OT_gyro_start(bpy.types.Operator):
    bl_idname="blive.gyro_start"; bl_label="Start Tracking"
    def execute(self,ctx):
        if _STATE["gyro_running"]: return {'FINISHED'}
        _STATE["gyro_running"]=True
        bpy.app.timers.register(_gyro_timer, first_interval=0.05)
        self.report({'INFO'},"Gyro tracking started.")
        return {'FINISHED'}

class BLIVE_OT_gyro_stop(bpy.types.Operator):
    bl_idname="blive.gyro_stop"; bl_label="Stop Tracking"
    def execute(self,ctx):
        _STATE["gyro_running"]=False
        self.report({'INFO'},"Gyro tracking stopped.")
        return {'FINISHED'}

class BLIVE_OT_gyro_zero(bpy.types.Operator):
    bl_idname="blive.gyro_zero"; bl_label="Calibrate (Zero)"
    def execute(self,ctx):
        pose = _get_pose(ctx.scene.blive_pose_url, ctx.scene.blive_timeout, ctx.scene.blive_skip_verify)
        if pose:
            for k in ("alpha","beta","gamma"): _OFF[k] = pose[k]
            self.report({'INFO'}, "Calibration set.")
        else:
            self.report({'WARNING'}, "No pose data.")
        return {'FINISHED'}

class BLIVE_OT_focal(bpy.types.Operator):
    bl_idname="blive.focal"; bl_label="Set Focal"
    mode:StringProperty()
    def execute(self,ctx):
        cam = ctx.scene.camera
        if not cam:
            self.report({'WARNING'}, "No camera.")
            return {'CANCELLED'}
        cam.data.lens = {"W":13, "N":26, "T":52}[self.mode]
        self.report({'INFO'}, f"Lens set: {self.mode}")
        return {'FINISHED'}

# ---------- UI ----------
class BLIVE_PT_panel(bpy.types.Panel):
    bl_label="Blender-Live"
    bl_idname="BLIVE_PT_panel"
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category="Blender-Live"
    def draw(self,ctx):
        sc = ctx.scene; l = self.layout
        b = l.box(); b.label(text="Live Feed", icon="CAMERA_DATA")
        b.prop(sc, "blive_snapshot_url")
        r = b.row(align=True); r.prop(sc, "blive_fps"); r.prop(sc, "blive_timeout")
        b.prop(sc, "blive_skip_verify"); b.prop(sc, "blive_create_plane")
        b.label(text="Chroma Key"); b.prop(sc, "blive_key_color")
        rk = b.row(align=True); rk.prop(sc, "blive_key_thresh"); rk.prop(sc, "blive_key_smooth")
        b.prop(sc, "blive_spill_reduce")
        r2 = b.row(align=True); r2.operator("blive.start", icon="PLAY"); r2.operator("blive.stop", icon="PAUSE")

        g = l.box(); g.label(text="Gyro → Camera", icon="ORIENTATION_GIMBAL")
        g.prop(sc, "blive_pose_url"); rg = g.row(align=True); rg.prop(sc, "blive_gyro_hz"); rg.prop(sc, "blive_gyro_smooth")
        rg2 = g.row(align=True); rg2.operator("blive.gyro_start", icon="PLAY"); rg2.operator("blive.gyro_stop", icon="PAUSE")
        g.operator("blive.gyro_zero", icon="ORIENTATION_CURSOR")

        f = l.box(); f.label(text="Focal Match")
        rf = f.row(align=True)
        for txt, mode in [("0.5×","W"), ("1×","N"), ("2×","T")]:
            op = rf.operator("blive.focal", text=txt); op.mode = mode

        if _STATE["last_err"]:
            e = l.box(); e.label(text="Last Error:", icon="ERROR"); e.label(text=_STATE["last_err"])

# ---------- registration ----------
classes = (
    BLIVE_OT_start, BLIVE_OT_stop,
    BLIVE_OT_gyro_start, BLIVE_OT_gyro_stop, BLIVE_OT_gyro_zero,
    BLIVE_OT_focal, BLIVE_PT_panel
)

def register():
    for c in classes: bpy.utils.register_class(c)
    s = bpy.types.Scene
    s.blive_snapshot_url = StringProperty(default="https://localhost:8000/snapshot.jpg", name="Snapshot URL")
    s.blive_fps         = IntProperty(default=12, min=1, max=60, name="FPS")
    s.blive_timeout     = IntProperty(default=2,  min=1, max=10, name="Timeout")
    s.blive_skip_verify = BoolProperty(default=True,  name="blive_skip_verify")
    s.blive_create_plane= BoolProperty(default=True,  name="blive_create_plane")
    s.blive_key_color   = FloatVectorProperty(name="Key Color", subtype='COLOR', size=4, default=(0,1,0,1))
    s.blive_key_thresh  = FloatProperty(default=0.25, min=0, max=1, name="Threshold")
    s.blive_key_smooth  = FloatProperty(default=0.05,  min=0, max=1, name="Smooth")
    s.blive_spill_reduce= FloatProperty(default=0.5,   min=0, max=1, name="Spill Reduce")
    s.blive_pose_url    = StringProperty(default="https://localhost:8000/pose.json", name="Pose URL")
    s.blive_gyro_hz     = IntProperty(default=30, min=10, max=60, name="Hz")
    s.blive_gyro_smooth = FloatProperty(default=0.25, min=0, max=1, name="Smoothing")

def unregister():
    for c in reversed(classes): bpy.utils.unregister_class(c)
    s = bpy.types.Scene
    for n in ["blive_snapshot_url","blive_fps","blive_timeout","blive_skip_verify","blive_create_plane",
              "blive_key_color","blive_key_thresh","blive_key_smooth","blive_spill_reduce",
              "blive_pose_url","blive_gyro_hz","blive_gyro_smooth"]:
        if hasattr(s, n): delattr(s, n)

if __name__ == "__main__":
    register()
