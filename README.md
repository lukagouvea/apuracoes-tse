# Projeção eleitoral — INF425

Projeção do **segundo turno** a partir de apurações parciais, conforme aumenta o **percentual de urnas/seções apuradas**. Compara a parcial simples com pós-estratificação, regressão de swing, regressão hierárquica regularizada e gradient boosting em **35 disputas**: presidente em 2018, 2022 e 2026 e os 32 segundos turnos de governador desses anos. Cada disputa usa exclusivamente o **primeiro turno do mesmo ano** como referência. O experimento completo está em [`notebooks/experimento.ipynb`](notebooks/experimento.ipynb).

| Presidente | Referência | Finalistas |
|---|---|---|
| 2018 · 2º turno | 2018 · 1º turno | Fernando Haddad / Jair Bolsonaro |
| 2022 · 2º turno | 2022 · 1º turno | Lula / Jair Bolsonaro |
| 2026 · 2º turno | 2026 · 1º turno | Lula / Flávio Bolsonaro |

As 32 disputas de governador estão em [`configs/governors.json`](configs/governors.json) (seção 5). O modelo recebe somente os votos revelados até cada snapshot. O final fica no avaliador, para calcular erro e convergência. Consulte a [metodologia](docs/metodologia.md) e a [especificação visual com Mermaid](docs/especificacao.md).

## Notebook do experimento

**[`notebooks/experimento.ipynb`](notebooks/experimento.ipynb) reúne o experimento completo:** dados, pré-processamento, análise exploratória, métodos, ajuste de hiperparâmetros, gradient boosting, avaliação, testes estatísticos, interpretabilidade, discussão e verificações de reprodutibilidade. O arquivo versionado já traz as saídas da última execução. Para executar de novo:

```bash
# No contêiner (serviço tools: 6 GiB de RAM); TSE_DATA_ROOT definido no .env
./scripts/cpu.sh -m jupyter nbconvert --to notebook --execute --inplace notebooks/experimento.ipynb

# Ou num Python 3.12 com as dependências fixadas
pip install -r requirements-reproduce.txt -r requirements-torch-cpu.txt -r notebooks/requirements.txt
TSE_DATA_ROOT=/caminho/dos/dados MODO_EXECUCAO=resultados jupyter nbconvert --to notebook --execute --inplace notebooks/experimento.ipynb
```

| `MODO_EXECUCAO` | O que faz | Tempo aproximado |
|---|---|---|
| `resultados` (padrão) | Lê os resultados versionados em `reports/`, recalcula a análise exploratória, o boosting e as figuras, e confere o boosting com o versionado. | 1–5 min |
| `replays` | Refaz todos os replays (λ iniciais e ajustados, ordem real e aleatória, interpretação) e confere cada projeção com os resultados versionados (tolerância de 1e-10). | 15–30 min |
| `completo` | Também refaz a busca em grade dos hiperparâmetros (`WORKERS` processos). | +1 h com 11 processos |

`PREPARAR_DADOS=1` baixa e prepara tudo a partir do TSE (cerca de 3,6 GB). As figuras do artigo são gravadas em `reports/figuras/`, e os recálculos em `reports/runs/notebook/` (ignorado pelo Git).

### Pacote de entrega (.zip)

```bash
python3 scripts/empacotar_entrega.py --artigo caminho/do/artigo.pdf --link-dados URL_DOS_BRUTOS
```

O comando gera `entrega/INF425_projecao_eleitoral.zip`, que fica fora do Git. Dentro dele vão:

- `codigo/`: o `git archive` do commit atual;
- `dados/processed/`: os dados preparados de 2018, 2022 e 2026 (cerca de 23 MB), acompanhados de `MANIFESTO.json` com os hashes;
- `dados/manifests/`: a procedência de cada arquivo do TSE (URL e SHA-256);
- `artigo.pdf`;
- `LEIAME.md`, com as instruções de execução.

Os brutos do TSE e os `votes.parquet` intermediários ficam de fora. O notebook roda nos modos `resultados` e `replays` só com `dados/processed/`: entre em `codigo/` e passe `TSE_DATA_ROOT=../dados`. Sem os zips brutos, a referência do 1º turno é conferida apenas pelo hash do Parquet.

### Material pronto para o artigo (`artigo/`)

```bash
./scripts/cpu.sh --read-only scripts/build_artigo.py
```

Gera em [`artigo/`](artigo/README.md) três figuras (PDF vetorial e PNG a 300 dpi), cinco tabelas (LaTeX e CSV) e os marcos de convergência por disputa. O gerador usa os resultados registrados em `reports/`. O [artigo compilado](artigo/artigo.pdf) e o código LaTeX estão no mesmo diretório.

## Abrir as páginas prontas

Abra [index.html](index.html), a página central do experimento, com acesso aos resultados, explicação dos métodos, implementação e reprodução. Ela e as quatro páginas abaixo funcionam offline, sem instalar Python nem baixar os dados.

| Página | Conteúdo |
|---|---|
| [Projeções com faixa sombreada](reports/projecoes.html) | Parcial, projeção e faixa experimental; hover/toque, três anos/modelos e exportação CSV/SVG. |
| [Convergência e estabilidade](reports/convergencia.html) | Trajetórias, erros, oscilações, marcos de 1%, 2%, 5% e 10% e métricas por trecho (erro integrado, permanência e estabilidade). |
| [Apuração dos candidatos](reports/apuracao.html) | Parciais de votação; eixo X sempre em percentual de seções. |
| [Guia dos métodos](reports/metodos.html) | Exemplos fictícios interativos e contas dos três estimadores. |

Mantenha as pastas de apoio de `reports/` junto dos HTMLs: elas contêm CSV/Parquet e figuras para download. Os dados para desenhar as curvas estão incorporados nas páginas.

**As faixas sombreadas são experimentais:** o bootstrap atual apresentou cobertura baixa e subestima fontes importantes de incerteza. Seus quantis 5–95% não representam uma margem eleitoral calibrada de 90%. Essa limitação e a cobertura observada aparecem no painel.

## O que está no Git

```text
notebooks/               # Notebook único do experimento (experimento.ipynb)
configs/                 # Anos, finalistas e protocolo
src/projecao/            # Download, preparação, auditoria e modelos
scripts/                 # Ambiente, reprodução e geradores dos HTMLs
tests/                   # Testes automatizados
templates/               # Fontes das páginas
reproducibility/         # Snapshot único com catálogos e hashes dos dados
reports/                 # Páginas e resultados selecionados
docs/                    # Metodologia, esquemas e especificação
```

Entram código, configurações, testes, três documentos técnicos, propostas originais, a página central, os quatro painéis e os arquivos que sustentam suas curvas. Os Parquets pequenos de **resultados** permitem conferir os números sem baixar novamente o dataset. Da comparação complementar com Mattecca, ficam o relatório, a figura e o CSV.

Os **ZIPs e Parquets de entrada do TSE**, imagens Docker, ambientes Python, `.env`, capturas de QA e execuções antigas descartadas ficam fora do Git. Arquivos auxiliares retirados nesta organização foram preservados localmente em .local-archive/2026-11-09-reduction/, fora do Git; o commit inicial também conserva o acervo anterior. Novas execuções podem ser gravadas em `reports/runs/`, que é ignorado.

## 1. Preparar o ambiente CPU

Requisitos: Docker Engine com Compose v2 e execução de imagens **Linux x86_64** (`linux/amd64`). A imagem usa Python **3.12.16**, Torch **2.12.0+cpu**, NumPy **2.4.4**, Pandas **3.0.3**, PyArrow **23.0.0** e Matplotlib **3.10.9**.

```bash
cp .env.example .env
# Edite TSE_DATA_ROOT no .env para apontar para seu SSD/disco de dados.
# O padrão desta máquina é /mnt/ssd1tb/inf425-tse.

./scripts/cpu.sh build
./scripts/cpu.sh --read-only -m unittest discover -s tests -v
```

[Dockerfile.cpu](Dockerfile.cpu) fixa a imagem Python por digest. [requirements-reproduce.txt](requirements-reproduce.txt) fixa as dependências; [requirements-torch-cpu.txt](requirements-torch-cpu.txt) contém URL e SHA-256 do wheel oficial do Torch CPU. A imagem construída foi validada com os 84 testes automatizados, com as 927 projeções (sem diferença numérica em relação às originais) e com a execução de ponta a ponta do notebook a partir do pacote de entrega.

[compose.cpu.yaml](compose.cpu.yaml) usa `runc`, não expõe GPU e limita os replays a duas CPUs, duas threads e 2 GiB de RAM. A preparação no serviço `tools` tem limite de 6 GiB de RAM e 8 GiB contando swap; recomenda-se uma máquina com pelo menos 8 GiB de RAM para essa etapa. O serviço `experiment` mantém o limite de 2 GiB. O wrapper aplica seu UID/GID. Dentro do container, o projeto está em `/workspace` e o dataset em `/data/tse`.

- `./scripts/cpu.sh ...`: executa Python com o dataset para escrita, para download/preparação.
- `./scripts/cpu.sh --read-only ...`: dataset somente para leitura, para experimentos/verificações.

## 2. Baixar os dados do TSE

O snapshot contém **65 ZIPs**, totalizando **2.518 GiB**, e cinco catálogos oficiais. Reserve **20 GiB livres** para dados, Parquets, ambiente e margem operacional. O downloader exige manter pelo menos **10 GiB livres** durante o download. Os CSVs são processados sem extração permanente no disco.

Em uma pasta de dataset **nova**, copie primeiro os catálogos congelados para utilizar as URLs registradas neste estudo.

```bash
# Rejeita manifestos locais diferentes; não sobrescreve um acervo existente.
./scripts/cpu.sh scripts/dataset_snapshot.py seed

# Votos dos dois turnos, resumo independente e históricos agregados.
./scripts/cpu.sh -m projecao download --years 2018 2022 2026 --kinds votes summary totals

# Fonte da cronologia de 2018.
./scripts/cpu.sh -m projecao download --years 2018 --kinds detail

# Ordem de recebimento dos BUs em 2022/2026.
./scripts/cpu.sh -m projecao download --years 2022 2026 --kinds bu

# Confere os arquivos com os hashes preservados no Git.
./scripts/cpu.sh --read-only scripts/dataset_snapshot.py verify
```

O [snapshot consolidado](reproducibility/tse-snapshot.json) preserva os 70 registros originais de catálogos e manifestos, com URLs, nomes, datas, tamanhos e SHA-256. As fontes são `dadosabertos.tse.jus.br` e `cdn.tse.jus.br`. O download passa por `.part`, verifica tamanho/formato/hash e reaproveita arquivos completos conferidos.

2018 não tem um ZIP de histórico nacional selecionado pelo catálogo; o comando pode informar essa indisponibilidade, pois sua curva usa o detalhe por seção. Se `verify` apontar diferença de hash, a fonte recebida mudou: preserve essa informação e não a trate como a mesma base dos resultados registrados.

Para um acervo já existente, execute somente `verify`; `seed` rejeita manifestos diferentes. Os demais anos continuam suportados no acervo do código, mas os experimentos atuais aceitam apenas 2018/2022/2026.

## 3. Preparar Parquet e auditar

```bash
./scripts/cpu.sh -m projecao prepare --years 2018 2022 2026
./scripts/cpu.sh -m projecao audit --years 2018 2022 2026

# Se a base já existia e falta apenas a referência do primeiro turno:
./scripts/cpu.sh -m projecao prepare-reference --years 2018 2022 2026
```

`prepare` lê em blocos, seleciona Presidente, preserva os dois turnos e prepara a referência do primeiro. `audit` confere os totais contra o resumo municipal independente e valida a cronologia: cobertura integral das seções do dataset, sem duplicatas ou horários inválidos.

```text
TSE_DATA_ROOT/
  raw/<ano>/{votes,summary,totals,bu,detail}/
  processed/<ano>/
    votes.parquet                 # Votos presidenciais dos dois turnos
    universe.parquet              # Identificadores das seções do segundo turno
    sections.parquet              # Votos A/B por seção do segundo turno
    first_turn_sections.parquet   # A/B/outros e todos os válidos do primeiro
    first_turn_reference.json     # Ano/turno, totais e hashes
    order.parquet                 # Ordem auditada do replay
    section_timing.parquet        # Em 2018: horários oficiais por seção
    preparation.json
    totals-check.json
    chronology.json
  manifests/
```

**A** é o finalista do PT; **B**, o outro finalista. A preferência municipal usa `A1/(A1+B1)`. O volume utiliza **todos os válidos do primeiro turno**, incluindo candidatos eliminados. O histórico é agregado por município, sem pareamento de seções entre turnos. Exterior e seções sem válidos permanecem no universo conforme os arquivos oficiais.

O [dicionário dos dados](docs/dados.md) detalha colunas, tipos, chaves e exemplos.

## 4. Repetir os experimentos

A grade contém **0,1%, 0,2%, 0,5% e 1%–100%**, passo de 1 ponto percentual: 103 snapshots × três modelos × três anos = **927 projeções**.

```bash
# Escolha uma saída ainda inexistente; os resultados registrados são preservados.
./scripts/cpu.sh --read-only scripts/reproduce.py \
  --output reports/runs/reproducao-01 \
  --compare-to reports/cpu-study-20261125
```

O script executa os três pleitos em CPU, exige os mesmos snapshots e compara as projeções com tolerância de `1e-10` na proporção de A. `reproduction.json` registra Torch, dispositivo, tempo, memória e diferenças. Tempos e metadados variam por máquina; a comparação é numérica.

Para executar um ano pela CLI:

```bash
# Cinco marcos: 1%, 2%, 5%, 10% e 100%.
./scripts/cpu.sh --read-only -m projecao experiment \
  --year 2022 --device cpu --mode historical \
  --output reports/runs/2022-curto

# Acrescentar uma grade de 1 ponto percentual.
./scripts/cpu.sh --read-only -m projecao experiment \
  --year 2022 --device cpu --mode historical --grid-step .01 \
  --output reports/runs/2022-grade

# Ordem aleatória, explicitamente simulada.
./scripts/cpu.sh --read-only -m projecao smoke \
  --year 2018 --device cpu --mode simulated --seed 42 \
  --output reports/runs/2018-simulado
```

`--milestones` recebe frações, como `.01 .02 .05 .1 1`. Seções com o mesmo horário entram juntas; o percentual efetivo pode ultrapassar o marco solicitado. O replay histórico não preenche lacunas com uma ordem artificial.

| Saída | Conteúdo |
|---|---|
| `projections.csv` / `projections.parquet` | Projeções A/B, parcial simples, erro, marco pedido/efetivo e tempo. |
| `run.json` | Anos/turnos, parâmetros, fontes, hashes, versões, dispositivo e cronologia. |
| `convergence.json` | Primeiro ponto após o qual o erro permanece abaixo de 1,0/0,5/0,25 p.p. |

**Cronologia:** os três anos usam recebimento de BUs; em 2018 ele vem do detalhe oficial por seção, incluindo oito registros tardios de fevereiro de 2019. A grade de 07/11 (`reports/cpu-study-20261107`), que usava a primeira totalização em 2018, fica preservada. Esses relógios diferem do instante de publicação das parciais ao público. A convergência vale na resolução da grade calculada.

## 5. Extensão: segundo turno de governador

Para aumentar o número de disputas avaliadas, o mesmo protocolo é aplicado aos **32 segundos turnos estaduais** de 2018 (14), 2022 (12) e 2026 (6). A lista, com os finalistas, está em [`configs/governors.json`](configs/governors.json). O finalista A é o de menor número de urna; o erro é simétrico.

| Ano | UFs |
|---|---|
| 2018 | AM, AP, DF, MG, MS, PA, RJ, RN, RO, RR, RS, SC, SE, SP |
| 2022 | AL, AM, BA, ES, MS, PB, PE, RO, RS, SC, SE, SP |
| 2026 | AC, AM, DF, ES, RN, TO |

Não há download novo: os votos do 2º turno vêm dos BUs (`bweb_2t_<UF>`), o 1º turno municipal vem de `votacao_candidato_munzona_<ano>`, e a ordem é a de recebimento do ano, porque um único BU por urna traz os dois cargos.

```bash
# Lista as disputas nos BUs (gera configs/governors.json, já versionado)
./scripts/cpu.sh -m projecao discover-governors
# Prepara as 32 disputas em processed/<ano>/governador/<UF>/ (~2 min)
./scripts/cpu.sh -m projecao prepare-governors
# Replay dos três métodos na grade de 1% (~3,5 min); --mode simulated usa ordem aleatória
./scripts/cpu.sh --read-only -m projecao experiment-governors --output reports/runs/governadores-01
python scripts/summarize_governors.py reports/runs/governadores-01
```

Cada preparação confere (1) os votos de presidente no mesmo arquivo de BU contra `sections.parquet` nacional e (2) os totais de governador contra o resumo oficial `munzona`. As 32 disputas conferem nas duas checagens. Diferenças em relação ao estudo presidencial:

- **Estratos:** pós-estratificação por região geográfica imediata do IBGE; hierárquico com estado → região intermediária → região imediata ([`configs/geografia_municipios.csv`](configs/geografia_municipios.csv), gerado por [`scripts/build_geografia.py`](scripts/build_geografia.py)).
- **DF:** tem um só município, então a unidade de estimação é a zona eleitoral.
- **Penalidades:** os valores padrão estão em votos; em cada disputa são multiplicados pela razão entre os válidos de governador no 1º turno e os válidos de presidente no 1º turno do ano. São valores iniciais, ainda não ajustados.

Resultados registrados: [`reports/governadores-20261125/historical`](reports/governadores-20261125/historical) (ordem real) e [`simulated-seed42`](reports/governadores-20261125/simulated-seed42) (ordem aleatória, controle), com `projections.parquet`, `run.json`, `marcos.csv` e `convergencia.csv`.

## 6. Ajuste dos hiperparâmetros e testes estatísticos

As penalidades (comparecimento, nacional/estadual, nível superior e inferior) são ajustadas por busca em grade nas 32 disputas de governador, com o critério de erro absoluto médio de 1% a 50% das seções, e escolhidas **deixando um ano de fora**: cada disputa, inclusive a eleição presidencial do ano, é avaliada com valores escolhidos sem usar nenhuma disputa daquele ano. Protocolo completo na [metodologia](docs/metodologia.md#10-ajuste-dos-hiperparâmetros-e-testes-estatísticos).

```bash
# Grade (785 combinações × 32 disputas; ~1h com 11 processos), seleção e replays ajustados
./scripts/cpu.sh --read-only -m projecao tune --output reports/runs/ajuste-01 --workers 11
# Testes: Friedman exato (presidente, n = 3); Friedman + Wilcoxon com Holm (governadores, n = 32)
python scripts/testes_estatisticos.py --tuned reports/runs/ajuste-01 --output reports/runs/ajuste-01/testes
```

Resultados registrados em [`reports/ajuste-20261125`](reports/ajuste-20261125): `grid.parquet` (critério por disputa/método/combinação), `selection.json` (escolha por ano deixado de fora), `governadores/` e `presidente/` (replays com os valores escolhidos) e [`testes/resumo.md`](reports/ajuste-20261125/testes/resumo.md).

Principais resultados (erro absoluto médio de 1% a 50%, λ ajustados):

O gradient boosting usa as mesmas covariáveis do swing. A profundidade e o número de árvores são escolhidos pelo MAE de 1% a 50%, deixando um ano de fora. O replay usa esses parâmetros até 100% das seções nas 35 disputas. O [notebook](notebooks/experimento.ipynb) recalcula e confere as projeções registradas em `reports/boosting-20261125/projections.parquet`. O script de testes usa os marcos de 1% a 50% e o [CSV de convergência por disputa](artigo/tabelas/convergencia_por_disputa.csv) registra a convergência sustentada até o fim.

- **Governadores (n = 32):** medianas de 2,16 p.p. (parcial), 1,12 (pós-estratificação), 0,65 (swing), 0,66 (hierárquico) e 0,77 (boosting). Friedman: p < 0,001 (W = 0,27). Com correção de Holm nos dez pares e nível de 1%, os quatro modelos tiveram MAE menor que a parcial (p ≤ 0,007), e o hierárquico teve MAE menor que a pós-estratificação (p = 0,009). As comparações entre swing, hierárquico e boosting tiveram p ajustado entre 0,078 e 0,295.
- **Nível conservador (médias anuais de governador, n = 3):** Friedman exato p < 0,001; o ranking global se repete nos três anos.
- **Presidente (n = 3):** o swing tem o menor erro nos três anos; Friedman exato com cinco abordagens p = 0,004. Comparações dois a dois são só descritivas.
- **Sensibilidade:** a penalidade de comparecimento quase não altera o erro (cerca de 10⁻⁴ p.p.). A penalidade nacional/estadual nova é a que importa: em RR 2018, com 1% das seções, o erro do swing cai de 26,1 para 0,8 p.p. Fora da amostra, o ajuste reduz o critério nos três anos para swing e hierárquico, mas a melhora por disputa não é significativa (Wilcoxon p = 0,64 e 0,40).

## 7. Interpretabilidade e explicabilidade

**Interpretabilidade** é intrínseca: o próprio modelo é legível. **Explicabilidade** é aplicada depois do ajuste, a um modelo opaco. Pós-estratificação, swing e hierárquico são interpretáveis. O boosting precisa de explicação post-hoc.

```bash
# Coeficientes, encolhimento e decomposição exata projeção − parcial (λ ajustados), ~4 min
python scripts/build_interpretabilidade.py --root /data/tse
```

Saída em [`reports/interpretabilidade-20261125`](reports/interpretabilidade-20261125): Parquets com os coeficientes de cada nível em todos os snapshots e com a contribuição de cada estrato pendente, além de quatro figuras. A explicação do boosting (dependência parcial comparada com a reta do swing, importância por permutação e dependência parcial conjunta) está na seção 9 de [`notebooks/experimento.ipynb`](notebooks/experimento.ipynb).

- **Swing (coeficientes nacionais, p.p. por desvio-padrão):** b1 é negativo nos três anos de presidente e em 31 das 32 disputas de governador aos 50%. A converge: cresce onde era fraco e cai onde era forte. Em 2018, b0 ≈ +6,6 (Haddad ganha em relação à sua fatia entre os finalistas no 1º turno) e b2 ≈ +2,4 (mais ganho em municípios grandes). Em 2022 e 2026, b2 fica perto de zero.
- **Hierárquico:** o desvio regional mais forte é o do Nordeste em 2018, +3,4 p.p. aos 50%, com peso 0,94 nos dados próprios. Em 2022 e 2026, os desvios ficam abaixo de 0,5 p.p.
- **Decomposição local:** aos 10% das seções, a correção sobre a parcial vem sobretudo do Nordeste ainda pendente: +6,8 p.p. em 2018, +5,2 em 2022 e +5,1 em 2026, parcialmente compensados por Sudeste e Sul.
- **Boosting:** aprende a mesma convergência do b1, em degraus. Em 2018 ignora o porte, que o swing usa.

## 8. Como usar e entender os modelos

Todos reajustam a projeção a cada snapshot. Os votos conhecidos ficam fixos; o modelo estima os votos pendentes e soma as parcelas.

| Método | Estimativa dos votos pendentes |
|---|---|
| `poststrat` — pós-estratificação | Preferência municipal observada; sem votos locais, recorre à UF e depois ao nível nacional. |
| `swing` | WLS nacional da mudança entre turnos: intercepto, preferência dos finalistas no primeiro turno e log do volume municipal de válidos. |
| `hierarchical` | Mesmas covariáveis, com ajuste nacional → região → UF e Ridge aproximando grupos com pouca evidência do nível superior. |

O volume pendente usa válidos históricos por seção e fator nacional de comparecimento suavizado. As penalizações iniciais são **300 mil** votos-equivalentes para região, **150 mil** para UF e **200 mil** para comparecimento. Estão em `Config`, sem calibração contra o resultado alvo. Matrizes sem posto completo usam pseudoinversa; proporções ficam em `[0,1]`.

A API é `predict(snapshot, history, Config(...))`, em [models.py](src/projecao/models.py). `make_history` recebe a referência do primeiro turno e os identificadores estruturais do segundo; `build_snapshot` agrega somente as seções reveladas. Em 100%, os modelos reproduzem o total observado. Não há pesquisas eleitorais externas no prior.

O [guia interativo](reports/metodos.html) explica os mecanismos com 858 estados fictícios. A [especificação](docs/especificacao.md) traz diagramas e equações; os exemplos didáticos não medem desempenho eleitoral.

## 9. Regenerar as páginas

A página central usa apenas arquivos do repositório: `python3 scripts/build_index.py`. Regere-a depois de atualizar resultados, configuração ou código dos modelos.

Os comandos usam dados auditados ou resultados registrados. Sobrescrevem as páginas e arquivos correspondentes; confira as alterações com Git.

```bash
./scripts/cpu.sh --read-only scripts/build_apuracao.py
./scripts/cpu.sh --read-only scripts/build_metodos.py
./scripts/cpu.sh --read-only scripts/build_convergencia.py
./scripts/cpu.sh --read-only scripts/build_projecoes.py --render-only

# Apresentar uma nova grade no painel de convergência:
./scripts/cpu.sh --read-only scripts/build_convergencia.py \
  --runs-root reports/runs/reproducao-01
```

O painel com faixas usa `reports/cpu-study-20261125`. Sem `--render-only`, o gerador utiliza/prepara o cache de 200 refits por snapshot; protocolo e hashes precisam coincidir. A [descrição dos intervalos](reports/projecoes/README.md) explica a reamostragem e a cobertura baixa. O final entra somente na avaliação retrospectiva das faixas.

## 10. Imagem GPU original

[compose.yaml](compose.yaml) e [scripts/container.sh](scripts/container.sh) preservam a imagem local do TCC:

```text
sha256:bddd3bf9b9e44eee13044ba2afe85a757c1e5009e94bfba5701facf600465c63
Python 3.11.15 · Torch 2.12.0.dev20260407+cu128 · CUDA 12.8 · RTX 5060/sm_120
```

É necessário ter essa imagem importada localmente, driver NVIDIA e NVIDIA Container Toolkit. O ID é local, não uma imagem pública que `docker pull` possa obter. Para repetir exatamente esse ambiente, obtenha a imagem original por `docker save`/`docker load`; o arquivo da imagem fica fora do Git. A alternativa CPU pública funciona sem esse artefato.

```bash
docker image inspect sha256:bddd3bf9b9e44eee13044ba2afe85a757c1e5009e94bfba5701facf600465c63
./scripts/container.sh setup
./scripts/container.sh up -d app
./scripts/container.sh run --rm experiment experiment \
  --year 2026 --device cuda --mode historical --grid-step .01 \
  --output reports/runs/2026-gpu
```

`setup` instala dependências em `TSE_DATA_ROOT/runtime/python`, sem substituir Torch. O serviço `experiment` monta o dataset somente para leitura. Para CPU com a GPU ocupada, use `scripts/cpu.sh`.

## 11. Conferências e referências

```bash
./scripts/cpu.sh --read-only -m unittest discover -s tests -v
./scripts/cpu.sh --read-only scripts/check_projecoes.py
```

Os testes cobrem dados, referências, fallback, seções sem válidos, matrizes singulares, ordem auditada, ausência de vazamento, endpoints e refits. As auditorias usam os Parquets e hashes registrados.

QA de navegador é opcional: exige Node.js, **Playwright 1.62.1** e Google Chrome em `/usr/bin/google-chrome`. Os verificadores desabilitam aceleração GPU.

```bash
npm install --no-save --package-lock=false playwright@1.62.1
node scripts/check_index.cjs
node scripts/check_metodos.cjs
node scripts/check_visuals.cjs --html-only
node scripts/check_convergencia.cjs
node scripts/check_projecoes.cjs
node scripts/check_projecoes_tooltip.cjs
```

- [Portal do TSE](https://dadosabertos.tse.jus.br/) e [snapshot consolidado](reproducibility/tse-snapshot.json).
- [Instalações oficiais anteriores do PyTorch](https://pytorch.org/get-started/previous-versions/), origem do ambiente CPU público.
- [Resultados em CPU](reports/convergencia.html) e [dicionário dos dados](docs/dados.md).
- [Comparação com Mattecca, 2022/2026](reports/mattecca-comparison-20261107/comparison.md): descritiva, com bases/grades diferentes e ressalva sobre horários de 2026.
- [Metodologia e cronologia](docs/metodologia.md), [proposta original](proposta_projeto.pdf) e [guia técnico](guia_tecnico.pdf).
- [Projeto de João Gallo](https://github.com/joaogallo/projecao-apuracao-eleicoes): referência conceitual; os modelos deste repositório são uma implementação própria.
