import json

import llm
from llm import OllamaClient


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def test_ollama_client_requests_json_chat(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["request"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse(
            json.dumps({"message": {"content": '{"version":1,"objects":[]}'}}).encode("utf-8")
        )

    monkeypatch.setattr(llm, "urlopen", fake_urlopen)
    client = OllamaClient("http://localhost:11434/", "local-model", timeout_seconds=30)

    response = client.generate_scene_json("system prompt", "make a robot")

    assert response == '{"version":1,"objects":[]}'
    assert captured["url"] == "http://localhost:11434/api/chat"
    assert captured["timeout"] == 30
    assert captured["request"]["model"] == "local-model"
    assert captured["request"]["format"] == "json"
    assert captured["request"]["stream"] is False
    assert captured["request"]["options"]["temperature"] == 0.2
    assert captured["request"]["options"]["num_predict"] == 4096
    assert captured["request"]["messages"][1]["content"] == "make a robot"
