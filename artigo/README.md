# Figuras e tabelas do artigo

O [artigo compilado](artigo.pdf) e o [código LaTeX](latex/Relatorio_INF493/template.tex) incluem as figuras e tabelas abaixo. A avaliação cobre três segundos turnos presidenciais e 32 de governador, em 2018, 2022 e 2026.

| Item | Conteúdo | Largura no VGTC |
|---|---|---|
| [Figura 1](figuras/fig01_ordem_chegada.pdf) | MAE da parcial na ordem real vs. mediana e intervalo de 95% em 500 permutações aleatórias por disputa estadual | Uma coluna |
| [Figura 2](figuras/fig02_ganho_mae.pdf) | Redução pareada de MAE por disputa e modelo | Duas colunas |
| [Figura 3](figuras/fig03_convergencia_sustentada.pdf) | Trajetórias de Boosting e Swing na presidencial de 2022 e convergência acumulada das cinco abordagens nos estados | Duas colunas |
| [Tabela 1](tabelas/tab01_recorte.tex) | Disputas e seções avaliadas por ano e cargo ([CSV](tabelas/tab01_recorte.csv)) | Uma coluna |
| [Tabela 2](tabelas/tab05_hiperparametros.tex) | Espaço de busca e hiperparâmetros selecionados por dobra anual (*leave-one-year-out*) ([CSV](tabelas/tab05_hiperparametros.csv)) | Duas colunas |
| [Tabela 3](tabelas/tab02_resultados_presidenciais.tex) | MAE e convergência a 0,5 p.p. em cada segundo turno presidencial ([CSV](tabelas/tab02_resultados_presidenciais.csv)) | Duas colunas |
| [Tabela 4](tabelas/tab03_resultados_governadores.tex) | Medianas estaduais de MAE, letras dos testes a 1% e convergência a 1,0, 0,5 e 0,25 p.p. ([CSV](tabelas/tab03_resultados_governadores.csv)) | Uma coluna |
| [Tabela 5](tabelas/tab04_comparacao_estatistica.tex) | Dez comparações pareadas de MAE nas disputas estaduais, com Wilcoxon e correção de Holm ([CSV](tabelas/tab04_comparacao_estatistica.csv)) | Uma coluna |

As figuras foram desenhadas com 88 mm ou 181 mm de largura, de acordo com o template. Use os PDFs vetoriais no LaTeX e os PNGs de 300 dpi para prévia. As legendas ficam no LaTeX.

## Regenerar e compilar

Da raiz do repositório, com o ambiente Python do projeto e Matplotlib instalados:

```bash
python scripts/build_artigo.py
```

No ambiente Docker do projeto, use `./scripts/cpu.sh --read-only scripts/build_artigo.py`. O gerador usa os cinco Parquets em `reports/` identificados no [manifesto](MANIFESTO.json). A exportação dispensa o download dos dados brutos do TSE e o reajuste dos modelos.

Para compilar o rascunho:

```bash
cd artigo/latex/Relatorio_INF493
latexmk -pdf template.tex
```

## Dados das tabelas

- [Convergência por disputa](tabelas/convergencia_por_disputa.csv) das cinco abordagens nas três tolerâncias. Os marcos usam a fração efetiva de seções registrada no replay até 100%.
- [Testes estatísticos completos](../reports/ajuste-20261125/testes/resumo.md) com comparações pareadas, análise por ano e sensibilidade ao ajuste.
