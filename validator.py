import math
from typing import Any, Dict, List


MAX_OBJECTS = 50
MAX_NAME_LENGTH = 64
MAX_POSITION_ABS = 100.0
MIN_DIMENSION = 0.05
MAX_DIMENSION = 20.0
GEOMETRY_TYPES = {"cube", "sphere", "cylinder"}
_SCENE_KEYS = {"version", "objects"}
_OBJECT_KEYS = {"name", "type", "position", "dimensions", "color"}


class SceneValidationError(ValueError):
    """La escena JSON no cumple el esquema o los límites admitidos."""


def validate_scene(scene: Any) -> Dict[str, Any]:
    if not isinstance(scene, dict) or set(scene) != _SCENE_KEYS:
        raise SceneValidationError("La escena debe contener exactamente 'version' y 'objects'.")
    if type(scene["version"]) is not int or scene["version"] != 1:
        raise SceneValidationError("'version' debe ser el entero 1.")

    objects = scene["objects"]
    if not isinstance(objects, list) or not 1 <= len(objects) <= MAX_OBJECTS:
        raise SceneValidationError(
            "'objects' debe incluir entre 1 y {} objetos.".format(MAX_OBJECTS)
        )

    validated: List[Dict[str, Any]] = []
    names = set()
    for index, item in enumerate(objects):
        prefix = "objects[{}]".format(index)
        if not isinstance(item, dict) or set(item) != _OBJECT_KEYS:
            raise SceneValidationError(
                "{} debe contener exactamente name, type, position, dimensions y color.".format(prefix)
            )

        name = item["name"]
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME_LENGTH:
            raise SceneValidationError(
                "{}.name debe ser texto de 1 a {} caracteres.".format(prefix, MAX_NAME_LENGTH)
            )
        name = name.strip()
        if name.casefold() in names:
            raise SceneValidationError("Los nombres de objeto deben ser únicos: {!r}.".format(name))
        names.add(name.casefold())

        geometry = item["type"]
        if not isinstance(geometry, str) or geometry not in GEOMETRY_TYPES:
            raise SceneValidationError(
                "{}.type debe ser uno de: {}.".format(prefix, ", ".join(sorted(GEOMETRY_TYPES)))
            )

        position = _number_vector(item["position"], 3, "{}.position".format(prefix))
        if any(abs(value) > MAX_POSITION_ABS for value in position):
            raise SceneValidationError(
                "{}.position debe estar entre -{} y {}.".format(
                    prefix, MAX_POSITION_ABS, MAX_POSITION_ABS
                )
            )

        dimensions = _number_vector(item["dimensions"], 3, "{}.dimensions".format(prefix))
        if any(not MIN_DIMENSION <= value <= MAX_DIMENSION for value in dimensions):
            raise SceneValidationError(
                "{}.dimensions debe estar entre {} y {}.".format(
                    prefix, MIN_DIMENSION, MAX_DIMENSION
                )
            )

        color = _number_vector(item["color"], 3, "{}.color".format(prefix))
        if any(not 0.0 <= value <= 1.0 for value in color):
            raise SceneValidationError("{}.color debe usar componentes RGB entre 0 y 1.".format(prefix))

        validated.append(
            {
                "name": name,
                "type": geometry,
                "position": position,
                "dimensions": dimensions,
                "color": color,
            }
        )
    return {"version": 1, "objects": validated}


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
