import io
import json
from types import SimpleNamespace

import pytest

from atendimento_eval import judge
from atendimento_eval.judge import ClaudeJudge, RefusalError, build_prompt
from atendimento_eval.models import Conversation, Criterion

CONVERSA = Conversation(id="c9", canal="voz", turns=[
    {"role": "cliente", "text": "Meu cartão sumiu"},
    {"role": "atendente", "text": "Olá! Vou bloquear agora."},
])
CRITERIOS = [Criterion(id="empatia", descricao="Demonstra empatia", tipo="llm")]


def test_build_prompt_traz_rubrica_canal_e_transcricao():
    prompt = build_prompt(CONVERSA, CRITERIOS)
    assert "- empatia: Demonstra empatia" in prompt
    assert 'canal="voz"' in prompt
    assert "[CLIENTE] Meu cartão sumiu" in prompt and "[ATENDENTE] Olá! Vou bloquear agora." in prompt


def test_claude_judge_recusa_levanta_refusal_error():
    def create(**kwargs):
        return SimpleNamespace(stop_reason="refusal", content=[])

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    with pytest.raises(RefusalError, match="c9"):
        ClaudeJudge(client=client)(CONVERSA, CRITERIOS)


def test_post_json_envia_json_e_le_resposta(monkeypatch):
    vistos = {}

    def falso_urlopen(req, timeout):
        vistos.update(url=req.full_url, corpo=json.loads(req.data), timeout=timeout)
        return io.StringIO('{"message": {"content": "ok"}}')

    monkeypatch.setattr(judge.urllib.request, "urlopen", falso_urlopen)
    assert judge._post_json("http://x/api/chat", {"model": "m"}) == {"message": {"content": "ok"}}
    assert vistos == {"url": "http://x/api/chat", "corpo": {"model": "m"}, "timeout": 300}
