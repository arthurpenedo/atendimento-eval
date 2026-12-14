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


def test_avaliar_com_arquivo_ausente_ou_pasta_da_erro_claro(tmp_path, capsys):
    assert cli.main(["avaliar", str(tmp_path / "nao-existe.jsonl")]) == 2
    assert "arquivo não encontrado" in capsys.readouterr().err
    assert cli.main(["avaliar", str(tmp_path)]) == 2
    assert capsys.readouterr().out == ""
    conv = str(DADOS / "conversas_v1.jsonl")
    assert cli.main(["avaliar", conv, "--rubrica", str(tmp_path / "x.json")]) == 2
    assert "--rubrica: arquivo não encontrado" in capsys.readouterr().err
    assert cli.main(["avaliar", conv, "--base", str(tmp_path / "x.json")]) == 2
    assert "--base: arquivo não encontrado" in capsys.readouterr().err


def test_avaliar_com_saida_ou_html_em_pasta_da_erro_claro(tmp_path, capsys):
    conv = str(DADOS / "conversas_v1.jsonl")
    for opcao in ("--saida", "--html"):
        assert cli.main(["avaliar", conv, opcao, str(tmp_path)]) == 2
        assert f"{opcao} precisa ser um arquivo" in capsys.readouterr().err


def test_avaliar_cria_a_pasta_de_saida_e_do_html(tmp_path):
    saida, html = tmp_path / "res" / "v1.json", tmp_path / "rel" / "novo" / "r.html"
    assert cli.main(["avaliar", str(DADOS / "conversas_v1.jsonl"), "--saida", str(saida),
                     "--html", str(html)]) == 0
    assert saida.is_file() and html.is_file()


def test_avaliar_com_json_quebrado_ou_base_sem_resumo_da_erro_claro(tmp_path, capsys):
    ruim = tmp_path / "ruim.jsonl"
    ruim.write_text("{nao eh json", encoding="utf-8")
    assert cli.main(["avaliar", str(ruim)]) == 2
    assert "entrada inválida" in capsys.readouterr().err
    base = tmp_path / "base.json"
    base.write_text("{}", encoding="utf-8")
    conv = str(DADOS / "conversas_v1.jsonl")
    assert cli.main(["avaliar", conv, "--base", str(base)]) == 2
    assert 'não tem o campo "resumo"' in capsys.readouterr().err


def test_json_muito_aninhado_em_avaliar_e_comparar_da_erro_claro(tmp_path, capsys):
    fundo = tmp_path / "fundo.json"
    fundo.write_text("[" * 5000, encoding="utf-8")
    assert cli.main(["avaliar", str(fundo)]) == 2
    assert "entrada inválida" in capsys.readouterr().err
    assert cli.main(["comparar", str(fundo), str(fundo)]) == 2
    assert "entrada inválida" in capsys.readouterr().err


def test_comparar_sem_regressao_sai_com_zero(tmp_path, capsys):
    v1 = tmp_path / "v1.json"
    cli.main(["avaliar", str(DADOS / "conversas_v1.jsonl"), "--saida", str(v1)])
    assert cli.main(["comparar", str(v1), str(v1)]) == 0
    assert "Sem regressões." in capsys.readouterr().out


def test_comparar_com_arquivo_ausente_pasta_ou_json_ruim_da_erro_claro(tmp_path, capsys):
    v1 = tmp_path / "v1.json"
    cli.main(["avaliar", str(DADOS / "conversas_v1.jsonl"), "--saida", str(v1)])
    capsys.readouterr()
    assert cli.main(["comparar", str(tmp_path / "x.json"), str(v1)]) == 2
    assert "arquivo não encontrado" in capsys.readouterr().err
    assert cli.main(["comparar", str(v1), str(tmp_path)]) == 2
    assert "arquivo não encontrado" in capsys.readouterr().err
    ruim = tmp_path / "ruim.json"
    ruim.write_text("{nao eh json", encoding="utf-8")
    assert cli.main(["comparar", str(v1), str(ruim)]) == 2
    assert "entrada inválida" in capsys.readouterr().err
    ruim.write_text("{}", encoding="utf-8")
    assert cli.main(["comparar", str(ruim), str(v1)]) == 2
    assert 'não tem o campo "resumo"' in capsys.readouterr().err


def test_comparar_com_resumo_de_tipo_errado_da_erro_claro_sem_traceback(tmp_path, capsys):
    v1 = tmp_path / "v1.json"
    cli.main(["avaliar", str(DADOS / "conversas_v1.jsonl"), "--saida", str(v1)])
    capsys.readouterr()
    ruim = tmp_path / "ruim.json"
    for resumo in ('{"nota_media": "alta", "aprovacao_por_criterio": {"a": 1.0}}',
                   '{"nota_media": 4.0, "aprovacao_por_criterio": [1, 2]}',
                   '{"nota_media": 4.0, "aprovacao_por_criterio": {"a": "x"}}',
                   '{"nota_media": true, "aprovacao_por_criterio": {}}'):
        ruim.write_text('{"resumo": ' + resumo + "}", encoding="utf-8")
        assert cli.main(["comparar", str(v1), str(ruim)]) == 2
        assert "deve ser número" in capsys.readouterr().err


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


def test_comparar_com_resumo_incompleto_da_erro_claro(tmp_path, capsys):
    vazio = tmp_path / "vazio.json"
    vazio.write_text(json.dumps({"resumo": {}}), encoding="utf-8")
    texto = tmp_path / "texto.json"
    texto.write_text(json.dumps({"resumo": "x"}), encoding="utf-8")
    assert cli.main(["comparar", str(vazio), str(vazio)]) == 2
    assert "nota_media" in capsys.readouterr().err
    assert cli.main(["comparar", str(texto), str(vazio)]) == 2
    assert "entrada inválida" in capsys.readouterr().err


def test_resumo_base_salvo_com_bom_e_lido(tmp_path):
    arq = tmp_path / "base.json"
    resumo = {"nota_media": 0.8, "aprovacao_por_criterio": {"saudacao": 1.0}}
    arq.write_bytes(b"\xef\xbb\xbf" + json.dumps({"resumo": resumo}).encode())
    assert cli._ler_resumo(arq)["nota_media"] == 0.8
