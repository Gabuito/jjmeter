"""Segunda calibração: um item por vez, com pergunta absoluta.

Na primeira, a pergunta comparava dois lados, e "os dois incomodam" não dizia o quanto nem por quê.
Aqui cada item é julgado sozinho, e o gabarito guarda o que o medidor diria dele.

Uso: python -m bench.calibration.second out/calibracao2
     python -m bench.calibration.second out/calibracao2 --answers respostas.json
"""

import argparse
import json
from pathlib import Path

from ..delivery import read_wav, write_wav
from ..measure.motion import locomotion
from ..report import Report, feet, stride, texture
from ..review import build_page, motion_media, question, singles, sound_media
from . import gait, sounds

SESSION = "calibracao-2"
SEED = 2612

ANSWERS = (("yes", "Convence"), ("almost", "Quase"), ("no", "Não convence"))
SEE = question("convinces", "Este movimento convence?", *ANSWERS)
HEAR = question("convinces", "Este som convence?", *ANSWERS)

MOTIONS = [("run",), ("walk",), ("run", "fixed_foot"), ("run", "short_recovery"), ("run", "stiff_arms"), ("walk", "fixed_foot")]
GAIT_LABEL = {"run": "Corrida", "walk": "Caminhada"}


def clips() -> list[tuple]:
    hull = sounds.hull_step_2()
    return [
        ("hull", "Passo de bota em casco de metal", hull),
        ("note", "Nota da lanterna de vidro", sounds.lantern_note_2()),
        ("shot", "Tiro de luz", sounds.light_shot_2()),
        # Perto do limite de chiado: ajuda a saber se ele está no lugar certo.
        ("hull+hiss", "Passo de bota em casco de metal", sounds.with_hiss(hull, -29, 5, True)),
    ]


def outside(r: Report) -> list[str]:
    return [f"{c.measure}: {c.value} ({c.limit})" for c in r.checks if c.passed is False]


def judge_motion(sheet, name: str) -> list[str]:
    r, m = Report(), locomotion(sheet)
    feet(r, name, m)
    if name == "run":
        stride(r, name, m)
    return outside(r)


def judge_sound(x, rate) -> list[str]:
    r = Report()
    texture(r, "som", x, rate)
    return outside(r)


def build(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    seen, heard = [], []
    for name, *flaws in MOTIONS:
        s = gait.sheet(name, *flaws)
        key = {"item": "+".join([name, *flaws]), "outside": judge_motion(s, name)}
        seen.append({"kind": "motion", "label": GAIT_LABEL[name], "questions": [SEE], "media": motion_media(s), "key": key})
    for cid, label, x in clips():
        path = out / f"{cid}.wav"
        write_wav(path, sounds.match(x)[0])
        key = {"item": cid, "outside": judge_sound(*read_wav(path))}
        heard.append({"kind": "sound", "label": label, "questions": [HEAR], "media": sound_media(path.read_bytes()), "key": key})
    page_m, key_m = singles(seen, SEED, "m")
    page_s, key_s = singles(heard, SEED + 1, "s")
    session = {
        "id": SESSION,
        "title": "Isto convence?",
        "intro": (
            f"São {len(seen)} movimentos e {len(heard)} sons, um por vez. Use fones, se puder. "
            "O boneco é só um manequim: julgue o movimento, não o desenho."
        ),
        "items": page_m + page_s,
    }
    key = {**key_m, **key_s}
    (out / "index.html").write_text(build_page(session), "utf-8")
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2), "utf-8")
    return key


def compare(key: dict, answers: dict) -> list[str]:
    """Uma linha por item: a resposta da pessoa ao lado do que o medidor apontou."""
    labels = dict(ANSWERS)
    lines = []
    for code, k in key.items():
        said = answers.get(code, {}).get("values", {}).get("convinces")
        agree = "" if said is None else "de acordo" if (said == "yes") == (not k["outside"]) else "DISCORDAM"
        lines.append(f"{k['item']:<20} {labels.get(said, 'sem resposta'):<14} {agree:<10} {'; '.join(k['outside']) or 'medidor aprova'}")
    return lines


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Gera a segunda calibração do medidor.")
    ap.add_argument("out", type=Path)
    ap.add_argument("--answers", type=Path, help="respostas copiadas da página")
    a = ap.parse_args(argv)
    if a.answers:
        key = json.loads((a.out / "key.json").read_text("utf-8"))
        print("\n".join(compare(key, json.loads(a.answers.read_text("utf-8"))["answers"])))
        return
    key = build(a.out)
    print(f"{len(key)} itens em {a.out / 'index.html'}. O gabarito está em {a.out / 'key.json'}.")


if __name__ == "__main__":
    main()
