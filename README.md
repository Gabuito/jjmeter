# JJmeter

Um estúdio procedural para agentes de IA: assets de jogo feitos só com código, sem difusão.

O projeto está na fase de prova de conceito. Este repositório ainda não tem o JJmeter. Ele tem a **bancada de teste** (`bench/`), que compara às cegas o que um agente entrega sem o JJmeter (versão A) e com ele (versão B). A bancada é separada de propósito, para que o JJmeter não avalie a si mesmo.

## Partes

| Parte | O que faz |
|---|---|
| Medidor, `bench.report` | Mede formato, cor, movimento e som de uma entrega e diz quais peças são eliminadas |
| Calibração, `bench.calibration.build` | Gera pares com e sem defeito para conferir se o medidor concorda com uma pessoa |
| Montador, `bench.assemble` | Coloca qualquer entrega no mesmo trecho jogável |
| Avaliação, `bench.session` | Monta a página de comparação às cegas e conta os votos |

O formato que os agentes recebem está em [docs/entrega.md](docs/entrega.md). Os limites das medidas ficam em `bench/limits.json`. Eles vêm das calibrações e do ensaio, e estão congelados desde 25/12/2026, antes da primeira rodada.

## Como usar

Precisa de Python (testado no 3.13) e de FFmpeg. O Node só é usado em um dos testes.

```sh
pip install -r requirements.txt

python -m bench.placeholder deliveries/ensaio          # entrega de blocos, para testar a bancada
python -m bench.report deliveries/ensaio               # relatório de medidas
python -m bench.assemble deliveries/ensaio out/trecho.html
python -m bench.calibration.build out/calibracao       # primeira calibração, em pares
python -m bench.calibration.second out/calibracao2     # segunda, um item por vez
python -m bench.vices PASTA_DOS_MUNDOS out/ensaio     # o que o agente livre repete em bench/worlds
python -m bench.session build --round 1 --a PASTA_A --b PASTA_B --about mundo.txt --seed 1 out/rodada1
python -m bench.session tally --keys out/rodada1/key.json --answers respostas/*.json
python -m bench.acceptance build out/aceite PASTA_1 PASTA_2 PASTA_3 --id aceite   # quais peças a pessoa aceita sem ajuste

python -m pytest
```

`key.json` é o gabarito. Não o envie a quem vai avaliar.

## O que as medidas não fazem

- Nenhuma medida diz se algo é bonito ou marcante. Elas apontam defeitos, e quem julga são pessoas.
- As medidas de som não eliminam peças, porque ainda podem confundir textura com defeito. Um impulso feito de vento, por exemplo, aparece como chiado.
- A posição das pernas é informada por quem fez a animação. O medidor confere se há sprite naquele ponto, mas uma pessoa ainda precisa olhar uma amostra.
- Em música, o chiado só informa. No ensaio, a pessoa ouviu “som arenoso” em duas músicas com vassourinhas longas, e nenhuma medida separou as duas das outras.
- Passar nas medidas não quer dizer agradar. Na primeira calibração, sons sem defeito também incomodaram, porque eram puros demais.
- A amplitude da corrida (abertura, perna que fica para trás, giro do pé, braços) não elimina, porque um estilo pode pedir outra coisa.
- Os pares de calibração têm defeitos criados de propósito. Acertar neles não prova que o medidor acerta em sons e animações feitos por agentes.
