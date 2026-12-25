"""Monta uma página de avaliação às cegas, autocontida, a partir de pares de sons, animações ou imagens.

A página recebe códigos sem significado e lados sorteados. O gabarito fica em um arquivo à parte,
que não deve ser enviado a quem avalia.
"""

import base64
import html
import io
import json
import random
from pathlib import Path

import numpy as np
from PIL import Image

from .delivery import Sheet

TEMPLATE = Path(__file__).parent / "web" / "review.html"


def _uri(kind: str, data: bytes) -> str:
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def png_bytes(img: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "PNG")
    return buf.getvalue()


def sound_media(wav: bytes) -> dict:
    return {"src": _uri("audio/wav", wav)}


def picture_media(img: np.ndarray) -> dict:
    return {"src": _uri("image/png", png_bytes(img))}


def motion_media(s: Sheet) -> dict:
    strip = np.concatenate(s.frames, axis=1)
    return {
        "src": _uri("image/png", png_bytes(strip)),
        "width": strip.shape[1],
        "height": strip.shape[0],
        "durations": list(s.durations_ms),
        "anchor": list(s.anchor),
        "speed": s.speed_px_s,
    }


def question(qid: str, text: str, *options: tuple[str, str]) -> dict:
    return {"id": qid, "text": text, "options": [{"value": v, "label": label} for v, label in options]}


def blind(items: list[dict], seed: int, prefix: str = "p") -> tuple[list[dict], dict]:
    """Sorteia ordem e lados. Cada item traz kind, label, questions, first, second, names e key.

    `names` diz o que é cada lado (por exemplo, "limpo" e "defeito"), e só vai para o gabarito.
    """
    rng = random.Random(seed)
    order = items[:]
    rng.shuffle(order)
    page, key = [], {}
    for i, it in enumerate(order, 1):
        code = f"{prefix}{i:02d}"
        flip = rng.random() < 0.5
        sides = [it["second"], it["first"]] if flip else [it["first"], it["second"]]
        names = list(reversed(it["names"])) if flip else list(it["names"])
        shown = {k: it[k] for k in ("kind", "label", "questions", "about", "stack") if k in it}
        page.append({"id": code, **shown, "a": sides[0], "b": sides[1]})
        key[code] = {**it["key"], "a": names[0], "b": names[1]}
    return page, key


def singles(items: list[dict], seed: int, prefix: str = "p") -> tuple[list[dict], dict]:
    """Sorteia a ordem de itens mostrados um a um. Cada item traz kind, label, questions, media e key."""
    order = items[:]
    random.Random(seed).shuffle(order)
    page, key = [], {}
    for i, it in enumerate(order, 1):
        code = f"{prefix}{i:02d}"
        page.append({"id": code, "kind": it["kind"], "label": it["label"], "questions": it["questions"], "a": it["media"]})
        key[code] = it["key"]
    return page, key


def build_page(session: dict) -> str:
    data = json.dumps(session, ensure_ascii=False).replace("<", "\\u003c")
    staged = any(it["kind"] == "stage" for it in session["items"])
    page = TEMPLATE.read_text("utf-8")
    page = page.replace("__TITLE__", html.escape(session["title"]))
    page = page.replace("__PLAYER__", (TEMPLATE.parent / "player.js").read_text("utf-8") if staged else "")
    return page.replace("__SESSION__", data)
