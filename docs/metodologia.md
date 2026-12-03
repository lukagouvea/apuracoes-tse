# Metodologia: convergência por percentual de urnas

Versão 4 · 25 de novembro de 2026 (versão 3: 7 de novembro). Esta é a metodologia vigente. A versão 4 acrescenta a ordem de 2018 por recebimento do BU, as disputas de governador (seção 9), o ajuste de hiperparâmetros e os testes estatísticos (seção 10) e a interpretabilidade (seção 11). Define a investigação do segundo turno com referência exclusivamente no primeiro turno do mesmo ano. Substitui a configuração incorreta que utilizava o segundo turno de eleições anteriores. Os PDFs originais são documentos de origem, não a especificação vigente.

**Pergunta:** qual percentual das seções precisamos observar para que a projeção se aproxime do resultado final e permaneça próxima dele?

O estudo compara pós-estratificação, regressão de swing e regressão hierárquica regularizada nos **segundos turnos presidenciais de 2018, 2022 e 2026** e, como extensão, nos 32 segundos turnos de governador desses anos; o gradient boosting entra como competidor não linear. O experimento completo está em [`notebooks/experimento.ipynb`](../notebooks/experimento.ipynb). A parcial simples dos votos observados serve de referência. O [guia interativo](../reports/metodos.html) explica os três métodos com exemplos fictícios; a [especificação](especificacao.md#4-os-três-métodos) detalha suas equações.

## 1. Recorte e histórico

| Pleito avaliado | Referência municipal | Ordem do replay |
|---|---|---|
| 2018 | Primeiro turno de 2018 | Recebimento do BU registrado por seção, no detalhe oficial (`DT_RECEBIMENTO_BU_HOR_TSE`). |
| 2022 | Primeiro turno de 2022 | Recebimento de BUs. |
| 2026 | Primeiro turno de 2026 | Recebimento de BUs. |

```mermaid
flowchart LR
    R18["2018 · 1º turno<br/>Referência"] --> E18["2018 · 2º turno<br/>Avaliação"]
    R22["2022 · 1º turno<br/>Referência"] --> E22["2022 · 2º turno<br/>Avaliação"]
    R26["2026 · 1º turno<br/>Referência"] --> E26["2026 · 2º turno<br/>Avaliação"]
    classDef evaluation fill:#ede9fe,stroke:#6c4c91,color:#20272b
    class E18,E22,E26 evaluation
```

Os três anos têm ordem por seção auditada com cobertura integral do universo baixado, permitindo testar os modelos com o mesmo avanço da apuração. 2006, 2010 e 2014 ficam somente no acervo e não alimentam os estimadores. Execuções que usaram eleições anteriores como referência estão identificadas como descartadas no acervo local fora do Git. A indisponibilidade de cronologia territorial de 2010/2014 deixa de bloquear este recorte.

O escopo executável está em [`configs/study.json`](../configs/study.json); as referências e os finalistas estão em [`configs/elections.json`](../configs/elections.json). CLI e API de experimentos recusam anos fora de 2018/2022/2026. Download e preparação continuam permitindo os anos do acervo, inclusive 2014.

## 2. Unidade de avanço

O eixo X é sempre o **percentual de urnas/seções reveladas no universo do dataset**:

$$
f_t = 100\frac{\text{seções reveladas até o snapshot }t}{\text{total de seções no dataset do pleito}}.
$$

Cada seção conta uma vez, independentemente da quantidade de votos. Seções com zero votos válidos continuam no denominador quando presentes na publicação. “Urnas” é o termo de apresentação; o identificador operacional é a chave de seção `uf, municipality, zone, section`. Seções ausentes da publicação não são inventadas. Horário identifica a ordem e os empates; não é o eixo de convergência.

Recomendamos uma grade de **1% a 100%, em passos de 1 ponto percentual**. Seções com o mesmo timestamp chegam juntas. Assim, a fração efetiva pode superar o marco pedido, e vários marcos podem corresponder ao mesmo snapshot; o avaliador remove repetições. As comparações usam a fração efetiva registrada, sem interpolação.

## 3. Replay e proteção contra informação futura

```mermaid
flowchart TB
    ORDER["Ordem oficial auditada"] --> REPLAY["Revelar seções até o próximo marco"]
    FULL["Votos finais por seção<br/>Acesso exclusivo do avaliador"] --> REPLAY
    REPLAY --> SNAP["Snapshot municipal<br/>Só votos já revelados"]
    HIST["Primeiro turno do mesmo ano<br/>Referência municipal completa"] --> METHODS["Três métodos + parcial simples"]
    SNAP --> METHODS
    METHODS --> SCORE["Erro em relação ao resultado final"]
    FULL --> SCORE
    SCORE --> NEXT["Próximo percentual de seções"]
    NEXT --> REPLAY
```

Os métodos recebem o mesmo snapshot municipal do segundo turno, primeiro turno completo do mesmo ano e universo estrutural atual, sem votos das seções pendentes. O resultado completo fica no avaliador, que calcula o erro depois da previsão. O denominador estrutural atual e as contagens de seções são conhecidos; votos futuros não entram nas covariáveis, no ajuste de comparecimento ou no treinamento.

A corresponde ao finalista do PT; B, ao outro finalista. A convenção é explícita e não pressupõe que B represente o mesmo partido entre anos. O histórico é agregado por código eleitoral municipal; municípios sem par recebem fallback estadual e, se necessário, nacional. Não há pareamento de seções entre eleições ou harmonização territorial adicional.

## 4. Estimadores e parâmetros

| Método | Preferência estimada nos votos pendentes |
|---|---|
| Pós-estratificação | Parcial municipal; sem válidos locais, parcial da UF, depois nacional e histórico antes do primeiro voto. |
| Swing | Histórico municipal + mudança aprendida por WLS nacional, com intercepto, proporção histórica e log do porte histórico. |
| Hierárquico | Mesmo WLS nacional, seguido de Ridge dos coeficientes região → nacional e UF → região. |

No município m, a preferência de referência é **pₘ = A₁ₘ / (A₁ₘ + B₁ₘ)**, com os mesmos dois finalistas do segundo turno. Os votos dos eliminados não entram nesse denominador. Essa é uma covariável, não uma previsão de transferência dos votos dos eliminados; o swing é aprendido a partir das parciais do segundo turno.

O porte histórico e a média de válidos por seção usam **todos os votos válidos presidenciais do primeiro turno**, inclusive de candidatos eliminados. O denominador de seções vem do universo próprio do primeiro turno, incluindo seções com zero válidos. Sem votos dos finalistas no município, a preferência recebe fallback estadual/nacional; o volume local conhecido é preservado, inclusive quando é zero. O volume só recebe fallback quando o município está ausente da referência.

Todos estimam o volume pendente com seções restantes do segundo turno × média de válidos por seção do primeiro turno × fator nacional de comparecimento. Somam os votos observados sem alterá-los. A parcial simples é a proporção de A entre os válidos revelados no mesmo snapshot.

Os parâmetros iniciais são fixos: λ região = 300.000, λ UF = 150.000 e λ comparecimento = 200.000 votos-equivalentes; λ nacional = 0 (ajuste nacional sem penalização, como na versão original). O ajuste desses valores está na seção 10. A CLI usa esses padrões; a API aceita `Config`. As covariáveis são padronizadas com informação histórica e estrutural. Os valores não foram calibrados e não devem ser escolhidos usando o resultado futuro do próprio pleito. Eventual calibração deve ser separada da avaliação e registrar protocolo e parâmetros, sem consultar o resultado final ou os votos ocultos do segundo turno alvo. A fonte da referência continua sendo exclusivamente o primeiro turno do próprio ano.

## 5. Erro e convergência sustentada

Para cada método e snapshot:

$$
e_t=100\left|\widehat p_{A,t}-p_A^{final}\right|.
$$

O erro é medido em **pontos percentuais**, usando apenas válidos dos dois finalistas. No segundo turno, o erro absoluto de B é igual ao de A. A parcial simples recebe a mesma métrica; fica nula quando não há válidos observados.

Para cada limite **ε ∈ {1,0; 0,5; 0,25} p.p.**, a convergência sustentada é o primeiro snapshot da grade a partir do qual todos os erros seguintes permanecem ≤ ε, incluindo o ponto de 100%.

```mermaid
flowchart LR
    A["30% das seções<br/>Erro acima de ε"] --> B["40% das seções<br/>Erro dentro de ε"]
    B --> C["Snapshots seguintes<br/>Todos dentro de ε"]
    C --> D["100% das seções<br/>Erro zero"]
    D --> R["Convergência observada: 40%<br/>Exemplo fictício"]
```

Entrar na faixa e sair depois não conta como convergência sustentada. A conclusão vale apenas na resolução dos snapshots calculados, sem garantir o comportamento entre eles. Se a grade não inclui 100%, não se deve descrevê-la como convergência até o fim. O endpoint dos modelos deve reproduzir os totais auditados, porque não restam votos a estimar. Esse acerto no endpoint é uma checagem, não evidência de antecipação útil.

A análise principal deve apresentar curvas de erro versus percentual efetivo por ano, linhas da parcial simples e os três limiares; depois, uma tabela de convergência por método/ano/limiar. Três pleitos permitem comparação descritiva, sem sustentar generalização ampla ou superioridade antes dos experimentos completos.

## 6. O que a cronologia permite afirmar

- **2018:** os votos finais de cada seção são revelados no horário de recebimento do BU registrado no detalhe oficial, o mesmo significado de 2022/2026. Até 07/11/2026 o replay usava a primeira totalização parcial (`DT_PRIM_TOT_PARCIAL_HOR_TSE`); a mediana entre os dois relógios é de 3 minutos e, a partir de 5% das seções, os erros mudam em centésimos de ponto. Não são recuperadas correções intermediárias ou o instante de publicação: em 2018 o TSE só divulgou parciais a partir das 19h de Brasília, quando cerca de 88% das seções já estavam totalizadas. Como a votação terminava às 17h locais, AC, AM, MS, MT, RO e RR não têm nenhuma seção recebida até cerca de 50% da apuração; esse viés de ordem explica o erro maior de 2018 (com ordem aleatória, os erros de 2018 ficam próximos dos de 2022/2026). Oito seções com data de 25/02/2019, somando 1.712 válidos, continuam no replay e no endpoint; não são cortadas para encerrar a curva na noite eleitoral.
- **2022/2026:** o replay usa recebimento de BUs. Recebimento não equivale a totalização nem a publicação ao público. Os resultados finais por seção não recompõem versões intermediárias dos votos.
- **Mesma escala, relógios diferentes:** comparar por percentual remove a duração da noite do eixo X, mas não elimina diferenças entre esses processos. Relate os resultados por pleito e explicite essa limitação.
- **Ordens simuladas:** servem para diagnóstico e sensibilidade, identificadas com modo e semente. Não substituem a comparação principal com ordem registrada.

O [HTML de apuração](../reports/apuracao.html) também exibe apenas os três anos e mantém o eixo percentual. Em 2018, ele usa a reconstrução por primeira totalização. Em 2022/2026, exibe históricos oficiais agregados de totalização, diferentes da ordem de recebimento usada no replay. Esses históricos preservam o denominador oficial de seções, que pode diferir do universo baixado; o último ponto publicado não é estendido artificialmente a 100%.

## 7. Reprodução e artefatos

```bash
# Preparar somente as referências dos três primeiros turnos já baixados.
./scripts/container.sh exec -T app /opt/venv/bin/python -m projecao prepare-reference

# Troque o ano por 2018, 2022 ou 2026 e escolha uma saída nova.
./scripts/container.sh run --rm experiment experiment --year 2018 --device cuda \
  --mode historical --grid-step .01 --output reports/estudo-v3-2018

# Regenerar as páginas independentes e seus manifestos.
./scripts/container.sh exec -T app /opt/venv/bin/python scripts/build_apuracao.py
./scripts/container.sh exec -T app /opt/venv/bin/python scripts/build_metodos.py
```

Cada nova execução registra a configuração `study`, ano, turno alvo (2), turno da referência (1), proveniência, parâmetros, modo, semente, dispositivo, versões e hashes em `run.json`. `projections.parquet`/CSV contêm projeções, parcial simples, frações efetivas, erros e tempos. `convergence.json` contém os limiares e resultados na grade amostrada. As pastas antigas não são reescritas e não passam a representar esta metodologia por mudança de documentação.

As validações em `reports/first-turn-reference-<ano>` usam 1%, 2%, 5%, 10% e 100%, com referência no primeiro turno e ordem histórica do segundo turno. Resultados das configurações anteriores não integram esta metodologia.

A [primeira análise em CPU](../index.html#resultados) já executou os três pleitos com parâmetros fixos: 0,1%, 0,2%, 0,5% e depois 1% a 100%, passo de 1 p.p. São 103 snapshots por método e ano, 927 projeções, mais a parcial simples nos mesmos snapshots. O painel apresenta erros, convergência e gráficos; os metadados das execuções ficam junto dos Parquets. É uma comparação descritiva inicial; calibração e análises de sensibilidade permanecem separadas. Consulte também as [instruções de reprodução](../index.html#reproduzir) e o [dicionário dos Parquets](dados.md).

## 8. Faixas experimentais de reamostragem

O [gráfico de parcial e projeção](../reports/projecoes.html), com 2018/2022/2026, acrescenta uma faixa aos estimadores existentes. Não altera as projeções pontuais, o primeiro turno de referência nem as métricas de convergência. A faixa difere da tolerância em torno do resultado final no painel de convergência: ela é calculada sem conhecer esse resultado. Os três anos usam recebimento de BUs; em 2018 ele vem do arquivo de detalhe por seção.

Para cada snapshot, 200 réplicas recebem pesos exponenciais por seção observada, normalizados dentro de cada município. O número de seções recebido por município fica fixo. Reajustam-se os mesmos modelos com os totais reponderados; os votos pendentes estimados variam, e os votos efetivamente observados são somados como constantes. Os quantis 5% e 95% formam intervalos pontuais condicionais; em 100% não restam votos pendentes.

A [base estatística](https://ngreifer.github.io/fwb/reference/fwb.html) é o bootstrap ponderado; a estratificação municipal e a separação entre ajuste e votos conhecidos são escolhas desta implementação. Não se trata de uma reprodução do modelo de incerteza do Mattecca.

**A cobertura eleitoral não está calibrada e foi baixa na avaliação retrospectiva.** As seções observadas não são uma amostra aleatória da eleição; a reamostragem não representa o erro sistemático dessa seleção nem perfis inteiramente ausentes. Municípios com uma única seção observada têm distribuição empírica local degenerada. Não se interpreta a massa de 90% entre quantis como 90% de chance de conter o resultado real, nem os intervalos como banda simultânea ou probabilidade de vitória. A cobertura retrospectiva por ano/método fica registrada sem alterar os limites; os snapshots dependentes não equivalem a eleições independentes.

## 9. Extensão: segundos turnos de governador

O protocolo é o mesmo: referência no 1º turno do próprio ano, só seções reveladas em cada snapshot, resultado final apenas no avaliador. São 32 disputas (14 em 2018, 12 em 2022, 6 em 2026), listadas em [`configs/governors.json`](../configs/governors.json).

| Elemento | Presidente | Governador |
|---|---|---|
| Unidade | Município | Município (DF: zona eleitoral) |
| Referência | 1º turno por seção, agregado por município | 1º turno por município e zona (`munzona`); seções do 1º turno pelo roster presidencial |
| Pós-estratificação | UF | Região geográfica imediata (IBGE 2017) |
| Hierárquico | Brasil → região → UF | Estado → região intermediária → região imediata |
| Penalidades | 300 mil, 150 mil, 200 mil votos | Mesmos valores × (válidos de governador no 1º turno ÷ válidos de presidente no 1º turno do ano) |
| Ordem | Recebimento do BU | A mesma ordem de recebimento do ano, restrita às seções da UF |

Dentro de um estado todas as seções fecham no mesmo fuso, então o problema de 2018 (UFs inteiras ausentes até metade da apuração) não se repete nas disputas estaduais. Em contrapartida, estados pequenos têm poucos municípios (RR 15, AP 16, AC 22): no início da apuração há pouquíssimos dados de treino, e a regressão do nível estadual, sem penalização, pode extrapolar muito (em RR 2018, o swing erra cerca de 25 p.p. com 1–5% das seções). As disputas do mesmo ano compartilham a ordem de chegada com a presidencial; para testes estatísticos, cada disputa é um bloco e o ano é um fator, não uma amostra independente.

A ordem aleatória (`--mode simulated`) é o controle: sem viés de ordem, a parcial simples já fica próxima do resultado e o ganho dos modelos vem da correção do viés.

## 10. Ajuste dos hiperparâmetros e testes estatísticos

**Hiperparâmetros.** As quatro penalidades são escritas como multiplicadores dos valores padrão, escalados pelo tamanho da disputa (válidos de governador no 1º turno ÷ válidos de presidente no 1º turno do ano; 1 para presidente):

| Penalidade | Valor | Grade de multiplicadores | Métodos |
|---|---|---|---|
| Comparecimento | m × 200 mil × escala | 0; 0,3; 1; 3; 10 | os três |
| Nacional/estadual (nova) | m × 150 mil × escala | 0; 0,1; 0,3; 1; 3; 10 | swing, hierárquico |
| Nível superior (região / região intermediária) | m × 300 mil × escala | 0,1; 0,3; 1; 3; 10 | hierárquico |
| Nível inferior (UF / região imediata) | m × 150 mil × escala | 0,1; 0,3; 1; 3; 10 | hierárquico |

A penalidade nacional é um Ridge do ajuste de topo em direção a swing zero (o resultado do 1º turno). Sem ela, com poucas unidades observadas, o ajuste de três coeficientes fica indeterminado e extrapola (RR 2018).

**Critério e seleção.** O critério é o erro absoluto médio nos snapshots de 1% a 50% das seções. Busca em grade completa (5 + 30 + 750 combinações) nas 32 disputas de governador, só na ordem real. A seleção deixa um ano de fora: para cada ano Y, escolhe a combinação com menor critério médio nas disputas dos outros dois anos (peso igual por disputa) e a aplica às disputas de Y, inclusive à eleição presidencial de Y, que nunca participa do ajuste. Assim nenhuma disputa é avaliada com parâmetros escolhidos usando o seu próprio resultado ou o de disputas da mesma noite de apuração.

**Boosting.** A profundidade e o número de árvores seguem o mesmo protocolo de um ano de fora. O ajuste usa o MAE de 1% a 50% das seções nas disputas estaduais dos outros dois anos. Com a configuração selecionada, o replay cobre a grade até 100% tanto para presidente quanto para governador. Isso inclui o Boosting nas comparações de convergência sustentada a 1,0, 0,5 e 0,25 p.p. [Notebook do experimento](../notebooks/experimento.ipynb)

**Testes.** A unidade é a disputa e a métrica é o MAE de 1% a 50%. Presidente (n = 3): Friedman exato por enumeração dos postos, com cinco abordagens na comparação ajustada e quatro na análise com penalidades iniciais. Com n = 3, o menor p bilateral possível nos testes pareados é 0,25. Governadores (n = 32): Friedman com W de Kendall, seguido de Wilcoxon pareado bilateral para todos os pares, com correção de Holm, correlação rank-biserial e mediana da diferença. Como disputas do mesmo ano compartilham a noite de apuração, a análise também calcula Friedman por ano e Friedman exato sobre as três médias anuais. Comandos e resultados no README e em `reports/ajuste-20261125/`.

## 11. Interpretabilidade e explicabilidade

Seguimos a distinção de Lipton (2018) e Rudin (2019). **Interpretabilidade** é a transparência do próprio modelo. **Explicabilidade** são técnicas aplicadas depois do ajuste para descrever um modelo opaco (Molnar, *Interpretable Machine Learning*).

| Modelo | Tipo | O que se lê |
|---|---|---|
| Parcial e pós-estratificação | Interpretável | A projeção é a soma dos votos apurados com proporção × volume pendente de cada estrato. |
| Swing | Interpretável | b0 (swing uniforme), b1 (efeito da preferência no 1º turno) e b2 (efeito do porte), em p.p. por desvio-padrão das covariáveis padronizadas. |
| Hierárquico | Interpretável | Os mesmos coeficientes por grupo, mais o peso dos dados próprios votos/(votos+λ). |
| Boosting | Explicação post-hoc | Dependência parcial por covariável (exata com profundidade 1), importância por permutação e dependência parcial conjunta. |

**Explicação local, independente do modelo.** Com votos observados A e V, parcial p = A/V, votos pendentes Rᵢ e proporção prevista sᵢ, vale exatamente P − p = Σᵢ Rᵢ(sᵢ − p)/(V + Σᵢ Rᵢ). Somando por estrato, obtém-se quanto cada região ou UF pendente contribui para a correção da parcial (`src/projecao/explain.py`).

O sinal de b0 e de b2 depende de qual finalista é A; b1 não depende. Nas disputas de governador, A é o finalista de menor número, então as figuras mostram |b0| e |b2|.

## Avaliação complementar da trajetória

A convergência sustentada permanece como critério de entrada definitiva nas tolerâncias de 1,0, 0,5 e 0,25 p.p. A avaliação complementar considera os trechos [1%,10%), [10%,30%) e [30%,100%) do percentual efetivo de seções apuradas.

Para uma fração apurada x, define-se P(x) como a última projeção registrada em um snapshot com fração menor ou igual a x. Não há interpolação linear nem extrapolação antes da primeira projeção. Se a grade não cobre o início, o trecho é indisponível. A convenção por degraus descreve a projeção disponível entre atualizações registradas; não reconstrói estimativas que não foram calculadas.

Se p é o resultado final, e(x) = 100 |P(x) − p| é o erro em p.p. Para o trecho [a,b):

- **Área do erro absoluto:** A = ∫[a,b) e(x) dx, em p.p. × fração de apuração.
- **Erro integrado médio:** A / (b − a), em p.p.
- **Permanência na faixa ε:** ∫[a,b) 1[e(x) ≤ ε] dx / (b − a). O painel apresenta esse valor em percentual do trecho para ε = 1,0; 0,5; 0,25 p.p.
- **Erro máximo:** maior e(x) vigente no trecho.
- **Variação total:** soma dos módulos dos saltos de P estritamente dentro do trecho, multiplicada por 100.
- **Amplitude:** 100 × (máximo P − mínimo P) entre os valores vigentes no trecho.

Os cálculos usam as larguras efetivas dos intervalos entre snapshots, recortadas pelos limites a e b. Snapshots concentrados no início não recebem peso desproporcional. O salto no início é excluído da variação: o valor inicial é a condição de partida. O valor após uma atualização no limite final torna-se a condição inicial do trecho seguinte, mas o salto nesse limite não entra na variação total de nenhum dos trechos. O endpoint de 100%, que reproduz o observado por construção, não entra nessas integrais nem na estabilidade.

Precisão, permanência e estabilidade são apresentadas separadamente. Uma projeção constante pode ter variação e amplitude zero e erro elevado. A variação total depende da resolução da grade; os trechos têm comprimentos diferentes. Essas medidas não substituem a convergência sustentada nem constituem probabilidades ou intervalos de confiança.

Os resultados ficam em `reports/convergencia/series.json`, em `elections.<ano>.trajectory_metrics.<metodo>`, e no HTML, com exportação CSV dos 27 registros (três trechos × três métodos × três anos). A implementação está em `projecao.results.trajectory_metrics`. Não há reajuste de modelos nesta etapa.

O painel apresenta gráficos de barras do erro integrado médio, permanência, erro máximo, variação total, amplitude e convergência sustentada. As escalas são específicas de cada métrica. A tolerância selecionada atualiza os gráficos de permanência e convergência. Na visualização de erro absoluto, o sombreamento representa a área do erro por degraus, sem representar incerteza.
