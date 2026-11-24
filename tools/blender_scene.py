"""Run inside Blender (background is fine):
    blender --background --python blender_scene.py -- <preview_dir>
Builds a scene from export_blender_preview.py's output and saves <preview_dir>/stump_preview.blend.
Each case is its own collection, laid out side by side; the cap material uses alpha (clipped) like the game.
"""
import bpy, json, os, sys

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
folder = os.path.abspath(argv[0] if argv else os.path.join(os.path.dirname(__file__), "..", "blender_preview"))
manifest = json.load(open(os.path.join(folder, "manifest.json")))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

_images = {}
def image(path):
    if path not in _images:
        _images[path] = bpy.data.images.load(path, check_existing=True)
    return _images[path]


def material(name, tex_path, alpha=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.6
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = image(tex_path)
    tex.interpolation = "Linear"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if alpha:
        # the game alpha-tests clothing textures: mimic with a hard 0.5 cut
        math = nt.nodes.new("ShaderNodeMath"); math.operation = "GREATER_THAN"; math.inputs[1].default_value = 0.5
        nt.links.new(tex.outputs["Alpha"], math.inputs[0])
        nt.links.new(math.outputs[0], bsdf.inputs["Alpha"])
        try:
            mat.surface_render_method = "DITHERED"
        except Exception:
            mat.blend_method = "CLIP"
    return mat


def import_obj(path):
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=path, forward_axis="NEGATIVE_Z", up_axis="Y")
    new = [o for o in bpy.data.objects if o not in before]
    return new[0]


SPACING = 1.25
for i, case in enumerate(manifest):
    coll = bpy.data.collections.new(case["name"]); scene.collection.children.link(coll)
    skin = material(case["name"] + " skin", case["skin"])
    cap = material(case["name"] + " wound cap", case["cap"], alpha=True)
    for part, mat in (("body", skin), ("stump", skin), ("cap", cap)):
        obj = import_obj(os.path.join(folder, f"{case['slug']}_{part}.obj"))
        obj.name = f"{case['name']} - {part}"
        for c in list(obj.users_collection): c.objects.unlink(obj)
        coll.objects.link(obj)
        obj.data.materials.clear(); obj.data.materials.append(mat)
        obj.location.x += i * SPACING
        bpy.context.view_layer.objects.active = obj
        for p in obj.data.polygons: p.use_smooth = True

# lights and camera
sun = bpy.data.lights.new("Sun", "SUN"); sun.energy = 3.0
so = bpy.data.objects.new("Sun", sun); scene.collection.objects.link(so); so.rotation_euler = (0.9, 0.2, 0.6)
fill = bpy.data.lights.new("Fill", "AREA"); fill.energy = 300; fill.size = 4
fo = bpy.data.objects.new("Fill", fill); scene.collection.objects.link(fo); fo.location = (2.5, -3, 2); fo.rotation_euler = (1.1, 0, 0.5)
cam = bpy.data.cameras.new("Camera"); co = bpy.data.objects.new("Camera", cam); scene.collection.objects.link(co)
centre_x = (len(manifest) - 1) * SPACING / 2
co.location = (centre_x, -8.5, 0.75); co.rotation_euler = (1.5708, 0, 0); cam.lens = 35
scene.camera = co
scene.world = bpy.data.worlds.new("World"); scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.18, 0.18, 0.2, 1)

# open with textured viewport shading, framed on everything
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.shading.type = "MATERIAL"
                    space.overlay.show_floor = True
                    r3d = space.region_3d
                    if r3d:  # front view, framed on all cases
                        from mathutils import Quaternion
                        r3d.view_location = (centre_x, 0, 0.75)
                        r3d.view_rotation = Quaternion((0.7071, 0.7071, 0, 0))
                        r3d.view_distance = 6.5
                        r3d.view_perspective = "PERSP"

out = os.path.join(folder, "stump_preview.blend")
bpy.ops.wm.save_as_mainfile(filepath=out)
print("saved", out)
