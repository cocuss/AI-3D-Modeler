import json
import logging
from pathlib import Path
from typing import Any, Dict

from validator import validate_scene

logger = logging.getLogger(__name__)


class ModelerAgent:
    def __init__(self, llm: Any, blender: Any, prompt_path: Path):
        self.llm = llm
        self.blender = blender
        self.prompt_path = Path(prompt_path)

    def run(self, instruction: str):
        instruction = instruction.strip()
        if not instruction:
            raise ValueError("La instrucción no puede estar vacía.")

        system_prompt = self.prompt_path.read_text(encoding="utf-8")
        response = self.llm.generate_scene_json(system_prompt, instruction)
        try:
            scene = json.loads(
                response,
                object_pairs_hook=_reject_duplicate_keys,
                parse_constant=_reject_non_finite_constant,
            )
        except (json.JSONDecodeError, ValueError) as exc:
            raise ValueError("Ollama no devolvió un documento JSON válido: {}".format(exc)) from exc

        validated_scene = validate_scene(scene)
        logger.info("Escena validada: %d objetos.", len(validated_scene["objects"]))
        return self.blender.create_scene(validated_scene)


def _reject_duplicate_keys(pairs):
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Clave JSON duplicada: {}".format(key))
        result[key] = value
    return result


def _reject_non_finite_constant(value: str):
    raise ValueError("Constante numérica JSON no permitida: {}".format(value))
