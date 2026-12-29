import json
import logging
from pathlib import Path
from typing import Any, Dict

from validator import validate_scene

logger = logging.getLogger(__name__)
MAX_SCENE_REPAIR_ATTEMPTS = 3


class ModelerAgent:
    def __init__(self, llm: Any, blender: Any, prompt_path: Path):
        self.llm = llm
        self.blender = blender
        self.prompt_path = Path(prompt_path)

    def run(self, instruction: str):
        instruction = instruction.strip()
        if not instruction:
            raise ValueError("La instrucción no puede estar vacía.")

        logger.info("Fase 1/3: interpretando la solicitud y descomponiendo el diseño.")
        system_prompt = self.prompt_path.read_text(encoding="utf-8")
        validated_scene = None
        last_error = None
        for attempt in range(MAX_SCENE_REPAIR_ATTEMPTS + 1):
            request_instruction = instruction
            if attempt:
                request_instruction = (
                    "{}\n\nCorrige la escena completa. El intento anterior fue rechazado: {}. "
                    "Devuelve un JSON completo y válido que cumpla el esquema; no omitas "
                    "name, type, position, color ni los datos geométricos requeridos."
                ).format(instruction, str(last_error)[:400])
            response = self.llm.generate_scene_json(system_prompt, request_instruction)
            try:
                scene = json.loads(
                    response,
                    object_pairs_hook=_reject_duplicate_keys,
                    parse_constant=_reject_non_finite_constant,
                )
                validated_scene = validate_scene(scene)
                break
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                if attempt == MAX_SCENE_REPAIR_ATTEMPTS:
                    raise ValueError(
                        "Ollama no pudo producir una escena válida tras {} intentos de corrección: "
                        "{}".format(MAX_SCENE_REPAIR_ATTEMPTS, exc)
                    ) from exc
                logger.warning(
                    "La escena de Ollama no pasó validación; se solicitará una corrección: %s",
                    exc,
                )

        if validated_scene is None:
            raise ValueError("Ollama no produjo una escena validada.")
        logger.info(
            "Fase 2/3: escena validada y expandida a %d componentes.",
            len(validated_scene["objects"]),
        )
        logger.info("Fase 3/3: construyendo materiales, modificadores y vista previa en Blender.")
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
