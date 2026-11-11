import json
from pathlib import Path

from atendimento_eval import cli

DADOS = Path(__file__).resolve().parents[1] / "data"


def test_avaliar_salva_json_e_html_com_base(tmp_path, capsys):
    v1, v2 = tmp_path / "v1.json", tmp_path / "v2.json"
    assert cli.main(["avaliar", str(DADOS / "conversas_v1.jsonl"), "--saida", str(v1)]) == 0
    html = tmp_path / "r.html"
    assert cli.main(["avaliar", str(DADOS / "conversas_v2.jsonl"), "--saida", str(v2),
                     "--html", str(html), "--base", str(v1)]) == 0
    saida = capsys.readouterr().out
    assert "Nota média" in saida and f"Relatório salvo em {html}" in saida
    assert html.read_text(encoding="utf-8").lstrip().lower().startswith("<!doctype html")
    assert set(json.loads(v1.read_text(encoding="utf-8"))) == {"resumo", "resultados"}


def test_comparar_sem_regressao_sai_com_zero(tmp_path, capsys):
    v1 = tmp_path / "v1.json"
    cli.main(["avaliar", str(DADOS / "conversas_v1.jsonl"), "--saida", str(v1)])
    assert cli.main(["comparar", str(v1), str(v1)]) == 0
    assert "Sem regressões." in capsys.readouterr().out


def test_comparar_com_regressao_sai_com_um(tmp_path, capsys):
    v1, v2 = tmp_path / "v1.json", tmp_path / "v2.json"
    cli.main(["avaliar", str(DADOS / "conversas_v1.jsonl"), "--saida", str(v1)])
    cli.main(["avaliar", str(DADOS / "conversas_v2.jsonl"), "--saida", str(v2)])
    # v2 -> v1 é a queda de qualidade: tem que acusar regressão
    assert cli.main(["comparar", str(v2), str(v1)]) == 1
    assert "Regressões" in capsys.readouterr().out


def test_juiz_ollama_usa_a_classe_aberta(monkeypatch, tmp_path):
    from atendimento_eval import judge

    criados = []

    class Falso:
        def __init__(self):
            criados.append("ollama")

    monkeypatch.setattr(judge, "OllamaJudge", Falso)
    monkeypatch.setattr(cli, "evaluate_all", lambda c, k, j: [])
    monkeypatch.setattr(cli, "summarize", lambda r: {"conversas": 0, "nota_media": 0, "reprovadas_por_critico": 0,
                                                       "aprovacao_por_criterio": {}, "piores": []})
    assert cli.main(["avaliar", str(DADOS / "conversas_v1.jsonl"), "--juiz", "ollama"]) == 0
    assert criados == ["ollama"]
