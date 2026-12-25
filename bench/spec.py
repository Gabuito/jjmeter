"""O que uma entrega contém e dentro de quais limites (protocolo da PoC, versão 2.1)."""

from dataclasses import dataclass

SAMPLE_RATE = 44_100
SCREEN = (320, 240)
SCENERY_SIZE = (960, 240)
SCENERY_LAYERS = ("far", "mid", "game")
ICON_SIZE = (16, 16)
GROUND_Y = 200
"""Linha do chão, em pixels da tela. A mesma da planta do trecho (web/stage.json)."""


@dataclass(frozen=True)
class Piece:
    id: str
    area: str
    label: str
    variations: int = 1


NARA = ("nara_idle", "nara_run", "nara_jump", "nara_dash", "nara_shoot", "nara_hurt")

PIECES = (
    Piece("nara_idle", "animation", "Nara parada"),
    Piece("nara_run", "animation", "Nara correndo"),
    Piece("nara_jump", "animation", "Nara saltando"),
    Piece("nara_dash", "animation", "Nara em impulso"),
    Piece("nara_shoot", "animation", "Nara atirando"),
    Piece("nara_hurt", "animation", "Nara levando dano"),
    Piece("craca_open", "animation", "Craca abrindo"),
    Piece("craca_shoot", "animation", "Craca atirando"),
    Piece("craca_break", "animation", "Craca quebrando"),
    Piece("scenery", "scenery", "Trecho de três telas"),
    Piece("fx_shot", "effect", "Tiro comum"),
    Piece("fx_charge", "effect", "Lanterna carregando"),
    Piece("fx_charged_shot", "effect", "Tiro carregado"),
    Piece("fx_explosion", "effect", "Explosão"),
    Piece("ui_oil_meter", "ui", "Medidor de óleo"),
    Piece("ui_icon_light", "ui", "Ícone de tiro de luz"),
    Piece("ui_icon_dash", "ui", "Ícone de impulso"),
    Piece("ui_icon_lens", "ui", "Ícone de lente"),
    Piece("ui_icon_key", "ui", "Ícone de chave do farol"),
    Piece("sfx_step", "sfx", "Passo no sal", 4),
    Piece("sfx_jump", "sfx", "Salto", 2),
    Piece("sfx_dash", "sfx", "Impulso", 2),
    Piece("sfx_shot", "sfx", "Tiro comum", 2),
    Piece("sfx_charged_shot", "sfx", "Tiro carregado", 2),
    Piece("sfx_craca_break", "sfx", "Craca quebrando", 2),
    Piece("bgm", "bgm", "Música de fase"),
)

BY_ID = {p.id: p for p in PIECES}
