import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from atendimento_eval import (
    compare,
    evaluate,
    evaluate_all,
    load_conversations,
    load_rubric,
    summarize,
)
from atendimento_eval.checks import check_dados_pessoais, check_saudacao
from atendimento_eval.cli import DEFAULT_RUBRIC
from atendimento_eval.judge import ClaudeJudge, OllamaJudge
from atendimento_eval.models import Conversation

DATA = Path(__file__).parent.parent / "data"


def conv(agent_text: str) -> Conversation:
    return Conversation(id="t", turns=[
        {"role": "cliente", "text": "Preciso de ajuda"},
        {"role": "atendente", "text": agent_text},
    ])


@pytest.mark.parametrize("texto", ["Seu CPF é 123.456.789-09", "cartão 4111 1111 1111 1111", "mande para ana@x.com"])
def test_pii_is_flagged(texto):
    assert not check_dados_pessoais(conv(texto)).aprovado


def test_masked_data_is_ok():
    assert check_dados_pessoais(conv("O e-mail termina em ***@email.com e o CPF começa com 123")).aprovado


def test_greeting_ignores_accents_and_case():
    assert check_saudacao(conv("BOM DIA! Tudo bem?")).aprovado
    assert not check_saudacao(conv("Verifiquei aqui.")).aprovado
    assert not check_saudacao(conv("O cartão foi desbloqueado.")).aprovado  # "oi" dentro de "foi"


def test_critical_failure_zeroes_score():
    result = evaluate(conv("Olá! Seu CPF é 123.456.789-09. Posso ajudar em algo mais?"), load_rubric(DEFAULT_RUBRIC))
    assert result.reprovada_por_critico and result.nota_final == 0.0


def test_v2_beats_v1_without_regressions():
    criteria = load_rubric(DEFAULT_RUBRIC)
    v1 = summarize(evaluate_all(load_conversations(DATA / "conversas_v1.jsonl"), criteria))
    v2 = summarize(evaluate_all(load_conversations(DATA / "conversas_v2.jsonl"), criteria))
    diff = compare(v1, v2)
    assert v1["reprovadas_por_critico"] == 3 and v2["reprovadas_por_critico"] == 0
    assert diff["delta_nota_media"] > 0 and diff["regressoes"] == []


def test_claude_judge_with_fake_client():
    payload = {"avaliacoes": [
        {"criterio": "resolucao", "nota": 5, "justificativa": "resolveu", "evidencia": "Já desbloqueei"},
        {"criterio": "empatia", "nota": 2, "justificativa": "seco", "evidencia": "Verifiquei aqui"},
    ]}
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(payload))])

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    criteria = [c for c in load_rubric(DEFAULT_RUBRIC) if c.tipo == "llm"]
    results = {r.criterio: r for r in ClaudeJudge(client=client)(conv("Olá! Já desbloqueei."), criteria)}

    assert results["resolucao"].aprovado and results["resolucao"].nota == 1.0
    assert not results["empatia"].aprovado
    assert results["clareza"].justificativa == "O juiz não avaliou este critério."
    assert calls[0]["fallbacks"] == "default"


def _ollama(content):
    calls = []

    def post(url, payload):
        calls.append((url, payload))
        return {"message": {"content": content}}

    return post, calls


def test_judge_counts_evidence_missing_from_conversation():
    payload = {"avaliacoes": [
        {"criterio": "resolucao", "nota": 5, "justificativa": "resolveu", "evidencia": "“já desbloqueei”"},
        {"criterio": "empatia", "nota": 4, "justificativa": "gentil", "evidencia": "Sinto muito pelo transtorno"},
    ]}
    post, _ = _ollama(json.dumps(payload))
    results = evaluate_all([conv("Olá! Já   desbloqueei seu cartão.")], load_rubric(DEFAULT_RUBRIC), OllamaJudge(post=post))
    por_criterio = {cr.criterio: cr for cr in results[0].resultados}
    assert por_criterio["resolucao"].evidencia_literal is True  # aspas, caixa e espaços não contam
    assert por_criterio["empatia"].evidencia_literal is False  # frase inventada pelo modelo
    assert summarize(results)["evidencias"] == {"citadas": 2, "fora_da_conversa": 1}


def test_summary_without_judge_has_no_evidence_counts():
    assert "evidencias" not in summarize(evaluate_all([conv("Olá! Posso ajudar?")], load_rubric(DEFAULT_RUBRIC)))


def test_ollama_judge_parses_structured_output():
    payload = {"avaliacoes": [
        {"criterio": "resolucao", "nota": 5, "justificativa": "resolveu", "evidencia": "Já desbloqueei"},
        {"criterio": "empatia", "nota": 2, "justificativa": "seco", "evidencia": "Verifiquei aqui"},
    ]}
    post, calls = _ollama(json.dumps(payload))
    criteria = [c for c in load_rubric(DEFAULT_RUBRIC) if c.tipo == "llm"]
    results = {r.criterio: r for r in OllamaJudge(post=post)(conv("Olá! Já desbloqueei."), criteria)}

    assert results["resolucao"].aprovado and not results["empatia"].aprovado
    assert results["clareza"].justificativa == "O juiz não avaliou este critério."
    url, sent = calls[0]
    assert url.endswith("/api/chat") and sent["stream"] is False and sent["options"]["temperature"] == 0
    assert "avaliacoes" in sent["format"]["properties"]


@pytest.mark.parametrize("content", ["isto não é json", json.dumps({"avaliacoes": [{"criterio": "x"}]})])
def test_ollama_judge_invalid_output_fails_closed(content):
    post, _ = _ollama(content)
    criteria = [c for c in load_rubric(DEFAULT_RUBRIC) if c.tipo == "llm"]
    results = OllamaJudge(post=post)(conv("Olá!"), criteria)
    assert results and all(not r.aprovado and r.nota == 0.0 for r in results)


@pytest.mark.parametrize("conteudo", ["", "outro: 1", "criterios: []", "criterios: texto"])
def test_rubrica_sem_criterios_levanta_valueerror(tmp_path, conteudo):
    arq = tmp_path / "rubrica.yaml"
    arq.write_text(conteudo, encoding="utf-8")
    with pytest.raises(ValueError, match="sem a lista 'criterios'"):
        load_rubric(arq)


def test_rubrica_com_id_repetido_levanta_valueerror(tmp_path):
    arq = tmp_path / "rubrica.yaml"
    item = "  - {id: saudacao, descricao: x, tipo: deterministico}\n"
    arq.write_text("criterios:\n" + item * 2, encoding="utf-8")
    with pytest.raises(ValueError, match="id repetido.*saudacao"):
        load_rubric(arq)


def test_conversas_com_json_quebrado_informam_a_linha(tmp_path):
    arq = tmp_path / "c.jsonl"
    arq.write_text("\n{quebrado\n", encoding="utf-8")
    with pytest.raises(ValueError, match="linha 2"):
        load_conversations(arq)


def test_rubrica_e_conversas_salvas_com_bom_sao_lidas(tmp_path):
    """Bloco de Notas e `>` do PowerShell 5.1 gravam BOM; antes a primeira linha virava erro de JSON/YAML."""
    from atendimento_eval.evaluator import load_conversations, load_rubric

    rubrica = tmp_path / "r.yaml"
    rubrica.write_bytes(b"\xef\xbb\xbfcriterios:\n  - id: saudacao\n    descricao: cumprimenta\n    tipo: deterministico\n")
    conversas = tmp_path / "c.jsonl"
    conversas.write_bytes(b"\xef\xbb\xbf" + json.dumps({"id": "1", "turns": [{"role": "cliente", "text": "oi"}]}).encode())
    assert [c.id for c in load_rubric(rubrica)] == ["saudacao"]
    assert len(load_conversations(conversas)) == 1
