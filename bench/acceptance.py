"""Aceite na primeira entrega: a pessoa marca, em cada rodada, as peças que não aceitaria sem ajuste.

Montar: python -m bench.acceptance build OUT PASTA_RODADA_1 PASTA_RODADA_2 PASTA_RODADA_3 --id aceite-a
Motivos: python -m bench.acceptance why OUT PASTA_RODADA_1 PASTA_RODADA_2 PASTA_RODADA_3 --id motivos-a
Etapa 1: python -m bench.acceptance stage OUT PASTA_IMAGENS PASTA_SONS --id etapa-1
Contar: python -m bench.acceptance tally --answers respostas.json --reports r1.json r2.json r3.json
"""

import argparse
import json
from pathlib import Path

import numpy as np

from .delivery import Delivery
from .measure.image import flatten
from .review import _uri, build_page, motion_media, picture_media
from .session import KIND, _ui_board, media
from .spec import PIECES, SCENERY_LAYERS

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


HEARD = ("Artificial, de sintetizador", "Arenoso ou com ruído", "Bitizado", "Fraco, sem impacto", "Não combina com a ação", "Genérico")
REASONS = (  # o que foi recusado, como mostrar, possíveis motivos
    ("ui", "Ícones e medidor", ("Genéricos", "Difíceis de reconhecer", "Simples demais", "Acabamento amador", "Não parecem deste mundo", "Não parecem um conjunto", "Inteiro, o medidor está bom")),
    ("scenery", "Cenário", ("O caminho some no fundo", "Carregado demais", "Falta profundidade", "Escala ou perspectiva estranha", "Formas repetidas", "Cores", "Parece ilustração, não fase")),
    ("nara_idle", "Nara parada", ("Parada demais", "Movimento mecânico", "Proporções do corpo", "Pernas ou pés", "Rosto ou cabelo", "Lança e lanterna", "Falta personalidade")),
    ("sfx_jump", "Salto", HEARD),
    ("sfx_shot", "Tiro comum", HEARD),
    ("sfx_charged_shot", "Tiro carregado", HEARD),
)


def _board(images: list[np.ndarray]) -> dict:
    width = max(img.shape[1] for img in images)
    images = [np.pad(img, ((0, 0), (0, width - img.shape[1]), (0, 0)), mode="edge") for img in images]
    gap = np.zeros((6, width, images[0].shape[2]), np.uint8)
    return picture_media(np.concatenate([part for img in images for part in (img, gap)][:-1]))


def why(rounds: list[Path], session_id: str) -> str:
    """Uma tela por peça recusada em todas as rodadas, com as versões juntas e motivos para marcar."""
    ds = [Delivery(p) for p in rounds]
    items = []
    for pid, label, reasons in REASONS:
        kind = "picture"
        if pid == "ui":
            shown = _board([_ui_board(d) for d in ds])
        elif pid == "scenery":
            shown = _board([flatten([d.layers()[k] for k in SCENERY_LAYERS]) for d in ds])
        elif pid.startswith("sfx"):
            kind = "sound"
            files = [(d.root / d.entry(pid)["files"][0]).read_bytes() for d in ds]
            shown = {"clips": [{"label": f"Rodada {n}", "src": _uri("audio/wav", f)} for n, f in enumerate(files, 1)]}
        else:
            kind = "motion"
            shown = {"clips": [{**motion_media(d.sheet(pid)), "label": f"Rodada {n}"} for n, d in enumerate(ds, 1)]}
        options = [{"value": r, "label": r} for r in reasons]
        ask = {"id": "why", "text": "O que incomoda? Pode marcar mais de um.", "none": "Outro motivo", "options": options}
        items.append({"id": pid, "kind": kind, "label": label, "questions": [ask], "stack": pid == "scenery", "a": shown})
    intro = f"São {len(items)} telas com o que você recusou nas três rodadas. Marque o motivo. Se for outro, escreva em poucas palavras."
    return build_page({"id": session_id, "title": "O que incomoda nestas peças?", "intro": intro, "items": items})


STAGE_ONE = ("nara_idle", "scenery", "ui_icon_light", "ui_icon_dash", "ui_icon_lens", "ui_icon_key", "sfx_jump", "sfx_shot", "sfx_charged_shot")


def _looks(d: Delivery, tag: str = "", note: str = "") -> list[dict]:
    """Três telas com as seis peças visuais de uma entrega."""
    names = {p.id: p.label for p in PIECES}
    icons = [d.image(d.entry(i)["file"]) for i in STAGE_ONE[2:6]]
    row = np.concatenate([np.pad(i, ((8, 8), (8, 8), (0, 0))) for i in icons], 1)
    board = np.full((*row.shape[:2], 4), (74, 81, 96, 255), np.uint8)
    board[row[..., 3] > 0] = row[row[..., 3] > 0]
    screens = (
        ("nara", "motion", "Nara parada", STAGE_ONE[:1], {"clips": [{**motion_media(d.sheet("nara_idle")), "label": "Nara"}]}),
        ("scenery", "picture", "Cenário", STAGE_ONE[1:2], picture_media(flatten([d.layers()[k] for k in SCENERY_LAYERS]))),
        ("icons", "picture", "Ícones: tiro de luz, impulso, lente e chave do farol", STAGE_ONE[2:6], picture_media(board)),
    )
    return [_ask(tag + key, kind, label + note, ids, names, shown) for key, kind, label, ids, shown in screens]


def _ask(key: str, kind: str, label: str, ids: tuple, names: dict, shown: dict) -> dict:
    one = len(ids) == 1
    ask = {"id": "refused", "text": "Você aceitaria sem ajuste?" if one else "Qual destas você não aceitaria sem ajuste?", "none": "Aceito" if one else "Aceito todas", "options": [{"value": i, "label": "Não aceito" if one else names[i]} for i in ids]}
    return {"id": key, "kind": kind, "label": label, "questions": [ask], "stack": "scenery" in key, "a": shown}


def stage_one(looks: Path, sounds: Path, session_id: str) -> str:
    """As nove peças que a versão A não acertou em nenhuma rodada, feitas com o JJmeter."""
    s = Delivery(sounds)
    names = {p.id: p.label for p in PIECES}
    clips = [{"label": f"{names[i]} {n}", "src": _uri("audio/wav", (s.root / f).read_bytes())} for i in STAGE_ONE[6:] for n, f in enumerate(s.entry(i)["files"], 1)]
    items = [*_looks(Delivery(looks)), _ask("sfx", "sound", "Efeitos sonoros", STAGE_ONE[6:], names, {"clips": clips})]
    intro = "São 4 telas com as nove peças do JJmeter. Marque só o que você não usaria no jogo do jeito que está. Use fones."
    return build_page({"id": session_id, "title": "Você aceita estas nove peças?", "intro": intro, "items": items})


def looks_again(counted: Path, extra: Path, session_id: str) -> str:
    """Repetição das seis peças visuais: a rodada que conta e, depois, uma extra."""
    items = [*_looks(Delivery(counted), "r1-", " (rodada 1)"), *_looks(Delivery(extra), "r2-", " (rodada 2)")]
    intro = "São 6 telas: três da rodada que conta para a meta e três de uma rodada extra. Marque só o que você não usaria no jogo do jeito que está."
    return build_page({"id": session_id, "title": "Você aceita este visual?", "intro": intro, "items": items})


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
    st = sub.add_parser("stage")
    st.add_argument("out", type=Path)
    st.add_argument("looks", type=Path)
    st.add_argument("sounds", type=Path)
    st.add_argument("--id", required=True)
    lk = sub.add_parser("looks")
    lk.add_argument("out", type=Path)
    lk.add_argument("looks", type=Path, metavar="contada")
    lk.add_argument("sounds", type=Path, metavar="extra")
    lk.add_argument("--id", required=True)
    for name in ("build", "why"):
        b = sub.add_parser(name)
        b.add_argument("out", type=Path)
        b.add_argument("rounds", type=Path, nargs="+")
        b.add_argument("--id", required=True)
    t = sub.add_parser("tally")
    t.add_argument("--answers", type=Path, required=True)
    t.add_argument("--reports", type=Path, nargs="+", required=True)
    a = ap.parse_args(argv)
    if a.cmd in ("stage", "looks"):
        a.out.mkdir(parents=True, exist_ok=True)
        page = stage_one(a.looks, a.sounds, a.id) if a.cmd == "stage" else looks_again(a.looks, a.sounds, a.id)
        (a.out / "index.html").write_text(page, "utf-8")
        print(a.out / "index.html")
        return 0
    if a.cmd != "tally":
        page = {"build": build, "why": why}[a.cmd](a.rounds, a.id)
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "index.html").write_text(page, "utf-8")
        print(a.out / "index.html")
        return
    read = lambda p: json.loads(p.read_text("utf-8"))  # noqa: E731
    print(json.dumps(tally(read(a.answers)["answers"], [read(p)["eliminated"] for p in a.reports]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
