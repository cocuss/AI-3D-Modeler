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


@pytest.mark.parametrize(
    "mutate",
    [
        lambda scene: scene.update({"extra": True}),
        lambda scene: scene.update({"version": True}),
        lambda scene: scene["objects"][0].update({"type": "cone"}),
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
