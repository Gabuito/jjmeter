"""Aceite na primeira entrega: a pessoa marca, em cada rodada, as peças que não aceitaria sem ajuste.

Montar: python -m bench.acceptance build OUT PASTA_RODADA_1 PASTA_RODADA_2 PASTA_RODADA_3 --id aceite-a
Contar: python -m bench.acceptance tally --answers respostas.json --reports r1.json r2.json r3.json
"""

import argparse
import json
from pathlib import Path

from .delivery import Delivery
from .review import build_page
from .session import KIND, media
from .spec import PIECES

GOAL_PIECES, GOAL_ROUNDS = 19, 2
AREAS = (  # área da peça, mídia que a mostra, nome na tela
    ("animation", "animation", "Nara e a Craca"),
    ("scenery", "scenery", "Cenário"),
    ("effect", "effects", "Efeitos"),
    ("ui", "ui", "Interface"),
    ("sfx", "sfx", "Efeitos sonoros"),
    ("bgm", "bgm", "Música"),
)


def build(rounds: list[Path], session_id: str) -> str:
    assets: dict = {}
    items = []
    for n, path in enumerate(rounds, 1):
        shown = media(Delivery(path), assets, f"r{n}")
        items.append({"id": f"r{n}-stage", "kind": "stage", "label": f"Rodada {n}: o trecho em movimento", "questions": [], "a": shown["stage"]})
        for area, key, label in AREAS:
            options = [{"value": p.id, "label": p.label} for p in PIECES if p.area == area]
            ask = "Qual destas você não aceitaria sem ajuste?" if len(options) > 1 else "Você aceitaria sem ajuste?"
            none, one = ("Aceito todas", None) if len(options) > 1 else ("Aceito", "Não aceito")
            if one:
                options[0]["label"] = one
            items.append(
                {
                    "id": f"r{n}-{area}",
                    "kind": KIND.get(key, "picture"),
                    "label": f"Rodada {n}: {label}",
                    "questions": [{"id": "refused", "text": ask, "none": none, "options": options}],
                    "stack": area == "scenery",
                    "a": shown[key],
                }
            )
    intro = "Marque só o que você não usaria no jogo do jeito que está. Pode marcar mais de uma. Use fones."
    return build_page({"id": session_id, "title": "Quais peças você aceita?", "intro": intro, "assets": assets, "items": items})


def tally(answers: dict, eliminated: list[list[str]]) -> dict:
    """Uma peça eliminada pelo medidor conta como não aceita, mesmo que a pessoa a aceite."""
    rounds = []
    for n, out in enumerate(eliminated, 1):
        said = [answers.get(f"r{n}-{area}", {}).get("values", {}).get("refused") for area, _, _ in AREAS]
        if None in said:
            rounds.append({"round": n, "complete": False})
            continue
        refused = sorted({p for group in said for p in group} | set(out))
        rounds.append({"round": n, "complete": True, "accepted": len(PIECES) - len(refused), "refused": refused})
    done = all(r["complete"] for r in rounds)
    passed = sum(r.get("accepted", 0) >= GOAL_PIECES for r in rounds)
    return {"rounds": rounds, "goal": passed >= GOAL_ROUNDS if done else "incompleto"}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Monta e conta o aceite por peça.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("out", type=Path)
    b.add_argument("rounds", type=Path, nargs="+")
    b.add_argument("--id", default="aceite")
    t = sub.add_parser("tally")
    t.add_argument("--answers", type=Path, required=True)
    t.add_argument("--reports", type=Path, nargs="+", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "index.html").write_text(build(a.rounds, a.id), "utf-8")
        print(a.out / "index.html")
        return
    read = lambda p: json.loads(p.read_text("utf-8"))  # noqa: E731
    print(json.dumps(tally(read(a.answers)["answers"], [read(p)["eliminated"] for p in a.reports]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
