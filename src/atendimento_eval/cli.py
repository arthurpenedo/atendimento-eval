"""CLI.

    atendimento-eval avaliar data/conversas_v1.jsonl [--rubrica rubricas/padrao.yaml] [--juiz [claude|ollama]] [--saida r.json]
                             [--html relatorio.html] [--base resumo_v1.json]
    atendimento-eval comparar resumo_v1.json resumo_v2.json
"""

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .evaluator import compare, evaluate_all, load_conversations, load_rubric, summarize
from .report import render_html

DEFAULT_RUBRIC = Path(__file__).parent / "rubricas" / "padrao.yaml"


def _print_summary(summary: dict) -> None:
    print(f"\nConversas avaliadas: {summary['conversas']}")
    print(f"Nota média: {summary['nota_media']:.0%}")
    print(f"Reprovadas por critério crítico: {summary['reprovadas_por_critico']}\n")
    print("Aprovação por critério:")
    for crit, rate in summary["aprovacao_por_criterio"].items():
        bar = "█" * round(rate * 20)
        print(f"  {crit:<16} {bar:<20} {rate:.0%}")
    print(f"\nPiores conversas: {', '.join(summary['piores']) or 'nenhuma'}")
    if "evidencias" in summary:
        ev = summary["evidencias"]
        print(f"Evidências do juiz que não aparecem na conversa: {ev['fora_da_conversa']} de {ev['citadas']}")


def _erro(msg: str) -> int:
    print(msg, file=sys.stderr)
    return 2


def _ler_resumo(caminho: Path) -> dict:
    """O campo "resumo" de um JSON salvo com --saida."""
    dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
    if not isinstance(dados, dict) or "resumo" not in dados:
        raise ValueError(f'{caminho} não tem o campo "resumo" (use um arquivo salvo com --saida)')
    resumo = dados["resumo"]
    faltam = [k for k in ("nota_media", "aprovacao_por_criterio") if not isinstance(resumo, dict) or k not in resumo]
    if faltam:
        raise ValueError(f'{caminho}: o "resumo" não tem {", ".join(faltam)} (use um arquivo salvo com --saida)')
    nota, criterios = resumo["nota_media"], resumo["aprovacao_por_criterio"]
    numeros = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in [nota, *criterios.values()]) \
        if isinstance(criterios, dict) else False
    if not numeros:
        raise ValueError(f'{caminho}: "nota_media" deve ser número e "aprovacao_por_criterio" um mapa de números')
    return resumo


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="atendimento-eval")
    parser.add_argument("--version", action="version", version=f"atendimento-eval {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_eval = sub.add_parser("avaliar", help="avalia um arquivo JSONL de conversas")
    p_eval.add_argument("conversas", type=Path)
    p_eval.add_argument("--rubrica", type=Path, default=DEFAULT_RUBRIC)
    p_eval.add_argument("--juiz", nargs="?", const="claude", choices=["claude", "ollama"],
                        help="juiz para os critérios do tipo 'llm': claude (padrão, paga) ou ollama (modelo aberto, grátis)")
    p_eval.add_argument("--saida", type=Path, help="salva resultados e resumo em JSON")
    p_eval.add_argument("--html", type=Path, help="gera relatório HTML com as piores conversas")
    p_eval.add_argument("--base", type=Path, help="JSON de outra execução (--saida) para comparar no relatório")

    p_cmp = sub.add_parser("comparar", help="compara dois resumos salvos com --saida")
    p_cmp.add_argument("antes", type=Path)
    p_cmp.add_argument("depois", type=Path)

    args = parser.parse_args(argv)

    if args.cmd == "avaliar":
        for opcao, caminho in (("conversas", args.conversas), ("--rubrica", args.rubrica), ("--base", args.base)):
            if caminho and not caminho.is_file():
                return _erro(f"{opcao}: arquivo não encontrado: {caminho}")
        for opcao, caminho in (("--saida", args.saida), ("--html", args.html)):
            if caminho and (caminho.is_dir() or any(q.is_file() for q in caminho.parents)):
                return _erro(f"{opcao} precisa ser um arquivo num caminho válido: {caminho}")
        try:
            criteria = load_rubric(args.rubrica)
            conversations = load_conversations(args.conversas)
            base = _ler_resumo(args.base) if args.base else None
        except (OSError, ValueError, KeyError, RecursionError) as e:
            return _erro(f"entrada inválida: {e}")
        judge = None
        if args.juiz:
            from .judge import ClaudeJudge, OllamaJudge

            judge = OllamaJudge() if args.juiz == "ollama" else ClaudeJudge()
        results = evaluate_all(conversations, criteria, judge)
        summary = summarize(results)
        _print_summary(summary)
        if args.saida:
            args.saida.parent.mkdir(parents=True, exist_ok=True)  # `--saida resultados/a.json` sem a pasta
            args.saida.write_text(json.dumps({
                "resumo": summary,
                "resultados": [r.model_dump() for r in results],
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        if args.html:
            args.html.parent.mkdir(parents=True, exist_ok=True)
            args.html.write_text(render_html(summary, results, conversations, base), encoding="utf-8")
            print(f"Relatório salvo em {args.html}")
        return 0

    for caminho in (args.antes, args.depois):
        if not caminho.is_file():
            return _erro(f"arquivo não encontrado: {caminho}")
    try:
        before = _ler_resumo(args.antes)
        after = _ler_resumo(args.depois)
    except (OSError, ValueError, RecursionError) as e:
        return _erro(f"entrada inválida: {e}")
    diff = compare(before, after)
    print(f"\nVariação da nota média: {diff['delta_nota_media']:+.1%}")
    for crit, delta in diff["delta_por_criterio"].items():
        print(f"  {crit:<16} {delta:+.0%}")
    if diff["regressoes"]:
        print(f"\n⚠ Regressões: {', '.join(diff['regressoes'])}")
        return 1
    print("\nSem regressões.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
