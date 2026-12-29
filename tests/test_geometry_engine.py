import pytest

from geometry_engine import (
    BoundingBox,
    GeometryConstraint,
    GeometryConstraintError,
    align_boxes,
    boxes_intersect,
    boxes_touch,
    generate_lathe_mesh,
    generate_sweep_mesh,
    generate_table,
    place_relative,
    validate_constraints,
)


def test_bounding_box_anchors_alignment_and_relative_placement():
    reference = BoundingBox.from_center_dimensions((0, 0, 1), (2, 2, 2))
    moving = BoundingBox.from_center_dimensions((4, 4, 4), (1, 1, 1))

    assert reference.anchor("top_front_left") == (-1.0, -1.0, 2.0)
    assert align_boxes(moving, reference, "bottom_center", "top_center") == (
        -4.0,
        -4.0,
        -1.5,
    )
    placed = place_relative(moving, reference, "right", gap=0.25)
    assert placed.minimum[0] == pytest.approx(1.25)
    assert placed.center[1:] == pytest.approx((0.0, 1.0))
    assert not boxes_intersect(reference, placed)


def test_face_contact_is_distinct_from_intersection():
    first = BoundingBox.from_center_dimensions((0, 0, 0.5), (1, 1, 1))
    touching = BoundingBox.from_center_dimensions((0, 0, 1.5), (0.5, 0.5, 1))
    overlapping = BoundingBox.from_center_dimensions((0, 0, 1.4), (0.5, 0.5, 1))

    assert boxes_touch(first, touching)
    assert not boxes_intersect(first, touching)
    assert boxes_intersect(first, overlapping)


def test_table_generator_creates_grounded_symmetric_contacting_parts():
    parts = generate_table(
        {
            "length": 1.4,
            "width": 0.8,
            "height": 0.76,
            "top_thickness": 0.04,
            "leg_thickness": 0.06,
            "leg_margin": 0.08,
        }
    )

    assert len(parts) == 5
    boxes = {
        part["name"]: BoundingBox.from_center_dimensions(
            part["position"], part["dimensions"]
        )
        for part in parts
    }
    tabletop = boxes["Tablero"]
    legs = [part["name"] for part in parts[1:]]
    assert min(box.minimum[2] for box in boxes.values()) == pytest.approx(0.0)
    assert max(box.maximum[2] for box in boxes.values()) == pytest.approx(0.76)
    for leg in legs:
        assert boxes_touch(tabletop, boxes[leg])
        assert not boxes_intersect(tabletop, boxes[leg])
        validate_constraints(boxes, [GeometryConstraint("grounded", leg)])
    validate_constraints(
        boxes,
        [
            GeometryConstraint("symmetric", legs[0], legs[1], axis=0),
            GeometryConstraint("symmetric", legs[2], legs[3], axis=0),
            GeometryConstraint("symmetric", legs[0], legs[2], axis=1),
            GeometryConstraint("symmetric", legs[1], legs[3], axis=1),
        ],
    )
    for index, first in enumerate(legs):
        for second in legs[index + 1 :]:
            assert not boxes_intersect(boxes[first], boxes[second])


def test_table_generator_rejects_dimensions_that_cannot_fit_legs():
    with pytest.raises(ValueError, match="do not fit"):
        generate_table(
            {
                "length": 0.3,
                "width": 0.3,
                "height": 0.75,
                "leg_thickness": 0.2,
                "leg_margin": 0.1,
            }
        )


def test_failed_geometric_constraint_is_reported():
    boxes = {
        "first": BoundingBox.from_center_dimensions((0, 0, 0.5), (1, 1, 1)),
        "second": BoundingBox.from_center_dimensions((0, 0, 1.6), (0.5, 0.5, 1)),
    }
    with pytest.raises(GeometryConstraintError, match="contact"):
        validate_constraints(
            boxes, [GeometryConstraint("contact", "first", "second")]
        )


def test_lathe_generates_closed_revolution_mesh():
    vertices, faces = generate_lathe_mesh(
        [(0.2, 0.0), (0.3, 0.1), (0.15, 0.4)], segments=12
    )

    assert len(vertices) == 36
    assert len(faces) == 26
    assert all(len(face) == 4 for face in faces[:-2])
    assert all(max(face) < len(vertices) for face in faces)


def test_sweep_generates_tapered_mesh_along_curved_path():
    vertices, faces = generate_sweep_mesh(
        [(0, 0, 0), (0.2, 0, 0.2), (0.2, 0.2, 0.4)],
        [0.08, 0.05, 0.02],
        segments=8,
    )

    assert len(vertices) == 24
    assert len(faces) == 18
    assert all(len(face) == 4 for face in faces[:-2])
    assert all(max(face) < len(vertices) for face in faces)


def test_sweep_rejects_repeated_path_points():
    with pytest.raises(ValueError, match="must not be repeated"):
        generate_sweep_mesh(
            [(0, 0, 0), (0, 0, 0)], [0.1, 0.1], segments=8
        )
