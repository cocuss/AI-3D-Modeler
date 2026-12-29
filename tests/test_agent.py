import json

import pytest

from agent import ModelerAgent


class FakeLlm:
    def __init__(self, response):
        self.response = response
        self.arguments = None

    def generate_scene_json(self, system_prompt, instruction):
        self.arguments = (system_prompt, instruction)
        return self.response


class SequenceLlm:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.arguments = []

    def generate_scene_json(self, system_prompt, instruction):
        self.arguments.append((system_prompt, instruction))
        return next(self.responses)


class FakeBlender:
    def __init__(self):
        self.scene = None

    def create_scene(self, scene):
        self.scene = scene
        return "created"


def test_agent_validates_json_before_sending_scene_to_blender(tmp_path):
    prompt_file = tmp_path / "modeler.txt"
    prompt_file.write_text("prompt", encoding="utf-8")
    response = json.dumps(
        {
            "version": 1,
            "objects": [
                {
                    "name": "Cubo",
                    "type": "cube",
                    "position": [0, 0, 0],
                    "dimensions": [1, 1, 1],
                    "color": [0, 0, 1],
                }
            ],
        }
    )
    llm = FakeLlm(response)
    blender = FakeBlender()

    result = ModelerAgent(llm, blender, prompt_file).run("Crea un cubo azul")

    assert result == "created"
    assert llm.arguments == ("prompt", "Crea un cubo azul")
    assert blender.scene["objects"][0]["name"] == "Cubo"
    assert blender.scene["objects"][0]["dimensions"] == [1.0, 1.0, 1.0]


def test_agent_expands_table_design_before_sending_it_to_blender(tmp_path):
    prompt_file = tmp_path / "modeler.txt"
    prompt_file.write_text("prompt", encoding="utf-8")
    response = json.dumps(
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
                    },
                }
            ],
        }
    )
    blender = FakeBlender()

    ModelerAgent(FakeLlm(response), blender, prompt_file).run("Crea una mesa")

    assert len(blender.scene["objects"]) == 5
    assert [item["name"] for item in blender.scene["objects"]][1:] == [
        "Pata frontal izquierda",
        "Pata frontal derecha",
        "Pata trasera izquierda",
        "Pata trasera derecha",
    ]


def test_agent_keeps_primitive_chair_objects_when_model_adds_redundant_generators(tmp_path):
    prompt_file = tmp_path / "modeler.txt"
    prompt_file.write_text("prompt", encoding="utf-8")
    response = json.dumps(
        {
            "version": 1,
            "objects": [
                {
                    "name": "Silla",
                    "type": "cylinder",
                    "position": [0, 0, 0.5],
                    "dimensions": [0.4, 0.15, 0.5],
                    "color": [0.2, 0.15, 0.1],
                    "material": "wood",
                    "finish": {
                        "roughness": 0.5,
                        "metallic": 0.0,
                        "bevel": 0.01,
                        "color": [0.7, 0.6, 0.5],
                    },
                },
                {
                    "name": "Cojin",
                    "type": "sphere",
                    "position": [0, -0.1, 0.35],
                    "dimensions": [0.1, 0.15, 0.15],
                    "color": [0.9, 0.9, 0.9],
                },
            ],
            "generators": [
                {"type": "cylinder", "parameters": {"radius": 0.15}},
                {"type": "sphere", "parameters": {"radius": 0.1}},
            ],
        }
    )
    blender = FakeBlender()

    ModelerAgent(FakeLlm(response), blender, prompt_file).run("Crea una silla y un cojín")

    assert [item["name"] for item in blender.scene["objects"]] == ["Silla", "Cojin"]
    assert blender.scene["objects"][0]["finish"]["material"] == "wood"


def test_agent_requests_one_correction_after_invalid_geometry(tmp_path):
    prompt_file = tmp_path / "modeler.txt"
    prompt_file.write_text("prompt", encoding="utf-8")
    invalid = json.dumps({"version": 1, "objects": [{}]})
    valid = json.dumps(
        {
            "version": 1,
            "objects": [
                {
                    "name": "Cuerpo",
                    "type": "sphere",
                    "position": [0, 0, 0.5],
                    "dimensions": [0.5, 0.5, 1],
                    "color": [0.4, 0.2, 0.1],
                }
            ],
        }
    )
    llm = SequenceLlm([invalid, valid])
    blender = FakeBlender()

    ModelerAgent(llm, blender, prompt_file).run("Crea una criatura")

    assert blender.scene["objects"][0]["name"] == "Cuerpo"
    assert len(llm.arguments) == 2
    assert "Corrige la escena completa" in llm.arguments[1][1]


def test_agent_allows_multiple_bounded_corrections(tmp_path):
    prompt_file = tmp_path / "modeler.txt"
    prompt_file.write_text("prompt", encoding="utf-8")
    invalid = json.dumps({"version": 1, "objects": [{}]})
    valid = json.dumps(
        {
            "version": 1,
            "objects": [
                {
                    "name": "Cuerpo",
                    "type": "ellipsoid",
                    "position": [0, 0, 0.5],
                    "dimensions": [0.5, 0.5, 1],
                    "color": [0.4, 0.2, 0.1],
                }
            ],
        }
    )
    llm = SequenceLlm([invalid, invalid, valid])
    blender = FakeBlender()

    ModelerAgent(llm, blender, prompt_file).run("Crea una criatura")

    assert blender.scene["objects"][0]["type"] == "ellipsoid"
    assert len(llm.arguments) == 3


@pytest.mark.parametrize("response", ["```json\n{}\n```", '{"version":1,"version":1}'])
def test_agent_rejects_non_strict_json_before_blender(response, tmp_path):
    prompt_file = tmp_path / "modeler.txt"
    prompt_file.write_text("prompt", encoding="utf-8")
    blender = FakeBlender()

    with pytest.raises(ValueError):
        ModelerAgent(FakeLlm(response), blender, prompt_file).run("Crea algo")

    assert blender.scene is None
