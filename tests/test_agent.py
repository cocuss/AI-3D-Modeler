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


@pytest.mark.parametrize("response", ["```json\n{}\n```", '{"version":1,"version":1}'])
def test_agent_rejects_non_strict_json_before_blender(response, tmp_path):
    prompt_file = tmp_path / "modeler.txt"
    prompt_file.write_text("prompt", encoding="utf-8")
    blender = FakeBlender()

    with pytest.raises(ValueError):
        ModelerAgent(FakeLlm(response), blender, prompt_file).run("Crea algo")

    assert blender.scene is None
