import logging
from pathlib import Path

from agent import ModelerAgent
from blender_tools import BlenderExecutionError, BlenderExecutor
from config.settings import load_settings
from llm import OllamaClient, OllamaError
from validator import SceneValidationError


def configure_logging(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(output_dir / "ai3dmodeler.log", encoding="utf-8"),
        ],
    )


def main() -> int:
    try:
        settings = load_settings()
    except ValueError as exc:
        print("Configuración no válida: {}".format(exc))
        return 2
    configure_logging(settings.output_dir)
    print("==============================")
    print("      AI 3D MODELER v0.2")
    print("==============================")

    instruction = input("\n¿Qué objeto 3D quieres crear? ").strip()
    if not instruction:
        print("La instrucción no puede estar vacía.")
        return 2

    agent = ModelerAgent(
        llm=OllamaClient(
            settings.ollama_url,
            settings.ollama_model,
            settings.execution_timeout_seconds,
        ),
        blender=BlenderExecutor(
            settings.blender_executable,
            settings.output_dir,
            settings.execution_timeout_seconds,
        ),
        prompt_path=settings.prompt_path,
    )
    try:
        result = agent.run(instruction)
    except (BlenderExecutionError, OllamaError, SceneValidationError, ValueError, OSError) as exc:
        logging.getLogger(__name__).exception("No se pudo completar la generación.")
        print("\nNo se pudo crear el modelo: {}".format(exc))
        return 1

    print("\nModelo creado correctamente.")
    print("Archivo Blender: {}".format(result.blend_path))
    print("Vista previa:    {}".format(result.preview_path))
    print("Objetos:         {}".format(result.object_count))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
