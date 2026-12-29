from config.settings import load_settings


def test_load_settings_accepts_standard_ollama_environment_variables(monkeypatch):
    monkeypatch.delenv("AI3D_OLLAMA_URL", raising=False)
    monkeypatch.delenv("AI3D_OLLAMA_MODEL", raising=False)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.example:11434/")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5-coder:3b")

    settings = load_settings()

    assert settings.ollama_url == "http://ollama.example:11434"
    assert settings.ollama_model == "qwen2.5-coder:3b"


def test_ai3d_ollama_variables_take_precedence(monkeypatch):
    monkeypatch.setenv("AI3D_OLLAMA_URL", "http://ai3d.example:11434")
    monkeypatch.setenv("AI3D_OLLAMA_MODEL", "ai3d-model")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.example:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "ollama-model")

    settings = load_settings()

    assert settings.ollama_url == "http://ai3d.example:11434"
    assert settings.ollama_model == "ai3d-model"
