import pytest

from atendimento_eval.evaluator import load_rubric
from atendimento_eval.judge import ClaudeJudge


def _rubrica(tmp_path, criterios: str):
    p = tmp_path / "r.yaml"
    p.write_text("criterios:\n" + criterios, encoding="utf-8")
    return p


def _crit(id_: str, tipo: str) -> str:
    return f"  - id: {id_}\n    descricao: x\n    tipo: {tipo}\n    peso: 1\n"


def test_rubrica_com_id_repetido_e_recusada(tmp_path):
    p = _rubrica(tmp_path, _crit("a", "llm") + _crit("a", "llm"))
    with pytest.raises(ValueError, match="id repetido"):
        load_rubric(p)


def test_rubrica_com_checagem_deterministica_inexistente_e_recusada(tmp_path):
    p = _rubrica(tmp_path, _crit("nao_existe", "deterministico"))
    with pytest.raises(ValueError, match="sem checagem implementada"):
        load_rubric(p)


def test_claude_judge_usa_o_cliente_injetado_sem_importar_o_sdk():
    cliente = object()
    juiz = ClaudeJudge(client=cliente, model="m-teste")
    assert juiz.client is cliente and juiz.model == "m-teste"
