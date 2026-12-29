import copy

import pytest

from validator import SceneValidationError, validate_scene


VALID_SCENE = {
    "version": 1,
    "objects": [
        {
            "name": "Torso",
            "type": "cube",
            "position": [0, 0, 1],
            "dimensions": [1.2, 0.6, 1.5],
            "color": [0.1, 0.3, 0.9],
        }
    ],
}


def test_validate_scene_normalizes_numeric_values():
    validated = validate_scene(VALID_SCENE)

    assert validated["objects"][0]["position"] == [0.0, 0.0, 1.0]
    assert validated["objects"][0]["color"] == [0.1, 0.3, 0.9]


def test_validate_scene_expands_parametric_table_into_five_parts():
    validated = validate_scene(
        {
            "version": 1,
            "objects": [],
            "generators": [
                {
                    "type": "table",
                    "parameters": {
                        "length": 1.2,
                        "width": 0.7,
                        "height": 0.75,
                        "color": [0.4, 0.2, 0.1],
                        "material": "wood",
                    },
                }
            ],
        }
    )

    assert len(validated["objects"]) == 5
    assert validated["objects"][0]["name"] == "Tablero"
    assert validated["objects"][0]["dimensions"] == [1.2, 0.7, 0.04]
    assert validated["objects"][1]["position"][0] < 0
    assert validated["objects"][2]["position"][0] > 0
    assert validated["objects"][1]["finish"]["material"] == "wood"


def test_validate_scene_rejects_unknown_generator_types():
    with pytest.raises(SceneValidationError, match="generador"):
        validate_scene(
            {
                "version": 1,
                "objects": [],
                "generators": [{"type": "chair", "parameters": {}}],
            }
        )


def test_legacy_primitives_keep_their_minimum_dimension_limit():
    scene = copy.deepcopy(VALID_SCENE)
    scene["objects"][0]["dimensions"][0] = 0.04

    with pytest.raises(SceneValidationError, match="entre 0.05"):
        validate_scene(scene)


def test_primitive_objects_take_precedence_over_redundant_primitive_generators(caplog):
    scene = copy.deepcopy(VALID_SCENE)
    scene["objects"][0]["material"] = "wood"
    scene["objects"][0]["finish"] = {
        "roughness": 0.5,
        "metallic": 0.0,
        "bevel": 0.01,
        "color": [0.7, 0.6, 0.5],
    }
    scene["generators"] = [
        {"type": "cylinder", "parameters": {"radius": 0.15}},
        {"type": "sphere", "parameters": {"radius": 0.1}},
    ]

    validated = validate_scene(scene)

    assert len(validated["objects"]) == 1
    assert validated["objects"][0]["color"] == [0.1, 0.3, 0.9]
    assert validated["objects"][0]["finish"]["material"] == "wood"
    assert "generadores de primitivas redundantes" in caplog.text
    assert "finish.color se ignora" in caplog.text


def test_validate_scene_expands_lathe_and_sweep_into_editable_meshes():
    validated = validate_scene(
        {
            "version": 1,
            "objects": [
                {
                    "name": "Cuerpo",
                    "type": "lathe",
                    "position": [0, 0, 0],
                    "color": [0.5, 0.3, 0.1],
                    "geometry": {
                        "profile": [[0.1, 0], [0.2, 0.1], [0.12, 0.3]],
                        "segments": 12,
                    },
                    "smooth": True,
                    "modifiers": [{"type": "subdivision", "levels": 1}],
                },
                {
                    "name": "Asa",
                    "type": "sweep",
                    "position": [0, 0, 0],
                    "color": [0.5, 0.3, 0.1],
                    "geometry": {
                        "path": [[0, 0, 0], [0.2, 0, 0.1], [0.2, 0.2, 0.2]],
                        "radii": [0.04, 0.03, 0.02],
                        "segments": 8,
                    },
                },
            ],
        }
    )

    body, handle = validated["objects"]
    assert body["type"] == "mesh"
    assert len(body["geometry"]["vertices"]) == 36
    assert body["modifiers"] == [
        {"type": "subdivision", "levels": 1, "render_levels": 1}
    ]
    assert handle["type"] == "mesh"
    assert len(handle["geometry"]["vertices"]) == 24


def test_sweep_accepts_single_or_sparse_radii_and_interpolates_them():
    base = {
        "version": 1,
        "objects": [
            {
                "name": "Cola",
                "type": "sweep",
                "position": [0, 0, 0],
                "color": [0.4, 0.2, 0.1],
                "geometry": {
                    "path": [[0, 0, 0], [0.1, 0, 0.1], [0.2, 0, 0.2]],
                    "radii": [0.1, 0.03],
                    "segments": 8,
                },
            }
        ],
    }

    validated = validate_scene(base)

    assert len(validated["objects"][0]["geometry"]["vertices"]) == 24


def test_missing_parametric_geometry_uses_logged_bounded_form_fallback(caplog):
    validated = validate_scene(
        {
            "version": 1,
            "objects": [
                {
                    "name": "Cuerpo",
                    "type": "lathe",
                    "position": [0, 0, 0],
                    "dimensions": [0.4, 0.4, 0.8],
                    "color": [0.5, 0.3, 0.1],
                },
                {
                    "name": "Asa",
                    "type": "sweep",
                    "position": [0, 0, 0],
                    "dimensions": [0.3, 0.2, 0.2],
                    "color": [0.5, 0.3, 0.1],
                },
            ],
        }
    )

    assert [item["type"] for item in validated["objects"]] == ["mesh", "mesh"]
    assert all(item["dimensions"] for item in validated["objects"])
    assert "forma procedimental genérica" in caplog.text


def test_custom_mesh_dimensions_are_retained_for_blender_scaling():
    validated = validate_scene(
        {
            "version": 1,
            "objects": [
                {
                    "name": "Pieza",
                    "type": "mesh",
                    "position": [0, 0, 0],
                    "dimensions": [2, 2, 2],
                    "color": [0.4, 0.2, 0.1],
                    "geometry": {
                        "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
                        "faces": [[0, 1, 3], [1, 2, 3], [2, 0, 3], [0, 2, 1]],
                    },
                }
            ],
        }
    )

    assert validated["objects"][0]["dimensions"] == [2.0, 2.0, 2.0]


def test_validator_accepts_extended_modeling_primitives():
    objects = []
    for geometry_type in ("ellipsoid", "ico_sphere", "cone", "torus"):
        objects.append(
            {
                "name": geometry_type,
                "type": geometry_type,
                "position": [0, 0, 0.5],
                "dimensions": [0.5, 0.5, 1],
                "color": [0.4, 0.2, 0.1],
            }
        )

    validated = validate_scene({"version": 1, "objects": objects})

    assert [item["type"] for item in validated["objects"]] == [
        "ellipsoid",
        "ico_sphere",
        "cone",
        "torus",
    ]


def test_invalid_mesh_faces_fall_back_to_bounded_convex_hull_and_modifiers_stay_whitelisted(caplog):
    base = {
        "version": 1,
        "objects": [
            {
                "name": "Malla",
                "type": "mesh",
                "position": [0, 0, 0],
                "color": [0.5, 0.3, 0.1],
                "geometry": {
                    "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
                    "faces": [[0, 1, 3]],
                },
            }
        ],
    }
    validated = validate_scene(base)
    assert validated["objects"][0]["geometry"]["convex_hull"] is True
    assert "envolvente convexa" in caplog.text

    base["objects"][0]["geometry"]["faces"] = [[0, 1, 2]]
    base["objects"][0]["modifiers"] = [{"type": "python", "code": "arbitrary"}]
    with pytest.raises(SceneValidationError, match="no está permitido"):
        validate_scene(base)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda scene: scene.update({"extra": True}),
        lambda scene: scene.update({"version": True}),
        lambda scene: scene["objects"][0].update({"type": "pyramid"}),
        lambda scene: scene["objects"][0].update({"position": [0, float("inf"), 0]}),
        lambda scene: scene["objects"][0].update({"dimensions": [1, 0, 1]}),
        lambda scene: scene["objects"][0].update({"color": [0, 0, 1.1]}),
        lambda scene: scene["objects"][0].update({"position": [False, 0, 0]}),
    ],
)
def test_rejects_invalid_scene_data(mutate):
    scene = copy.deepcopy(VALID_SCENE)
    mutate(scene)

    with pytest.raises(SceneValidationError):
        validate_scene(scene)


def test_rejects_duplicate_names_case_insensitively():
    scene = copy.deepcopy(VALID_SCENE)
    duplicate = copy.deepcopy(scene["objects"][0])
    duplicate["name"] = "torso"
    scene["objects"].append(duplicate)

    with pytest.raises(SceneValidationError, match="únicos"):
        validate_scene(scene)


def test_rejects_more_than_maximum_object_count():
    scene = copy.deepcopy(VALID_SCENE)
    scene["objects"] = [
        dict(VALID_SCENE["objects"][0], name="Objeto {}".format(index))
        for index in range(51)
    ]

    with pytest.raises(SceneValidationError, match="entre 1 y 50"):
        validate_scene(scene)
