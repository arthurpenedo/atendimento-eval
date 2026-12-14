from atendimento_eval import cli


def test_resumo_mostra_evidencias_do_juiz_fora_da_conversa(capsys):
    resumo = {"conversas": 1, "nota_media": 0.5, "reprovadas_por_critico": 0,
              "aprovacao_por_criterio": {"empatia": 0.5}, "piores": [],
              "evidencias": {"citadas": 4, "fora_da_conversa": 1}}
    cli._print_summary(resumo)
    saida = capsys.readouterr().out
    assert "Evidências do juiz que não aparecem na conversa: 1 de 4" in saida
    assert "Piores conversas: nenhuma" in saida
