import json
import logging
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


logger = logging.getLogger(__name__)


class BlenderExecutionError(RuntimeError):
    """Blender no pudo generar el archivo de escena o su vista previa."""


@dataclass(frozen=True)
class BlenderResult:
    blend_path: Path
    preview_path: Path
    object_count: int


class BlenderExecutor:
    def __init__(self, executable: str, output_dir: Path, timeout_seconds: int):
        self.executable = executable
        self.output_dir = Path(output_dir)
        self.timeout_seconds = timeout_seconds
        self.worker_path = Path(__file__).resolve().with_name("blender_worker.py")

    def create_scene(self, scene: Dict) -> BlenderResult:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        scene_path = self.output_dir / (".scene-{}.json".format(token))
        blend_path = self.output_dir / ("model-{}.blend".format(token))
        preview_path = self.output_dir / ("model-{}.png".format(token))

        command: List[str] = [
            self.executable,
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(self.worker_path),
            "--",
            "--scene-json",
            str(scene_path),
            "--blend-output",
            str(blend_path),
            "--preview-output",
            str(preview_path),
        ]
        try:
            scene_path.write_text(json.dumps(scene, ensure_ascii=False), encoding="utf-8")
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            logger.error("Blender superó el límite de %s segundos.", self.timeout_seconds)
            _discard_outputs(blend_path, preview_path)
            raise BlenderExecutionError(
                "Blender superó el límite de {} segundos.".format(self.timeout_seconds)
            ) from exc
        except OSError as exc:
            logger.error("No se pudo iniciar Blender: %s", exc)
            _discard_outputs(blend_path, preview_path)
            raise BlenderExecutionError(
                "No se pudo iniciar Blender ({}). Comprueba AI3D_BLENDER_EXECUTABLE.".format(exc)
            ) from exc
        finally:
            scene_path.unlink(missing_ok=True)

        if completed.returncode != 0:
            details = (completed.stderr or completed.stdout or "").strip()
            logger.error("Blender terminó con código %s: %s", completed.returncode, details)
            _discard_outputs(blend_path, preview_path)
            raise BlenderExecutionError(
                "Blender terminó con código {}. {}".format(
                    completed.returncode, _tail(details)
                )
            )
        if not blend_path.is_file() or not preview_path.is_file():
            _discard_outputs(blend_path, preview_path)
            raise BlenderExecutionError(
                "Blender terminó sin generar ambos archivos esperados (.blend y .png)."
            )
        with blend_path.open("rb") as blend_file:
            blend_signature = blend_file.read(7)
        with preview_path.open("rb") as preview_file:
            png_signature = preview_file.read(8)
        if blend_signature != b"BLENDER" or png_signature != b"\x89PNG\r\n\x1a\n":
            _discard_outputs(blend_path, preview_path)
            raise BlenderExecutionError(
                "Los archivos generados no tienen las firmas válidas de Blender y PNG."
            )

        logger.info("Archivos generados: %s, %s", blend_path, preview_path)
        return BlenderResult(blend_path, preview_path, len(scene["objects"]))


def _tail(text: str, limit: int = 1500) -> str:
    return text[-limit:] if text else "Blender no proporcionó detalles."


def _discard_outputs(*paths: Path) -> None:
    for path in paths:
        path.unlink(missing_ok=True)