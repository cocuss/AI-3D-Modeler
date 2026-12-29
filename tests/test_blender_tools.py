from pathlib import Path

import pytest

import blender_tools
from blender_tools import BlenderExecutionError, BlenderExecutor


def test_executor_invokes_fixed_worker_and_returns_generated_artifacts(tmp_path, monkeypatch):
    def fake_run(command, **kwargs):
        assert "--factory-startup" in command
        scene_json = Path(command[command.index("--scene-json") + 1])
        blend_path = Path(command[command.index("--blend-output") + 1])
        preview_path = Path(command[command.index("--preview-output") + 1])
        assert scene_json.exists()
        blend_path.write_bytes(b"BLENDER" + b"v400")
        preview_path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"data")

        class Completed:
            returncode = 0
            stdout = ""
            stderr = ""

        return Completed()

    monkeypatch.setattr(blender_tools.subprocess, "run", fake_run)
    scene = {"version": 1, "objects": [{"name": "Cubo"}]}
    result = BlenderExecutor("blender", tmp_path, 60).create_scene(scene)

    assert result.blend_path.read_bytes() == b"BLENDERv400"
    assert result.preview_path.read_bytes() == b"\x89PNG\r\n\x1a\ndata"
    assert result.object_count == 1
    assert list(tmp_path.glob(".scene-*.json")) == []


def test_executor_rejects_and_removes_invalid_artifacts(tmp_path, monkeypatch):
    def fake_run(command, **kwargs):
        blend_path = Path(command[command.index("--blend-output") + 1])
        preview_path = Path(command[command.index("--preview-output") + 1])
        blend_path.write_bytes(b"not a blend file")
        preview_path.write_bytes(b"not a PNG")

        class Completed:
            returncode = 0
            stdout = ""
            stderr = ""

        return Completed()

    monkeypatch.setattr(blender_tools.subprocess, "run", fake_run)

    with pytest.raises(BlenderExecutionError, match="firmas válidas"):
        BlenderExecutor("blender", tmp_path, 60).create_scene(
            {"version": 1, "objects": [{"name": "Cubo"}]}
        )

    assert list(tmp_path.glob("model-*.blend")) == []
    assert list(tmp_path.glob("model-*.png")) == []
