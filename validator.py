import math
import logging
from typing import Any, Dict, List

from geometry_engine import (
    TABLE_MATERIALS,
    generate_lathe_mesh,
    generate_sweep_mesh,
    generate_table,
    validate_table_parameters,
)


MAX_OBJECTS = 50
MAX_NAME_LENGTH = 64
MAX_POSITION_ABS = 100.0
MIN_DIMENSION = 0.05
MAX_DIMENSION = 20.0
GEOMETRY_TYPES = {
    "cube",
    "sphere",
    "ellipsoid",
    "ico_sphere",
    "cylinder",
    "cone",
    "torus",
}
MESH_TYPES = {"mesh", "lathe", "sweep"}
ALL_GEOMETRY_TYPES = GEOMETRY_TYPES | MESH_TYPES | {"curve"}
MAX_MESH_VERTICES = 5000
MAX_MESH_FACES = 8000
MAX_TOTAL_VERTICES = 25000
MAX_ESTIMATED_FACES = 200000
MAX_MODIFIERS = 6
_SCENE_KEYS = {"version", "objects"}
_SCENE_OPTIONAL_KEYS = {"generators"}
_OBJECT_BASE_KEYS = {"name", "type", "position", "color"}
_OBJECT_OPTIONAL_KEYS = {
    "dimensions",
    "geometry",
    "rotation",
    "finish",
    "material",
    "modifiers",
    "smooth",
}
_FINISH_KEYS = {"material", "roughness", "metallic", "bevel", "color"}
logger = logging.getLogger(__name__)


class SceneValidationError(ValueError):
    """La escena JSON no cumple el esquema o los límites admitidos."""


def validate_scene(
    scene: Any, allow_subminimum_dimensions: bool = False
) -> Dict[str, Any]:
    if (
        not isinstance(scene, dict)
        or not _SCENE_KEYS.issubset(scene)
        or set(scene) - _SCENE_KEYS - _SCENE_OPTIONAL_KEYS
    ):
        raise SceneValidationError(
            "La escena debe contener 'version' y 'objects', y solo puede añadir 'generators'."
        )
    if type(scene["version"]) is not int or scene["version"] != 1:
        raise SceneValidationError("'version' debe ser el entero 1.")

    objects = scene["objects"]
    if not isinstance(objects, list):
        raise SceneValidationError("'objects' debe ser una lista.")

    generators = scene.get("generators", [])
    if not isinstance(generators, list):
        raise SceneValidationError("'generators' debe ser una lista.")
    if generators and objects and all(
        isinstance(generator, dict)
        and isinstance(generator.get("type"), str)
        and generator["type"] in GEOMETRY_TYPES
        for generator in generators
    ):
        logger.warning(
            "Se ignoran generadores de primitivas redundantes; se usan los objetos de 'objects'."
        )
        generators = []
    if len(generators) > 1:
        raise SceneValidationError(
            "'generators' admite un único generador especializado; las primitivas van en 'objects'."
        )
    if not objects and not generators:
        raise SceneValidationError("La escena debe incluir objetos o un generador.")
    generated_objects = []
    for index, generator in enumerate(generators):
        prefix = "generators[{}]".format(index)
        if (
            not isinstance(generator, dict)
            or set(generator) != {"type", "parameters"}
            or generator["type"] != "table"
            or not isinstance(generator["parameters"], dict)
        ):
            raise SceneValidationError(
                "{} debe ser un generador de tipo table con parameters.".format(prefix)
            )
        try:
            parameters = validate_table_parameters(generator["parameters"])
            generated_objects.extend(generate_table(parameters))
        except (TypeError, ValueError) as exc:
            raise SceneValidationError(
                "Parámetros no válidos en {}: {}".format(prefix, exc)
            ) from exc

    primitive_object_count = len(objects)
    objects = objects + generated_objects
    if not 1 <= len(objects) <= MAX_OBJECTS:
        raise SceneValidationError(
            "La escena expandida debe incluir entre 1 y {} objetos.".format(MAX_OBJECTS)
        )

    validated: List[Dict[str, Any]] = []
    names = set()
    total_vertices = 0
    estimated_faces = 0
    for index, item in enumerate(objects):
        prefix = "objects[{}]".format(index)
        minimum_dimension = (
            0.01
            if allow_subminimum_dimensions or index >= primitive_object_count
            else MIN_DIMENSION
        )
        normalized = _validate_object(item, prefix, minimum_dimension)
        if normalized["name"].casefold() in names:
            raise SceneValidationError(
                "Los nombres de objeto deben ser únicos: {!r}.".format(normalized["name"])
            )
        names.add(normalized["name"].casefold())
        geometry = normalized.get("geometry", {})
        vertices = geometry.get("vertices", geometry.get("points", []))
        total_vertices += len(vertices)
        estimated_faces += _estimate_faces(normalized)
        if total_vertices > MAX_TOTAL_VERTICES:
            raise SceneValidationError(
                "La escena excede el límite de {} vértices.".format(MAX_TOTAL_VERTICES)
            )
        if estimated_faces > MAX_ESTIMATED_FACES:
            raise SceneValidationError(
                "La escena excede el presupuesto de geometría tras aplicar modificadores."
            )
        validated.append(normalized)
    return {"version": 1, "objects": validated}


def _validate_object(item: Any, prefix: str, minimum_dimension: float) -> Dict[str, Any]:
    if not isinstance(item, dict) or not _OBJECT_BASE_KEYS.issubset(item):
        raise SceneValidationError(
            "{} debe contener name, type, position y color.".format(prefix)
        )
    if set(item) - _OBJECT_BASE_KEYS - _OBJECT_OPTIONAL_KEYS:
        raise SceneValidationError("{} contiene claves de objeto no permitidas.".format(prefix))

    name = item["name"]
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME_LENGTH:
        raise SceneValidationError(
            "{}.name debe ser texto de 1 a {} caracteres.".format(prefix, MAX_NAME_LENGTH)
        )
    name = name.strip()
    geometry_type = item["type"]
    if not isinstance(geometry_type, str) or geometry_type not in ALL_GEOMETRY_TYPES:
        raise SceneValidationError(
            "{}.type debe ser uno de: {}.".format(
                prefix, ", ".join(sorted(ALL_GEOMETRY_TYPES))
            )
        )

    is_primitive = geometry_type in GEOMETRY_TYPES
    if is_primitive and ("dimensions" not in item or "geometry" in item):
        raise SceneValidationError(
            "{}: las primitivas requieren dimensions y no aceptan geometry.".format(prefix)
        )
    if geometry_type == "curve" and set(item) - (
        _OBJECT_BASE_KEYS | {"geometry", "dimensions", "rotation", "finish", "material"}
    ):
        raise SceneValidationError("{}.curve no admite modifiers ni smooth.".format(prefix))

    position = _number_vector(item["position"], 3, "{}.position".format(prefix))
    if any(abs(value) > MAX_POSITION_ABS for value in position):
        raise SceneValidationError(
            "{}.position debe estar entre -{} y {}.".format(
                prefix, MAX_POSITION_ABS, MAX_POSITION_ABS
            )
        )
    color = _number_vector(item["color"], 3, "{}.color".format(prefix))
    if any(not 0.0 <= value <= 1.0 for value in color):
        raise SceneValidationError("{}.color debe usar componentes RGB entre 0 y 1.".format(prefix))

    normalized = {
        "name": name,
        "type": geometry_type,
        "position": position,
        "color": color,
    }
    if "rotation" in item:
        rotation = _number_vector(item["rotation"], 3, "{}.rotation".format(prefix))
        if any(abs(value) > 2 * math.pi for value in rotation):
            raise SceneValidationError("{}.rotation debe expresarse en radianes y estar acotada.".format(prefix))
        normalized["rotation"] = rotation

    dimensions = item.get("dimensions")
    if dimensions is None and is_primitive:
        raise SceneValidationError("{}.dimensions debe ser una lista de tres valores.".format(prefix))
    if dimensions is None and not is_primitive and "geometry" not in item and geometry_type != "curve":
        dimensions = [0.5, 0.5, 0.5]
        logger.warning(
            "%s no incluye dimensions; se usará la escala genérica 0.5 m.", prefix
        )
    if dimensions is not None:
        dimensions = _number_vector(dimensions, 3, "{}.dimensions".format(prefix))
        if any(not minimum_dimension <= value <= MAX_DIMENSION for value in dimensions):
            raise SceneValidationError(
                "{}.dimensions debe estar entre {} y {}.".format(
                    prefix, minimum_dimension, MAX_DIMENSION
                )
            )
        normalized["dimensions"] = dimensions
    if not is_primitive:
        raw_geometry = item.get("geometry")
        if raw_geometry is None:
            raw_geometry = _default_geometry(geometry_type)
            logger.warning(
                "%s no incluye geometry; se construirá una forma procedimental genérica.",
                prefix,
            )
        geometry = _validate_geometry(geometry_type, raw_geometry, prefix)
        normalized["geometry"] = geometry
        if geometry_type in {"lathe", "sweep"}:
            normalized["type"] = "mesh"
        if "dimensions" in normalized and any(
            extent <= 1e-6 for extent in _geometry_extents(normalized)
        ):
            logger.warning(
                "%s.geometry es plana; dimensions solo ajustará los ejes con extensión.",
                prefix,
            )
    if "smooth" in item:
        if not isinstance(item["smooth"], bool):
            raise SceneValidationError("{}.smooth debe ser booleano.".format(prefix))
        normalized["smooth"] = item["smooth"]

    finish = item.get("finish", {})
    if not isinstance(finish, dict):
        raise SceneValidationError("{}.finish debe ser un objeto.".format(prefix))
    if "material" in item and "material" not in finish:
        finish = dict(finish, material=item["material"])
    elif "material" in item and finish.get("material") != item["material"]:
        logger.warning("%s define material dos veces; se conserva finish.material.", prefix)
    if finish:
        finish_dimensions = normalized.get("dimensions", _geometry_dimensions(normalized))
        normalized["finish"] = _validate_finish(finish, finish_dimensions, prefix)

    if "modifiers" in item:
        if normalized["type"] != "mesh":
            raise SceneValidationError("{}.modifiers solo se admiten en mallas.".format(prefix))
        modifier_dimensions = normalized.get(
            "dimensions", _geometry_dimensions(normalized)
        )
        normalized["modifiers"] = _validate_modifiers(
            item["modifiers"], modifier_dimensions, prefix
        )
    return normalized


def _default_geometry(geometry_type: str) -> Dict[str, Any]:
    if geometry_type == "mesh":
        vertices, faces = generate_lathe_mesh(
            [(0.01, -0.5), (0.35, -0.35), (0.5, 0), (0.35, 0.35), (0.01, 0.5)],
            16,
        )
        return {
            "vertices": [list(vertex) for vertex in vertices],
            "faces": [list(face) for face in faces],
        }
    if geometry_type == "lathe":
        return {
            "profile": [
                [0.2, -0.5],
                [0.45, -0.3],
                [0.3, -0.1],
                [0.4, 0.15],
                [0.25, 0.35],
                [0.15, 0.5],
            ],
            "segments": 16,
        }
    if geometry_type == "sweep":
        return {
            "path": [[-0.5, 0, 0], [0, 0.25, 0.2], [0.5, 0, 0]],
            "radii": [0.18],
            "segments": 8,
        }
    if geometry_type == "curve":
        return {
            "points": [[-0.5, 0, 0], [0, 0.2, 0.2], [0.5, 0, 0]],
            "bevel_depth": 0.02,
            "bevel_resolution": 3,
            "cyclic": False,
            "spline_type": "BEZIER",
        }
    raise SceneValidationError("No hay geometría procedimental para {}.".format(geometry_type))


def _validate_geometry(geometry_type: str, geometry: Any, prefix: str) -> Dict[str, Any]:
    if not isinstance(geometry, dict):
        raise SceneValidationError("{}.geometry debe ser un objeto.".format(prefix))
    if geometry_type == "mesh":
        if not {"vertices"}.issubset(geometry) or set(geometry) - {
            "vertices",
            "faces",
            "convex_hull",
        }:
            raise SceneValidationError(
                "{}.geometry de mesh requiere vertices y opcionalmente faces.".format(prefix)
            )
        if geometry.get("convex_hull", False):
            if geometry["convex_hull"] is not True:
                raise SceneValidationError(
                    "{}.geometry.convex_hull debe ser booleano true.".format(prefix)
                )
            return _validate_mesh_data(geometry["vertices"], None, prefix)
        return _validate_mesh_data(
            geometry["vertices"], geometry.get("faces"), prefix
        )
    if geometry_type == "curve":
        allowed = {"points", "bevel_depth", "bevel_resolution", "cyclic", "spline_type"}
        if not {"points", "bevel_depth"}.issubset(geometry) or set(geometry) - allowed:
            raise SceneValidationError(
                "{}.geometry de curve requiere points y bevel_depth.".format(prefix)
            )
        points = _validate_points(geometry["points"], 2, 128, prefix, "curve")
        bevel_depth = _bounded_number(
            geometry["bevel_depth"], 0.001, 2.0, "{}.geometry.bevel_depth".format(prefix)
        )
        bevel_resolution = _bounded_integer(
            geometry.get("bevel_resolution", 3), 0, 8,
            "{}.geometry.bevel_resolution".format(prefix),
        )
        cyclic = geometry.get("cyclic", False)
        if not isinstance(cyclic, bool):
            raise SceneValidationError("{}.geometry.cyclic debe ser booleano.".format(prefix))
        spline_type = geometry.get("spline_type", "BEZIER")
        if not isinstance(spline_type, str) or spline_type not in {"BEZIER", "POLY"}:
            raise SceneValidationError(
                "{}.geometry.spline_type debe ser BEZIER o POLY.".format(prefix)
            )
        return {
            "points": points,
            "bevel_depth": bevel_depth,
            "bevel_resolution": bevel_resolution,
            "cyclic": cyclic,
            "spline_type": spline_type,
        }
    if geometry_type == "lathe":
        if set(geometry) != {"profile", "segments"}:
            raise SceneValidationError(
                "{}.geometry de lathe requiere profile y segments.".format(prefix)
            )
        profile = geometry["profile"]
        if not isinstance(profile, list) or not 3 <= len(profile) <= 64:
            raise SceneValidationError(
                "{}.geometry.profile debe tener entre 3 y 64 puntos.".format(prefix)
            )
        normalized_profile = []
        for index, point in enumerate(profile):
            if not isinstance(point, list) or len(point) != 2:
                raise SceneValidationError(
                    "{}.geometry.profile[{}] requiere [radius, height].".format(prefix, index)
                )
            values = _number_vector(point, 2, "{}.geometry.profile[{}]".format(prefix, index))
            if not 0.01 <= values[0] <= 10 or abs(values[1]) > 10:
                raise SceneValidationError(
                    "{}.geometry.profile radius/height is outside the safe range.".format(prefix)
                )
            normalized_profile.append(values)
        ordered_profile = sorted(normalized_profile, key=lambda point: point[1])
        deduplicated_profile = []
        for point in ordered_profile:
            if not deduplicated_profile or point != deduplicated_profile[-1]:
                deduplicated_profile.append(point)
        if deduplicated_profile != normalized_profile:
            logger.warning(
                "%s.geometry.profile se ordenó por altura y se quitaron puntos duplicados.",
                prefix,
            )
        normalized_profile = deduplicated_profile
        if len(normalized_profile) < 3:
            raise SceneValidationError(
                "{}.geometry.profile debe conservar al menos 3 puntos distintos.".format(prefix)
            )
        segments = _bounded_integer(
            geometry["segments"], 8, 64, "{}.geometry.segments".format(prefix)
        )
        try:
            vertices, faces = generate_lathe_mesh(normalized_profile, segments)
        except ValueError as exc:
            raise SceneValidationError("{}.geometry: {}".format(prefix, exc)) from exc
        return _validate_mesh_data(
            [list(vertex) for vertex in vertices],
            [list(face) for face in faces],
            prefix,
        )
    if geometry_type == "sweep":
        if set(geometry) != {"path", "radii", "segments"}:
            raise SceneValidationError(
                "{}.geometry de sweep requiere path, radii y segments.".format(prefix)
            )
        path = _validate_points(geometry["path"], 2, 64, prefix, "sweep")
        radii = geometry["radii"]
        if isinstance(radii, (int, float)) and not isinstance(radii, bool):
            radii = [radii]
        if not isinstance(radii, list) or not 1 <= len(radii) <= 64:
            raise SceneValidationError(
                "{}.geometry.radii debe ser un radio o una lista de hasta 64 radios.".format(prefix)
            )
        radii = [
            _bounded_number(value, 0.005, 5, "{}.geometry.radii".format(prefix))
            for value in radii
        ]
        if len(radii) == 1:
            radii = radii * len(path)
        elif len(radii) != len(path):
            radii = _interpolate_values(radii, len(path))
        segments = _bounded_integer(
            geometry["segments"], 6, 32, "{}.geometry.segments".format(prefix)
        )
        try:
            vertices, faces = generate_sweep_mesh(path, radii, segments)
        except ValueError as exc:
            raise SceneValidationError("{}.geometry: {}".format(prefix, exc)) from exc
        return _validate_mesh_data(
            [list(vertex) for vertex in vertices],
            [list(face) for face in faces],
            prefix,
        )
    raise SceneValidationError("{}.type no tiene un constructor geométrico.".format(prefix))


def _validate_mesh_data(vertices: Any, faces: Any, prefix: str) -> Dict[str, Any]:
    if not isinstance(vertices, list) or not 3 <= len(vertices) <= MAX_MESH_VERTICES:
        raise SceneValidationError(
            "{}.geometry.vertices debe tener entre 3 y {} puntos.".format(
                prefix, MAX_MESH_VERTICES
            )
        )
    normalized_vertices = []
    for index, vertex in enumerate(vertices):
        values = _number_vector(vertex, 3, "{}.geometry.vertices[{}]".format(prefix, index))
        if any(abs(value) > 20 for value in values):
            raise SceneValidationError(
                "{}.geometry.vertices[{}] excede el límite local de ±20.".format(prefix, index)
            )
        normalized_vertices.append(values)
    fallback_to_hull = not isinstance(faces, list) or not 1 <= len(faces) <= MAX_MESH_FACES
    normalized_faces = []
    if not fallback_to_hull:
        for face in faces:
            if (
                not isinstance(face, list)
                or not 3 <= len(face) <= 128
                or any(
                    isinstance(index, bool)
                    or not isinstance(index, int)
                    or not 0 <= index < len(normalized_vertices)
                    for index in face
                )
                or len(set(face)) != len(face)
            ):
                fallback_to_hull = True
                break
            normalized_faces.append(list(face))
    if fallback_to_hull:
        if len(normalized_vertices) > 4000:
            raise SceneValidationError(
                "{}.geometry supera el límite para reconstruir una envolvente segura.".format(
                    prefix
                )
            )
        logger.warning(
            "%s.geometry.faces ausentes o inválidas; Blender reconstruirá una envolvente convexa.",
            prefix,
        )
        return {
            "vertices": normalized_vertices,
            "faces": [],
            "convex_hull": True,
        }
    return {"vertices": normalized_vertices, "faces": normalized_faces}


def _validate_points(
    points: Any, minimum: int, maximum: int, prefix: str, field: str
) -> List[List[float]]:
    if not isinstance(points, list) or not minimum <= len(points) <= maximum:
        raise SceneValidationError(
            "{}.geometry.{} debe contener entre {} y {} puntos.".format(
                prefix, field, minimum, maximum
            )
        )
    normalized = []
    for index, point in enumerate(points):
        values = _number_vector(point, 3, "{}.geometry.{}[{}]".format(prefix, field, index))
        if any(abs(value) > 10 for value in values):
            raise SceneValidationError(
                "{}.geometry.{}[{}] excede el límite local de ±10.".format(
                    prefix, field, index
                )
            )
        normalized.append(values)
    return normalized


def _validate_modifiers(modifiers: Any, dimensions: List[float], prefix: str) -> List[Dict[str, Any]]:
    if not isinstance(modifiers, list) or len(modifiers) > MAX_MODIFIERS:
        raise SceneValidationError(
            "{}.modifiers debe contener hasta {} operaciones.".format(prefix, MAX_MODIFIERS)
        )
    normalized = []
    for index, modifier in enumerate(modifiers):
        modifier_prefix = "{}.modifiers[{}]".format(prefix, index)
        if not isinstance(modifier, dict) or not isinstance(modifier.get("type"), str):
            raise SceneValidationError("{} debe indicar un type permitido.".format(modifier_prefix))
        kind = modifier["type"]
        if kind == "bevel":
            allowed = {"type", "width", "segments"}
            if set(modifier) - allowed or "width" not in modifier:
                raise SceneValidationError("{}: parámetros bevel no válidos.".format(modifier_prefix))
            width = _bounded_number(
                modifier["width"], 0.0, min(dimensions) / 2, modifier_prefix + ".width"
            )
            normalized.append(
                {
                    "type": kind,
                    "width": width,
                    "segments": _bounded_integer(
                        modifier.get("segments", 3), 1, 8, modifier_prefix + ".segments"
                    ),
                }
            )
        elif kind == "subdivision":
            if set(modifier) - {"type", "levels", "render_levels"} or "levels" not in modifier:
                raise SceneValidationError(
                    "{}: parámetros subdivision no válidos.".format(modifier_prefix)
                )
            levels = _bounded_integer(modifier["levels"], 1, 2, modifier_prefix + ".levels")
            render_levels = _bounded_integer(
                modifier.get("render_levels", levels), 1, 2, modifier_prefix + ".render_levels"
            )
            normalized.append(
                {"type": kind, "levels": levels, "render_levels": render_levels}
            )
        elif kind == "solidify":
            if set(modifier) != {"type", "thickness"}:
                raise SceneValidationError("{}: parámetros solidify no válidos.".format(modifier_prefix))
            normalized.append(
                {
                    "type": kind,
                    "thickness": _bounded_number(
                        modifier["thickness"], 0.001, 2, modifier_prefix + ".thickness"
                    ),
                }
            )
        elif kind == "mirror":
            if set(modifier) - {"type", "axes", "use_clip"} or "axes" not in modifier:
                raise SceneValidationError("{}: parámetros mirror no válidos.".format(modifier_prefix))
            axes = modifier["axes"]
            if (
                not isinstance(axes, list)
                or not axes
                or len(axes) > 3
                or any(axis not in ("X", "Y", "Z") for axis in axes)
                or len(set(axes)) != len(axes)
            ):
                raise SceneValidationError(
                    "{}.axes debe contener ejes únicos X, Y o Z.".format(modifier_prefix)
                )
            use_clip = modifier.get("use_clip", True)
            if not isinstance(use_clip, bool):
                raise SceneValidationError("{}.use_clip debe ser booleano.".format(modifier_prefix))
            normalized.append({"type": kind, "axes": axes, "use_clip": use_clip})
        elif kind == "decimate":
            if set(modifier) != {"type", "ratio"}:
                raise SceneValidationError("{}: parámetros decimate no válidos.".format(modifier_prefix))
            normalized.append(
                {
                    "type": kind,
                    "ratio": _bounded_number(
                        modifier["ratio"], 0.05, 1, modifier_prefix + ".ratio"
                    ),
                }
            )
        elif kind == "array":
            if set(modifier) != {"type", "count", "offset"}:
                raise SceneValidationError("{}: parámetros array no válidos.".format(modifier_prefix))
            offset = _number_vector(modifier["offset"], 3, modifier_prefix + ".offset")
            if any(abs(value) > 10 for value in offset):
                raise SceneValidationError("{}.offset excede ±10.".format(modifier_prefix))
            normalized.append(
                {
                    "type": kind,
                    "count": _bounded_integer(
                        modifier["count"], 2, 20, modifier_prefix + ".count"
                    ),
                    "offset": offset,
                }
            )
        else:
            raise SceneValidationError(
                "{}: modifier {!r} no está permitido.".format(modifier_prefix, kind)
            )
    return normalized


def _estimate_faces(item: Dict[str, Any]) -> int:
    geometry = item.get("geometry", {})
    if "faces" in geometry:
        count = (
            max(1, 2 * len(geometry.get("vertices", [])) - 4)
            if geometry.get("convex_hull")
            else len(geometry["faces"])
        )
    elif item["type"] == "cube":
        count = 6
    elif item["type"] in {"sphere", "ellipsoid"}:
        count = 512
    elif item["type"] in {"cylinder", "cone"}:
        count = 96
    elif item["type"] == "ico_sphere":
        count = 80
    elif item["type"] == "torus":
        count = 576
    elif item["type"] == "curve":
        count = max(1, len(geometry["points"]) * 8)
    else:
        count = 1
    for modifier in item.get("modifiers", []):
        if modifier["type"] == "subdivision":
            count *= 4 ** modifier["levels"]
        elif modifier["type"] == "mirror":
            count *= 2 ** len(modifier["axes"])
        elif modifier["type"] == "array":
            count *= modifier["count"]
    return count


def _geometry_dimensions(item: Dict[str, Any]) -> List[float]:
    return [max(0.01, extent) for extent in _geometry_extents(item)]


def _geometry_extents(item: Dict[str, Any]) -> List[float]:
    geometry = item.get("geometry", {})
    points = geometry.get("vertices", geometry.get("points", []))
    if not points:
        return [0.01, 0.01, 0.01]
    return [
        max(point[axis] for point in points) - min(point[axis] for point in points)
        for axis in range(3)
    ]


def _bounded_number(value: Any, minimum: float, maximum: float, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SceneValidationError("{} debe ser numérico.".format(field))
    normalized = float(value)
    if not math.isfinite(normalized) or not minimum <= normalized <= maximum:
        raise SceneValidationError(
            "{} debe estar entre {} y {}.".format(field, minimum, maximum)
        )
    return normalized


def _bounded_integer(value: Any, minimum: int, maximum: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise SceneValidationError(
            "{} debe ser un entero entre {} y {}.".format(field, minimum, maximum)
        )
    return value


def _interpolate_values(values: List[float], count: int) -> List[float]:
    result = []
    for index in range(count):
        position = index * (len(values) - 1) / (count - 1)
        lower = int(position)
        upper = min(lower + 1, len(values) - 1)
        fraction = position - lower
        result.append(values[lower] * (1 - fraction) + values[upper] * fraction)
    return result


def _number_vector(value: Any, length: int, field: str) -> List[float]:
    if not isinstance(value, list) or len(value) != length:
        raise SceneValidationError("{} debe ser una lista de {} números.".format(field, length))
    result = []
    for component in value:
        if isinstance(component, bool) or not isinstance(component, (int, float)):
            raise SceneValidationError("{} solo puede contener números.".format(field))
        number = float(component)
        if not math.isfinite(number):
            raise SceneValidationError("{} no puede contener NaN ni infinito.".format(field))
        result.append(number)
    return result


def _validate_finish(finish: Any, dimensions: List[float], prefix: str) -> Dict[str, Any]:
    if not isinstance(finish, dict) or set(finish) - _FINISH_KEYS:
        raise SceneValidationError(
            "{}.finish must contain only material, roughness, metallic and bevel.".format(prefix)
        )
    normalized = {
        "material": finish.get("material", "painted"),
        "roughness": finish.get("roughness", 0.55),
        "metallic": finish.get("metallic", 0.0),
        "bevel": finish.get("bevel", 0.005),
    }
    if not isinstance(normalized["material"], str) or normalized["material"] not in TABLE_MATERIALS:
        raise SceneValidationError(
            "{}.finish.material must be one of: {}.".format(
                prefix, ", ".join(sorted(TABLE_MATERIALS))
            )
        )
    if "color" in finish:
        logger.warning(
            "%s.finish.color se ignora; usa el campo color del objeto.", prefix
        )
    for key in ("roughness", "metallic", "bevel"):
        value = normalized[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SceneValidationError("{}.finish.{} debe ser numérico.".format(prefix, key))
        value = float(value)
        maximum = min(dimensions) / 2 if key == "bevel" else 1.0
        minimum = 0.0
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise SceneValidationError(
                "{}.finish.{} debe estar entre {} y {}.".format(
                    prefix, key, minimum, maximum
                )
            )
        normalized[key] = value
    return normalized
