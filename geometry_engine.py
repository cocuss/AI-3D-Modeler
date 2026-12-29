import math
from dataclasses import dataclass
from numbers import Real
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


Vector3 = Tuple[float, float, float]
DEFAULT_TABLE_PARAMETERS = {
    "top_thickness": 0.04,
    "leg_thickness": 0.06,
    "leg_margin": 0.06,
    "color": [0.36, 0.18, 0.07],
    "material": "wood",
    "roughness": 0.55,
    "metallic": 0.0,
    "bevel": 0.005,
}
MATERIAL_TYPES = {
    "wood",
    "metal",
    "plastic",
    "stone",
    "painted",
    "gold",
    "silver",
    "bronze",
    "copper",
    "brass",
    "iron",
    "steel",
    "glass",
    "ceramic",
    "fabric",
    "leather",
    "crystal",
    "marble",
    "rubber",
}
TABLE_MATERIALS = MATERIAL_TYPES


class GeometryConstraintError(ValueError):
    """A geometric relationship between components is not satisfied."""


def generate_lathe_mesh(
    profile: Sequence[Sequence[float]], segments: int
) -> Tuple[List[Vector3], List[Tuple[int, ...]]]:
    if not 3 <= len(profile) <= 64:
        raise ValueError("A lathe profile must contain between 3 and 64 points.")
    if isinstance(segments, bool) or not isinstance(segments, int) or not 8 <= segments <= 64:
        raise ValueError("Lathe segments must be an integer between 8 and 64.")
    points = []
    for index, point in enumerate(profile):
        if len(point) != 2:
            raise ValueError("Lathe profile points must contain radius and height.")
        radius, height = _vector((point[0], point[1], 0), "lathe profile")[:2]
        if radius <= 0 or abs(height) > 10:
            raise ValueError("Lathe profile radius must be positive and height bounded.")
        if points and height < points[-1][1]:
            raise ValueError("Lathe profile heights must be non-decreasing.")
        if points and (radius, height) == points[-1]:
            raise ValueError("Lathe profile must not repeat identical points.")
        points.append((radius, height))

    vertices = []
    for radius, height in points:
        for segment in range(segments):
            angle = 2 * math.pi * segment / segments
            vertices.append(
                (radius * math.cos(angle), radius * math.sin(angle), height)
            )
    faces = []
    for ring in range(len(points) - 1):
        for segment in range(segments):
            next_segment = (segment + 1) % segments
            lower = ring * segments
            upper = (ring + 1) * segments
            faces.append(
                (
                    lower + segment,
                    lower + next_segment,
                    upper + next_segment,
                    upper + segment,
                )
            )
    faces.append(tuple(reversed(tuple(range(segments)))))
    top = (len(points) - 1) * segments
    faces.append(tuple(top + segment for segment in range(segments)))
    return vertices, faces


def generate_sweep_mesh(
    path: Sequence[Sequence[float]],
    radii: Sequence[float],
    segments: int,
) -> Tuple[List[Vector3], List[Tuple[int, ...]]]:
    if not 2 <= len(path) <= 64:
        raise ValueError("A sweep path must contain between 2 and 64 points.")
    if len(radii) != len(path):
        raise ValueError("A sweep requires one radius per path point.")
    if isinstance(segments, bool) or not isinstance(segments, int) or not 6 <= segments <= 32:
        raise ValueError("Sweep segments must be an integer between 6 and 32.")
    points = [_vector(point, "sweep path") for point in path]
    radius_values = []
    for radius in radii:
        if isinstance(radius, bool) or not isinstance(radius, Real):
            raise ValueError("Sweep radii must be numbers.")
        radius = float(radius)
        if not math.isfinite(radius) or not 0.005 <= radius <= 5:
            raise ValueError("Sweep radii must be between 0.005 and 5.")
        radius_values.append(radius)
    if any(
        math.dist(points[index], points[index + 1]) < 1e-6
        for index in range(len(points) - 1)
    ):
        raise ValueError("Sweep path points must not be repeated.")

    tangents = []
    for index in range(len(points)):
        if index == 0:
            direction = _subtract(points[1], points[0])
        elif index == len(points) - 1:
            direction = _subtract(points[-1], points[-2])
        else:
            direction = _subtract(points[index + 1], points[index - 1])
        tangents.append(_normalize(direction))

    reference = min(
        ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        key=lambda vector: abs(_dot(vector, tangents[0])),
    )
    normal = _normalize(_cross(tangents[0], reference))
    vertices = []
    previous_normal = normal
    for point, radius, tangent in zip(points, radius_values, tangents):
        projected = _subtract(previous_normal, _scale(tangent, _dot(previous_normal, tangent)))
        if math.sqrt(_dot(projected, projected)) < 1e-8:
            alternate = min(
                ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                key=lambda vector: abs(_dot(vector, tangent)),
            )
            projected = _cross(tangent, alternate)
        normal = _normalize(projected)
        binormal = _normalize(_cross(tangent, normal))
        for segment in range(segments):
            angle = 2 * math.pi * segment / segments
            offset = _add(
                _scale(normal, radius * math.cos(angle)),
                _scale(binormal, radius * math.sin(angle)),
            )
            vertices.append(_add(point, offset))
        previous_normal = normal

    faces = []
    for ring in range(len(points) - 1):
        for segment in range(segments):
            next_segment = (segment + 1) % segments
            lower = ring * segments
            upper = (ring + 1) * segments
            faces.append(
                (
                    lower + segment,
                    lower + next_segment,
                    upper + next_segment,
                    upper + segment,
                )
            )
    faces.append(tuple(reversed(tuple(range(segments)))))
    end = (len(points) - 1) * segments
    faces.append(tuple(end + segment for segment in range(segments)))
    return vertices, faces


@dataclass(frozen=True)
class BoundingBox:
    minimum: Vector3
    maximum: Vector3

    def __post_init__(self):
        if len(self.minimum) != 3 or len(self.maximum) != 3:
            raise ValueError("A bounding box requires three-dimensional limits.")
        for low, high in zip(self.minimum, self.maximum):
            if not math.isfinite(low) or not math.isfinite(high) or low > high:
                raise ValueError("Bounding box limits must be finite and ordered.")

    @classmethod
    def from_center_dimensions(cls, center: Sequence[float], dimensions: Sequence[float]):
        if len(center) != 3 or len(dimensions) != 3:
            raise ValueError("Center and dimensions must each have three values.")
        center_values = _vector(center, "center")
        dimension_values = _vector(dimensions, "dimensions")
        if any(value <= 0 for value in dimension_values):
            raise ValueError("Bounding box dimensions must be positive.")
        half = tuple(value / 2 for value in dimension_values)
        return cls(
            tuple(center_values[i] - half[i] for i in range(3)),
            tuple(center_values[i] + half[i] for i in range(3)),
        )

    @property
    def dimensions(self) -> Vector3:
        return tuple(self.maximum[i] - self.minimum[i] for i in range(3))

    @property
    def center(self) -> Vector3:
        return tuple((self.minimum[i] + self.maximum[i]) / 2 for i in range(3))

    def anchor(self, name: str) -> Vector3:
        axes = {"x": "center", "y": "center", "z": "center"}
        aliases = {
            "left": ("x", "minimum"),
            "right": ("x", "maximum"),
            "front": ("y", "minimum"),
            "back": ("y", "maximum"),
            "bottom": ("z", "minimum"),
            "top": ("z", "maximum"),
        }
        tokens = name.split("_")
        if name != "center":
            for token in tokens:
                if token == "center":
                    continue
                if token not in aliases:
                    raise ValueError("Unsupported bounding box anchor: {!r}.".format(name))
                axis, side = aliases[token]
                if axes[axis] != "center":
                    raise ValueError("Anchor {!r} sets an axis more than once.".format(name))
                axes[axis] = side
        limits = {"minimum": self.minimum, "maximum": self.maximum, "center": self.center}
        return tuple(limits[axes[axis]][index] for index, axis in enumerate(("x", "y", "z")))

    def translated(self, offset: Sequence[float]) -> "BoundingBox":
        delta = _vector(offset, "offset")
        return BoundingBox(
            tuple(self.minimum[i] + delta[i] for i in range(3)),
            tuple(self.maximum[i] + delta[i] for i in range(3)),
        )


@dataclass(frozen=True)
class GeometryConstraint:
    kind: str
    first: str
    second: Optional[str] = None
    axis: Optional[int] = None
    value: float = 0.0
    tolerance: float = 1e-6


def align_boxes(
    moving: BoundingBox,
    reference: BoundingBox,
    moving_anchor: str = "center",
    reference_anchor: str = "center",
) -> Vector3:
    """Return the translation that aligns the selected anchors."""
    moving_point = moving.anchor(moving_anchor)
    reference_point = reference.anchor(reference_anchor)
    return tuple(reference_point[i] - moving_point[i] for i in range(3))


def place_relative(
    moving: BoundingBox,
    reference: BoundingBox,
    direction: str,
    gap: float = 0.0,
) -> BoundingBox:
    """Place a box beside another using named faces and an optional gap."""
    if not math.isfinite(gap) or gap < 0:
        raise ValueError("Gap must be a finite non-negative value.")
    anchors = {
        "above": ("bottom_center", "top_center"),
        "below": ("top_center", "bottom_center"),
        "left": ("right", "left"),
        "right": ("left", "right"),
        "front": ("back", "front"),
        "back": ("front", "back"),
    }
    if direction not in anchors:
        raise ValueError("Unsupported relative direction: {!r}.".format(direction))
    moving_anchor, reference_anchor = anchors[direction]
    offset = align_boxes(moving, reference, moving_anchor, reference_anchor)
    axis = {"left": 0, "right": 0, "front": 1, "back": 1, "above": 2, "below": 2}[direction]
    if direction in ("left", "front", "below"):
        offset = tuple(offset[i] - (gap if i == axis else 0) for i in range(3))
    else:
        offset = tuple(offset[i] + (gap if i == axis else 0) for i in range(3))
    return moving.translated(offset)


def boxes_intersect(first: BoundingBox, second: BoundingBox, tolerance: float = 1e-9) -> bool:
    return all(
        min(first.maximum[axis], second.maximum[axis])
        - max(first.minimum[axis], second.minimum[axis])
        > tolerance
        for axis in range(3)
    )


def boxes_touch(first: BoundingBox, second: BoundingBox, tolerance: float = 1e-6) -> bool:
    for axis in range(3):
        face_gap = min(
            abs(first.maximum[axis] - second.minimum[axis]),
            abs(second.maximum[axis] - first.minimum[axis]),
        )
        if face_gap > tolerance:
            continue
        other_axes = [value for value in range(3) if value != axis]
        if all(
            min(first.maximum[other], second.maximum[other])
            - max(first.minimum[other], second.minimum[other])
            > tolerance
            for other in other_axes
        ):
            return True
    return False


def validate_constraints(
    boxes: Mapping[str, BoundingBox], constraints: Iterable[GeometryConstraint]
) -> None:
    for constraint in constraints:
        first = _named_box(boxes, constraint.first)
        second = (
            _named_box(boxes, constraint.second)
            if constraint.second is not None
            else None
        )
        if constraint.tolerance < 0 or not math.isfinite(constraint.tolerance):
            raise ValueError("Constraint tolerance must be finite and non-negative.")
        if constraint.kind == "contact":
            valid = second is not None and boxes_touch(first, second, constraint.tolerance)
        elif constraint.kind == "no_intersection":
            valid = second is not None and not boxes_intersect(
                first, second, constraint.tolerance
            )
        elif constraint.kind == "grounded":
            valid = abs(first.minimum[2] - constraint.value) <= constraint.tolerance
        elif constraint.kind == "symmetric":
            if second is None or constraint.axis not in (0, 1, 2):
                raise ValueError("Symmetry constraints require two boxes and an axis.")
            axis = constraint.axis
            centers_match = abs(
                first.center[axis] + second.center[axis] - 2 * constraint.value
            ) <= constraint.tolerance
            other_axes_match = all(
                abs(first.center[index] - second.center[index]) <= constraint.tolerance
                for index in range(3)
                if index != axis
            )
            dimensions_match = all(
                abs(first.dimensions[index] - second.dimensions[index])
                <= constraint.tolerance
                for index in range(3)
            )
            valid = centers_match and other_axes_match and dimensions_match
        elif constraint.kind == "aligned":
            if second is None or constraint.axis not in (0, 1, 2):
                raise ValueError("Alignment constraints require two boxes and an axis.")
            valid = (
                abs(first.center[constraint.axis] - second.center[constraint.axis])
                <= constraint.tolerance
            )
        else:
            raise ValueError("Unsupported geometric constraint: {!r}.".format(constraint.kind))

        if not valid:
            raise GeometryConstraintError(
                "Geometric constraint {!r} failed for {!r} and {!r}.".format(
                    constraint.kind, constraint.first, constraint.second
                )
            )


def validate_table_parameters(parameters: Mapping[str, object]) -> Dict[str, object]:
    if not isinstance(parameters, Mapping):
        raise ValueError("Table parameters must be an object.")
    required = {"length", "width", "height"}
    if not required.issubset(parameters):
        raise ValueError(
            "Table parameters require length, width and height."
        )
    allowed = {
        "length",
        "width",
        "height",
        "top_thickness",
        "leg_thickness",
        "leg_margin",
        "color",
        "material",
        "roughness",
        "metallic",
        "bevel",
    }
    unknown = set(parameters) - allowed
    if unknown:
        raise ValueError("Unsupported table parameters: {}.".format(", ".join(sorted(unknown))))

    result = dict(DEFAULT_TABLE_PARAMETERS)
    result.update(parameters)
    ranges = {
        "length": (0.3, 5.0),
        "width": (0.3, 3.0),
        "height": (0.3, 2.0),
        "top_thickness": (0.01, 0.2),
        "leg_thickness": (0.02, 0.3),
        "leg_margin": (0.0, 0.5),
        "roughness": (0.0, 1.0),
        "metallic": (0.0, 1.0),
        "bevel": (0.0, 0.05),
    }
    for key, (minimum, maximum) in ranges.items():
        value = result[key]
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError("Table parameter {!r} must be a number in meters.".format(key))
        value = float(value)
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise ValueError(
                "Table parameter {!r} must be between {} and {}.".format(
                    key, minimum, maximum
                )
            )
        result[key] = value
    if result["top_thickness"] >= result["height"]:
        raise ValueError("Table height must exceed the tabletop thickness.")
    if result["height"] - result["top_thickness"] < 0.05:
        raise ValueError("Table legs must be at least 0.05 meters tall.")
    for axis in ("length", "width"):
        if 2 * (result["leg_margin"] + result["leg_thickness"] / 2) >= result[axis]:
            raise ValueError(
                "Leg margins and thickness do not fit within the table {}.".format(axis)
            )
    if result["bevel"] > min(result["top_thickness"], result["leg_thickness"]) / 2:
        raise ValueError("Table bevel must not exceed half the smallest component dimension.")
    color = _vector(result["color"], "color")
    if any(value < 0 or value > 1 for value in color):
        raise ValueError("Table color components must be between 0 and 1.")
    result["color"] = list(color)
    if not isinstance(result["material"], str) or result["material"] not in TABLE_MATERIALS:
        raise ValueError(
            "Table material must be one of: {}.".format(", ".join(sorted(TABLE_MATERIALS)))
        )
    return result


def generate_table(parameters: Mapping[str, object]) -> List[Dict[str, object]]:
    params = validate_table_parameters(parameters)
    length = params["length"]
    width = params["width"]
    height = params["height"]
    top_thickness = params["top_thickness"]
    leg_thickness = params["leg_thickness"]
    leg_height = height - top_thickness
    x_offset = length / 2 - params["leg_margin"] - leg_thickness / 2
    y_offset = width / 2 - params["leg_margin"] - leg_thickness / 2
    finish = {
        "material": params["material"],
        "roughness": params["roughness"],
        "metallic": params["metallic"],
        "bevel": params["bevel"],
    }
    objects = [
        _box_object(
            "Tablero",
            (0.0, 0.0, height - top_thickness / 2),
            (length, width, top_thickness),
            params["color"],
            finish,
        )
    ]
    for name, x_sign, y_sign in (
        ("Pata frontal izquierda", -1, -1),
        ("Pata frontal derecha", 1, -1),
        ("Pata trasera izquierda", -1, 1),
        ("Pata trasera derecha", 1, 1),
    ):
        objects.append(
            _box_object(
                name,
                (x_sign * x_offset, y_sign * y_offset, leg_height / 2),
                (leg_thickness, leg_thickness, leg_height),
                params["color"],
                finish,
            )
        )

    boxes = {
        item["name"]: BoundingBox.from_center_dimensions(
            item["position"], item["dimensions"]
        )
        for item in objects
    }
    tabletop = boxes["Tablero"]
    leg_names = [item["name"] for item in objects[1:]]
    constraints = []
    for leg_name in leg_names:
        constraints.extend(
            (
                GeometryConstraint("contact", leg_name, "Tablero"),
                GeometryConstraint("grounded", leg_name),
            )
        )
    constraints.extend(
        (
            GeometryConstraint("symmetric", leg_names[0], leg_names[1], axis=0),
            GeometryConstraint("symmetric", leg_names[2], leg_names[3], axis=0),
            GeometryConstraint("symmetric", leg_names[0], leg_names[2], axis=1),
            GeometryConstraint("symmetric", leg_names[1], leg_names[3], axis=1),
        )
    )
    for index, first in enumerate(leg_names):
        for second in leg_names[index + 1 :]:
            constraints.append(GeometryConstraint("no_intersection", first, second))
    validate_constraints(boxes, constraints)
    if any(boxes_intersect(tabletop, boxes[name]) for name in leg_names):
        raise GeometryConstraintError("Table legs must touch, not intersect, the tabletop.")
    return objects


def _box_object(
    name: str,
    position: Sequence[float],
    dimensions: Sequence[float],
    color: Sequence[float],
    finish: Mapping[str, object],
) -> Dict[str, object]:
    return {
        "name": name,
        "type": "cube",
        "position": list(position),
        "dimensions": list(dimensions),
        "color": list(color),
        "finish": dict(finish),
    }


def _named_box(boxes: Mapping[str, BoundingBox], name: str) -> BoundingBox:
    try:
        return boxes[name]
    except KeyError as exc:
        raise ValueError("Unknown component in geometric constraint: {!r}.".format(name)) from exc


def _vector(values: Sequence[float], field: str) -> Vector3:
    if len(values) != 3:
        raise ValueError("{} must contain three numbers.".format(field))
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError("{} must contain only numbers.".format(field))
        numeric = float(value)
        if not math.isfinite(numeric):
            raise ValueError("{} must contain only finite numbers.".format(field))
        result.append(numeric)
    return tuple(result)


def _add(first: Sequence[float], second: Sequence[float]) -> Vector3:
    return tuple(first[index] + second[index] for index in range(3))


def _subtract(first: Sequence[float], second: Sequence[float]) -> Vector3:
    return tuple(first[index] - second[index] for index in range(3))


def _scale(vector: Sequence[float], scalar: float) -> Vector3:
    return tuple(component * scalar for component in vector)


def _dot(first: Sequence[float], second: Sequence[float]) -> float:
    return sum(first[index] * second[index] for index in range(3))


def _cross(first: Sequence[float], second: Sequence[float]) -> Vector3:
    return (
        first[1] * second[2] - first[2] * second[1],
        first[2] * second[0] - first[0] * second[2],
        first[0] * second[1] - first[1] * second[0],
    )


def _normalize(vector: Sequence[float]) -> Vector3:
    magnitude = math.sqrt(_dot(vector, vector))
    if magnitude < 1e-12:
        raise ValueError("Geometry contains a zero-length direction.")
    return tuple(component / magnitude for component in vector)
