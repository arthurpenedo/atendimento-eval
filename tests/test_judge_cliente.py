import sys
import types

from atendimento_eval.judge import ClaudeJudge


def test_claude_judge_sem_cliente_cria_o_do_sdk_anthropic(monkeypatch):
    criados = []
    falso = types.ModuleType("anthropic")
    falso.Anthropic = lambda: criados.append(1) or "cliente-falso"
    monkeypatch.setitem(sys.modules, "anthropic", falso)
    juiz = ClaudeJudge()
    assert juiz.client == "cliente-falso" and criados == [1]


def test_claude_judge_usa_o_cliente_recebido_sem_importar_o_sdk(monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", None)  # import falharia se fosse tentado
    juiz = ClaudeJudge(client="meu-cliente", model="m")
    assert juiz.client == "meu-cliente" and juiz.model == "m"
