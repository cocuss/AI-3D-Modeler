import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validator import validate_scene


def _add_bevel_modifier(obj, options):
    width = options["width"]
    if width <= 0:
        return
    bevel = obj.modifiers.new(name="Edge Bevel", type="BEVEL")
    bevel.width = width
    bevel.segments = options["segments"]
    bevel.limit_method = "ANGLE"
    bevel.angle_limit = math.radians(30)
    bevel.harden_normals = True
    normals = obj.modifiers.new(name="Weighted Normals", type="WEIGHTED_NORMAL")
    normals.keep_sharp = True


def _add_subdivision_modifier(obj, options):
    modifier = obj.modifiers.new(name="Subdivision", type="SUBSURF")
    modifier.levels = options["levels"]
    modifier.render_levels = options["render_levels"]


def _add_solidify_modifier(obj, options):
    modifier = obj.modifiers.new(name="Solidify", type="SOLIDIFY")
    modifier.thickness = options["thickness"]


def _add_mirror_modifier(obj, options):
    modifier = obj.modifiers.new(name="Mirror", type="MIRROR")
    modifier.use_axis = tuple(axis in options["axes"] for axis in ("X", "Y", "Z"))
    modifier.use_clip = options["use_clip"]


def _add_decimate_modifier(obj, options):
    modifier = obj.modifiers.new(name="Decimate", type="DECIMATE")
    modifier.ratio = options["ratio"]


def _add_array_modifier(obj, options):
    modifier = obj.modifiers.new(name="Array", type="ARRAY")
    modifier.count = options["count"]
    modifier.relative_offset_displace = options["offset"]


_MODIFIER_BUILDERS = {
    "bevel": _add_bevel_modifier,
    "subdivision": _add_subdivision_modifier,
    "solidify": _add_solidify_modifier,
    "mirror": _add_mirror_modifier,
    "decimate": _add_decimate_modifier,
    "array": _add_array_modifier,
}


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
    geometry = item["type"]
    if geometry in (
        "cube",
        "sphere",
        "ellipsoid",
        "ico_sphere",
        "cylinder",
        "cone",
        "torus",
    ):
        _create_primitive(item)
        obj = bpy.context.object
    elif geometry == "mesh":
        obj = _create_mesh(item)
    elif geometry == "curve":
        obj = _create_curve(item)
    else:
        raise ValueError("Tipo de geometría no permitido: {}".format(geometry))

    obj.name = item["name"]
    if geometry in (
        "cube",
        "sphere",
        "ellipsoid",
        "ico_sphere",
        "cylinder",
        "cone",
        "torus",
    ):
        base_dimensions = (
            (2.5, 2.5, 0.5) if geometry == "torus" else (2.0, 2.0, 2.0)
        )
        obj.scale = tuple(
            item["dimensions"][axis] / base_dimensions[axis] for axis in range(3)
        )
    elif "dimensions" in item:
        geometry_data = item["geometry"]
        points = geometry_data.get("vertices", geometry_data.get("points", []))
        extents = [
            max(point[axis] for point in points) - min(point[axis] for point in points)
            for axis in range(3)
        ]
        obj.scale = tuple(
            item["dimensions"][axis] / extents[axis]
            if extents[axis] > 1e-6
            else 1.0
            for axis in range(3)
        )
    obj.location = location
    obj.rotation_euler = item.get("rotation", (0.0, 0.0, 0.0))
    finish = item.get("finish", {})
    material = _create_material(item["name"], item["color"], finish)
    obj.data.materials.clear()
    obj.data.materials.append(material)
    if item.get("smooth", False) and hasattr(obj.data, "polygons"):
        for polygon in obj.data.polygons:
            polygon.use_smooth = True
    modifiers = item.get("modifiers", [])
    if geometry in ("cube", "cylinder") and not any(
        modifier["type"] == "bevel" for modifier in modifiers
    ):
        _MODIFIER_BUILDERS["bevel"](
            obj,
            {
                "width": finish.get("bevel", min(item["dimensions"]) * 0.01),
                "segments": 3,
            },
        )
    for modifier in modifiers:
        _MODIFIER_BUILDERS[modifier["type"]](obj, modifier)


def _create_primitive(item):
    geometry = item["type"]
    location = item["position"]
    if geometry == "cube":
        bpy.ops.mesh.primitive_cube_add(size=2, location=location)
    elif geometry in ("sphere", "ellipsoid"):
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=32, ring_count=16, radius=1, location=location
        )
    elif geometry == "ico_sphere":
        bpy.ops.mesh.primitive_ico_sphere_add(
            subdivisions=2, radius=1, location=location
        )
    elif geometry == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=32, radius=1, depth=2, location=location
        )
    elif geometry == "cone":
        bpy.ops.mesh.primitive_cone_add(
            vertices=32, radius1=1, radius2=0, depth=2, location=location
        )
    elif geometry == "torus":
        bpy.ops.mesh.primitive_torus_add(
            major_segments=48,
            minor_segments=12,
            major_radius=1,
            minor_radius=0.25,
            location=location,
        )


def _create_mesh(item):
    mesh_data = bpy.data.meshes.new("Mesh {}".format(item["name"]))
    if item["geometry"].get("convex_hull"):
        mesh_builder = bmesh.new()
        try:
            for coordinate in item["geometry"]["vertices"]:
                mesh_builder.verts.new(coordinate)
            mesh_builder.verts.ensure_lookup_table()
            bmesh.ops.convex_hull(
                mesh_builder,
                input=list(mesh_builder.verts),
                use_existing_faces=False,
            )
            mesh_builder.normal_update()
            mesh_builder.to_mesh(mesh_data)
        finally:
            mesh_builder.free()
    else:
        mesh_data.from_pydata(
            item["geometry"]["vertices"], [], item["geometry"]["faces"]
        )
    mesh_data.update(calc_edges=True)
    obj = bpy.data.objects.new(item["name"], mesh_data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _create_curve(item):
    specification = item["geometry"]
    curve_data = bpy.data.curves.new("Curve {}".format(item["name"]), type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.resolution_u = 16
    curve_data.bevel_depth = specification["bevel_depth"]
    curve_data.bevel_resolution = specification["bevel_resolution"]
    spline = curve_data.splines.new(specification["spline_type"])
    points = specification["points"]
    if specification["spline_type"] == "BEZIER":
        spline.bezier_points.add(len(points) - 1)
        for bezier_point, coordinate in zip(spline.bezier_points, points):
            bezier_point.co = coordinate
            bezier_point.handle_left_type = "AUTO"
            bezier_point.handle_right_type = "AUTO"
    else:
        spline.points.add(len(points) - 1)
        for curve_point, coordinate in zip(spline.points, points):
            curve_point.co = (*coordinate, 1.0)
    spline.use_cyclic_u = specification["cyclic"]
    obj = bpy.data.objects.new(item["name"], curve_data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _create_material(name, color, finish):
    material_type = finish.get("material", "painted")
    roughness = finish.get("roughness", 0.55)
    metallic = finish.get("metallic", 0.0)
    if material_type in {
        "metal",
        "gold",
        "silver",
        "bronze",
        "copper",
        "brass",
        "iron",
        "steel",
    }:
        metallic = max(metallic, 0.75)
    material = bpy.data.materials.new(name="Material {}".format(name))
    material.diffuse_color = (*color, 1.0)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    shader = nodes.new("ShaderNodeBsdfPrincipled")
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    if material_type in {"glass", "crystal"}:
        shader.inputs["Transmission Weight"].default_value = 0.9
        shader.inputs["IOR"].default_value = 1.45
    if material_type == "fabric":
        shader.inputs["Sheen Weight"].default_value = 0.35
    links.new(shader.outputs["BSDF"], output.inputs["Surface"])

    if material_type in {"wood", "leather", "stone", "marble"}:
        coordinates = nodes.new("ShaderNodeTexCoord")
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 4.0
        noise.inputs["Detail"].default_value = 3.0
        noise.inputs["Roughness"].default_value = 0.65
        links.new(coordinates.outputs["Generated"], noise.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        dark = tuple(component * 0.72 for component in color) + (1.0,)
        light = tuple(min(component * 1.18, 1.0) for component in color) + (1.0,)
        ramp.color_ramp.elements[0].color = dark
        ramp.color_ramp.elements[1].color = light
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], shader.inputs["Base Color"])

        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.12
        bump.inputs["Distance"].default_value = 0.015
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return material


def _configure_camera(scene):
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    corners = []
    for obj in scene.objects:
        if obj.type not in ("MESH", "CURVE"):
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        corners.extend(evaluated.matrix_world @ vertex.co for vertex in mesh.vertices)
        evaluated.to_mesh_clear()
    minimum = Vector(
        tuple(min(point[axis] for point in corners) for axis in range(3))
    )
    maximum = Vector(
        tuple(max(point[axis] for point in corners) for axis in range(3))
    )
    center = (minimum + maximum) / 2
    radius = max((point - center).length for point in corners)
    direction = Vector((1.0, -1.5, 1.1)).normalized()

    camera_data = bpy.data.cameras.new("Preview Camera")
    camera = bpy.data.objects.new("Preview Camera", camera_data)
    scene.collection.objects.link(camera)
    camera_data.lens = 50
    horizontal_fov = 2 * math.atan(camera_data.sensor_width / (2 * camera_data.lens))
    aspect = scene.render.resolution_x / scene.render.resolution_y
    vertical_sensor = camera_data.sensor_width * min(1.0, aspect)
    vertical_fov = 2 * math.atan(vertical_sensor / (2 * camera_data.lens))
    fit_fov = min(horizontal_fov, vertical_fov)
    distance = max(1.0, radius / math.sin(fit_fov / 2) * 1.05)
    camera.location = center + direction * distance
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.clip_start = 0.01
    camera_data.clip_end = distance + radius * 3
    scene.camera = camera

    light_configs = (
        ("Studio Key", Vector((1.0, -1.5, 2.0)), 1.0, 1.4),
        ("Studio Fill", Vector((-1.5, -0.5, 0.8)), 0.45, 1.8),
        ("Studio Rim", Vector((-0.3, 1.5, 1.8)), 0.7, 1.2),
    )
    for name, light_direction, energy_factor, size_factor in light_configs:
        light_data = bpy.data.lights.new(name, type="AREA")
        light = bpy.data.objects.new(name, light_data)
        scene.collection.objects.link(light)
        light.location = center + light_direction.normalized() * distance * 0.65
        light_data.energy = max(20, radius * radius * 120 * energy_factor)
        light_data.shape = "DISK"
        light_data.size = max(0.5, radius * size_factor)
        light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()


def main():
    args = _arguments()
    scene_data = json.loads(Path(args.scene_json).read_text(encoding="utf-8"))
    scene_data = validate_scene(scene_data, allow_subminimum_dimensions=True)

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for item in scene_data["objects"]:
        _create_object(item)

    scene = bpy.context.scene
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    _configure_camera(scene)
    scene.render.engine = (
        "BLENDER_EEVEE_NEXT"
        if bpy.app.version >= (4, 2, 0)
        else "BLENDER_EEVEE"
    )
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(Path(args.preview_output).resolve())
    scene.render.film_transparent = False
    if bpy.app.version >= (4, 0, 0):
        scene.view_settings.view_transform = "AgX"
    if scene.world is not None and scene.world.use_nodes:
        scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (
            0.08,
            0.08,
            0.08,
            1.0,
        )
        scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.08
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(args.blend_output).resolve()))
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
