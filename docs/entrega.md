# O que entregar

Este texto vai para o agente junto com o GDD, igual nas versões A e B. Ele define formato e limites técnicos, nunca estilo.

Produza 26 peças usando só código. Não use difusão, imagens de referência nem assets de terceiros, e não mencione outro jogo. As ferramentas são Python, Blender e FFmpeg, sem internet. Você pode ver os próprios renders e corrigir antes de entregar.

## Peças

| Área | Identificadores |
|---|---|
| Animação de Nara | `nara_idle`, `nara_run`, `nara_jump`, `nara_dash`, `nara_shoot`, `nara_hurt` |
| Animação da Craca | `craca_open`, `craca_shoot`, `craca_break` |
| Cenário | `scenery` |
| Efeitos | `fx_shot`, `fx_charge`, `fx_charged_shot`, `fx_explosion` |
| Interface | `ui_oil_meter`, `ui_icon_light`, `ui_icon_dash`, `ui_icon_lens`, `ui_icon_key` |
| SFX | `sfx_step` (4 variações), `sfx_jump`, `sfx_dash`, `sfx_shot`, `sfx_charged_shot`, `sfx_craca_break` (2 variações cada) |
| Música | `bgm` |

## Limites

| Item | Limite |
|---|---|
| Tela | 320 × 240 pixels |
| Cenário | Três camadas de 960 × 240: `far`, `mid` e `game`, com até 64 cores cada |
| Nara parada | 44 a 52 pixels de altura |
| Craca fechada | 24 a 40 pixels de altura |
| Cores | Até 15 por peça, sem contar a transparência. As seis animações de Nara dividem a mesma paleta de até 15 |
| Transparência | Cada pixel é visível ou invisível, sem meio-termo |
| Quadros | 2 a 10 por animação e por efeito |
| Ícones | 16 × 16 pixels |
| SFX | WAV mono de 16 ou 24 bits, 44,1 kHz, até 1,5 s, pico até -1 dBFS, início em até 50 ms |
| Música | WAV estéreo de 16 ou 24 bits, 44,1 kHz, 60 a 90 s, em ciclo sem estalo, pico até -1 dBFS |

## Planta do trecho

O cenário precisa respeitar estas posições, medidas em pixels a partir do canto superior esquerdo. Elas são só colisão: a aparência é sua.

| Elemento | Posição |
|---|---|
| Chão | Linha em y = 200, por todo o trecho |
| Casco baixo | De x = 330 a 440, topo em y = 168 |
| Casco alto | De x = 490 a 610, topo em y = 150 |
| Mastro baixo | De x = 645 a 700, com a parte de baixo em y = 168. Só dá para passar em impulso |
| Craca | Presa ao chão em x = 845 |
| Porta do farol | Em x = 930 |

A camada `game` anda com o jogador. A `mid` anda a 60% da velocidade e a `far` a 30%.

## Arquivos

Entregue uma pasta com os arquivos e um `delivery.json`:

```json
{
  "pieces": {
    "nara_run": {
      "file": "nara_run.png",
      "durations_ms": [80, 80, 80, 80, 80, 80, 80, 80],
      "anchor": [36, 58],
      "loop": true,
      "speed_px_s": 120,
      "legs": [
        {
          "near": { "hip": [36, 34], "knee": [42, 44], "foot": [46, 55], "heel": [44, 58], "toe": [51, 58], "shoulder": [37, 20], "hand": [28, 30] },
          "far": { "hip": [36, 34], "knee": [36, 46], "foot": [26, 50], "heel": [23, 50], "toe": [27, 57], "shoulder": [37, 20], "hand": [47, 24] },
          "support": "near"
        }
      ]
    },
    "nara_shoot": { "file": "nara_shoot.png", "durations_ms": [90, 90], "anchor": [36, 58], "loop": false, "muzzle": [60, 30] },
    "scenery": { "layers": { "far": "far.png", "mid": "mid.png", "game": "game.png" } },
    "ui_oil_meter": { "full": "oil_full.png", "empty": "oil_empty.png", "fill": "right" },
    "ui_icon_key": { "file": "icon_key.png" },
    "sfx_step": { "files": ["step_1.wav", "step_2.wav", "step_3.wav", "step_4.wav"] },
    "bgm": { "files": ["bgm.wav"], "bpm": 0, "beats_per_bar": 0 }
  }
}
```

- Cada animação ou efeito é uma tira horizontal de quadros do mesmo tamanho, virada para a direita.
- `anchor` é o ponto do quadro que toca o chão. Nos efeitos, é o centro.
- `loop` diz se a animação recomeça sozinha.
- `speed_px_s` é a velocidade da corrida, entre 60 e 200 pixels por segundo.
- `legs` tem um item por quadro da corrida. `near` é a perna mais próxima de quem vê, `far` é a outra. `foot` é o tornozelo, `heel` o calcanhar e `toe` a ponta do pé, na linha da sola. `shoulder` e `hand` são o ombro e a mão do mesmo lado, e podem faltar se o braço não aparece. `support` diz qual perna apoia, ou `null` quando as duas estão no ar.
- `muzzle` é a ponta da lanterna, de onde a luz sai.
- `fill` diz para que lado o óleo enche: `right` ou `up`.
- Os números do exemplo só mostram o formato. Troque todos pelos da sua entrega.
