import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    ollama_url: str
    ollama_model: str
    blender_executable: str
    output_dir: Path
    execution_timeout_seconds: int
    prompt_path: Path


def load_settings() -> Settings:
    ollama_url = os.environ.get(
        "AI3D_OLLAMA_URL",
        os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
    ).rstrip("/")
    if not ollama_url.startswith(("http://", "https://")):
        raise ValueError("AI3D_OLLAMA_URL debe comenzar por http:// o https://.")

    timeout_value = os.environ.get("AI3D_EXECUTION_TIMEOUT_SECONDS", "300")
    try:
        timeout = int(timeout_value)
    except ValueError as exc:
        raise ValueError("AI3D_EXECUTION_TIMEOUT_SECONDS debe ser un entero.") from exc
    if not 1 <= timeout <= 3600:
        raise ValueError("AI3D_EXECUTION_TIMEOUT_SECONDS debe estar entre 1 y 3600.")

    output_value = Path(os.environ.get("AI3D_OUTPUT_DIR", "outputs")).expanduser()
    output_dir = output_value if output_value.is_absolute() else PROJECT_ROOT / output_value

    return Settings(
        ollama_url=ollama_url,
        ollama_model=os.environ.get(
            "AI3D_OLLAMA_MODEL",
            os.environ.get("OLLAMA_MODEL", "llama3.2"),
        ),
        blender_executable=os.environ.get("AI3D_BLENDER_EXECUTABLE", "blender"),
        output_dir=output_dir,
        execution_timeout_seconds=timeout,
        prompt_path=PROJECT_ROOT / "prompts" / "modeler.txt",
    )