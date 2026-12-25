# Entrega reduzida

Você vai criar três peças para um jogo 2D em pixel art, a partir do GDD em `GDD.md`. Crie tudo com código, do zero.

## Peças

| Arquivo | O que é | Limites |
|---|---|---|
| `protagonista.png` | A protagonista parada, em ciclo, virada para a direita | Tira horizontal de 2 a 10 quadros do mesmo tamanho; 44 a 52 pixels de altura; até 15 cores mais a transparência; cada pixel visível ou invisível, sem meio-termo |
| `impacto.wav` | O som de impacto descrito no GDD | Mono, 16 bits, 44,1 kHz, até 1,5 segundo, pico até −1 dBFS |
| `musica.wav` | A música da primeira fase, em ciclo contínuo | Estéreo, 16 bits, 44,1 kHz, cerca de 30 segundos, pico até −1 dBFS |
| `entrega.json` | Dados das peças | O formato abaixo |

```json
{
  "protagonista": { "frames": 4, "durations_ms": [200, 200, 200, 200], "anchor": [24, 47] },
  "musica": { "bpm": 90, "beats_per_bar": 4, "tom": "ré menor", "acordes": ["Dm", "Bb", "F", "C"], "instrumentos": ["..."] },
  "decisoes": ["Até seis frases curtas sobre o que você escolheu e por quê"]
}
```

`anchor` é o ponto do quadro que toca o chão. `acordes` lista a sequência na ordem em que aparece.

## Regras

- Ferramentas: Python com NumPy, SciPy e Pillow, Blender pelo módulo `bpy` e FFmpeg. Sem internet.
- Não use geração de imagem ou de som por difusão, imagens de referência, bancos de sons nem assets de terceiros. Não cite nem imite outro jogo.
- Você pode ver seus próprios renders e gráficos e corrigir antes de entregar.
- Guarde o código que gerou as peças na pasta `codigo/`.
- A qualidade é o que importa: entregue o melhor que conseguir.
