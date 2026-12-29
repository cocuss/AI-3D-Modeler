import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class OllamaError(RuntimeError):
    """Error de comunicación o respuesta inesperada de Ollama."""


class OllamaClient:
    def __init__(self, base_url: str, model: str, timeout_seconds: int = 120):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def generate_scene_json(self, system_prompt: str, instruction: str) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": instruction},
            ],
            "format": "json",
            "stream": False,
            "options": {
                "temperature": 0.2,
                "repeat_penalty": 1.1,
                "num_predict": 4096,
            },
        }
        request = Request(
            self.base_url + "/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise OllamaError("Ollama respondió HTTP {}: {}".format(exc.code, detail)) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise OllamaError("No se pudo conectar con Ollama en {}: {}".format(self.base_url, exc)) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OllamaError("Ollama devolvió una respuesta HTTP que no es JSON válido.") from exc

        try:
            content = body["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise OllamaError("La respuesta de Ollama no contiene message.content.") from exc
        if not isinstance(content, str) or not content.strip():
            raise OllamaError("Ollama devolvió contenido vacío.")
        return content
