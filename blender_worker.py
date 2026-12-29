import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validator import validate_scene


def _arguments():
    if "--" not in sys.argv:
        raise ValueError("Faltan argumentos para el trabajador de Blender.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene-json", required=True)
    parser.add_argument("--blend-output", required=True)
    parser.add_argument("--preview-output", required=True)
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])


def _create_object(item):
    location = item["position"]
    dimensions = item["dimensions"]
    geometry = item["type"]
    if geometry == "cube":
        bpy.ops.mesh.primitive_cube_add(size=2, location=location)
    elif geometry == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=32, ring_count=16, radius=1, location=location
        )
    elif geometry == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=32, radius=1, depth=2, location=location
        )
    else:
        raise ValueError("Tipo de geometría no permitido: {}".format(geometry))

    obj = bpy.context.object
    obj.name = item["name"]
    obj.scale = tuple(component / 2 for component in dimensions)
    material = bpy.data.materials.new(name="Material {}".format(item["name"]))
    material.diffuse_color = (*item["color"], 1.0)
    material.use_nodes = True
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
        *item["color"],
        1.0,
    )
    obj.data.materials.append(material)


def _configure_camera(scene):
    minimum = [float("inf")] * 3
    maximum = [float("-inf")] * 3
    for obj in [item for item in scene.objects if item.type == "MESH"]:
        half_dimensions = [dimension / 2 for dimension in obj.dimensions]
        for axis in range(3):
            minimum[axis] = min(minimum[axis], obj.location[axis] - half_dimensions[axis])
            maximum[axis] = max(maximum[axis], obj.location[axis] + half_dimensions[axis])

    center = Vector([(minimum[i] + maximum[i]) / 2 for i in range(3)])
    radius = max((maximum[i] - minimum[i]) / 2 for i in range(3))
    distance = max(6.0, radius * 3.5)
    direction = Vector((1.0, -1.5, 1.1)).normalized()

    camera_data = bpy.data.cameras.new("Preview Camera")
    camera = bpy.data.objects.new("Preview Camera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = center + direction * distance
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.lens = 50
    camera_data.clip_end = max(1000, distance * 10)
    scene.camera = camera

    light_data = bpy.data.lights.new("Preview Light", type="AREA")
    light = bpy.data.objects.new("Preview Light", light_data)
    scene.collection.objects.link(light)
    light.location = center + Vector((distance * 0.4, -distance * 0.5, distance))
    light_data.energy = 1800
    light_data.shape = "DISK"
    light_data.size = max(4.0, radius * 2)
    light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()


def main():
    args = _arguments()
    scene_data = json.loads(Path(args.scene_json).read_text(encoding="utf-8"))
    scene_data = validate_scene(scene_data)

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for item in scene_data["objects"]:
        _create_object(item)

    scene = bpy.context.scene
    _configure_camera(scene)
    scene.render.engine = (
        "BLENDER_EEVEE_NEXT"
        if bpy.app.version >= (4, 2, 0)
        else "BLENDER_EEVEE"
    )
    scene.render.resolution_x = 900
    scene.render.resolution_y = 900
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(Path(args.preview_output).resolve())
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "Medium High Contrast"
    scene.camera.data.lens = 50
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(args.blend_output).resolve()))
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
