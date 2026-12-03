"""Gera as figuras e tabelas do artigo a partir dos replays registrados."""

import argparse
import hashlib
import json
import sys
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from projecao.models import convergence
from projecao.stats import contest_metrics, pairwise, wide

SOURCES = {
    'presidente': 'reports/ajuste-20261125/presidente/projections.parquet',
    'governador': 'reports/ajuste-20261125/governadores/projections.parquet',
    'boosting': 'reports/boosting-20261125/projections.parquet',
    'ordem_real': 'reports/governadores-20261125/historical/projections.parquet',
    'ordem_aleatoria': 'reports/governadores-20261125/permutacoes-500/resumo.parquet',
    'ordem_aleatoria_replicas': 'reports/governadores-20261125/permutacoes-500/replicas.parquet',
    'selecao_penalidades': 'reports/ajuste-20261125/selection.json',
    'selecao_boosting': 'reports/boosting-20261125/selection.json',
}

METHODS = {
    'parcial': ('Parcial simples', '#495462', (0, (3, 2))),
    'poststrat': ('Pós-estratificação', '#1b6493', (0, (5, 2, 1, 2))),
    'swing': ('Swing', '#aa461e', (0, (5, 2))),
    'hierarchical': ('Hierárquico', '#08725f', '-'),
    'boosting': ('Boosting', '#74488e', (0, (7, 2, 2, 2))),
}
INK = '#182c38'
MUTED = '#51626d'
GRID = '#dbe3e7'
TOLERANCE = .5
MAE_ALPHA = .01
TEXT_WIDTH = 7.125
COLUMN_WIDTH = (TEXT_WIDTH - .17) / 2


def pt(value, digits=1):
    return f'{value:.{digits}f}'.replace('.', ',')


def at_end(frame):
    return frame.loc[frame.method.eq('swing') & frame.fraction_sections.eq(1)]


def with_boosting(projections, boosting, keys):
    snapshots = ['requested_fraction', 'observed_sections', 'fraction_sections', 'final_share_a']
    reference = projections.loc[projections.method.eq('swing')]
    index = keys + ['requested_fraction']
    pairs = reference[keys + snapshots].merge(
        boosting[keys + snapshots], on=index, how='outer', validate='one_to_one', indicator=True,
    )
    if not pairs['_merge'].eq('both').all() or any(
        not np.allclose(pairs[f'{column}_x'], pairs[f'{column}_y'], rtol=0, atol=1e-12)
        for column in snapshots[1:]
    ):
        raise ValueError('O Boosting precisa usar os mesmos snapshots e resultados finais.')
    return pd.concat([projections, boosting], ignore_index=True)


def convergence_by_contest(president, governors):
    columns = ['year', 'uf', 'method', 'fraction_sections', 'error_pp']
    frame = pd.concat([president.assign(uf='BR'), governors], ignore_index=True)
    partial = frame.loc[frame.method.eq('swing')].assign(
        method='parcial', error_pp=lambda rows: rows.baseline_error_pp,
    )
    frame = pd.concat([frame[columns], partial[columns]], ignore_index=True)
    records = []
    for (year, uf, method), points in frame.groupby(['year', 'uf', 'method']):
        points = points.sort_values('fraction_sections')
        x, y = points.fraction_sections.tolist(), points.error_pp.tolist()
        if x[-1] != 1 or not np.isclose(y[-1], 0, rtol=0, atol=1e-9):
            raise ValueError(f'Falta um resultado final válido: {year} {uf} {method}.')
        office = 'Presidente' if uf == 'BR' else 'Governador'
        for limit in (1.0, TOLERANCE, .25):
            fraction = convergence(x, y, limit)
            records.append((office, year, uf, method, limit, 100 * fraction))
    return pd.DataFrame(
        records, columns=['cargo', 'ano', 'uf', 'metodo', 'tolerancia_pp', 'secoes_pct'],
    )


def save_figure(fig, folder, name):
    fig.savefig(folder / f'{name}.pdf', metadata={'CreationDate': None, 'ModDate': None})
    fig.savefig(folder / f'{name}.png', dpi=300)
    plt.close(fig)


def figure_arrival_order(real, random_summary, folder, tables_folder):
    cols = ['year', 'uf', 'perm_median', 'perm_q025', 'perm_q975', 'exceedances', 'p_empirical']
    pairs = real[['year', 'uf', 'parcial__mae_1_50']].merge(
        random_summary[cols], on=['year', 'uf'], how='outer', validate='one_to_one',
    )
    x, x_low, x_high, y = pairs.perm_median, pairs.perm_q025, pairs.perm_q975, pairs.parcial__mae_1_50
    if pairs.isna().any().any() or (min(x_low.min(), y.min()) <= 0):
        raise ValueError('O controle de ordem exige MAEs positivos das mesmas disputas.')
    pairs.rename(columns={'year': 'ano', 'parcial__mae_1_50': 'real_mae_1_50'}).to_csv(
        tables_folder / 'permutacoes_ordem_governadores.csv', index=False,
    )

    fig, ax = plt.subplots(figsize=(COLUMN_WIDTH, 3.15), layout='constrained')
    low, high = .8 * min(x_low.min(), y.min()), 1.25 * max(x_high.max(), y.max())
    ticks = [tick for tick in (.05, .1, .2, .5, 1, 2, 5, 10) if low < tick < high]
    ax.set(xscale='log', yscale='log', xlim=(low, high), ylim=(low, high),
           xlabel='MAE em 500 ordens aleatórias (p.p.)', ylabel='MAE na ordem real (p.p.)')
    ax.set_aspect('equal', adjustable='box')
    ax.set_xticks(ticks, labels=[f'{tick:g}'.replace('.', ',') for tick in ticks])
    ax.set_yticks(ticks, labels=[f'{tick:g}'.replace('.', ',') for tick in ticks])
    ax.minorticks_off()
    ax.grid(axis='both')
    ax.plot([low, high], [low, high], color=MUTED, lw=1, ls='--', zorder=2)
    ax.annotate('MAE igual', (.65, .65), xytext=(7, -7), textcoords='offset points',
                ha='left', va='top', color=MUTED, fontsize=9, rotation=45)
    ax.hlines(y, x_low, x_high, color=METHODS['parcial'][1], alpha=.42, linewidth=1.05, zorder=2.5)
    ax.scatter(x, y, s=27, color=METHODS['parcial'][1], alpha=.86,
               edgecolor='white', linewidth=.5, zorder=3)

    save_figure(fig, folder, 'fig01_ordem_chegada')


def figure_mae_gain(metrics, folder):
    keys = list(METHODS)[1:]
    gains = pd.DataFrame({
        method: metrics.parcial__mae_1_50 - metrics[f'{method}__mae_1_50'] for method in keys
    })
    fig, ax = plt.subplots(figsize=(TEXT_WIDTH, 2.43), layout='constrained')
    ax.set_axisbelow(True)
    ax.grid(axis='x')
    ax.axvline(0, color=MUTED, lw=1.2)
    rng = np.random.default_rng(42)
    offsets = rng.uniform(-.22, .22, size=len(gains))
    for row, method in enumerate(keys):
        _, color, _ = METHODS[method]
        values = gains[method]
        ax.scatter(values, row + offsets, s=27, color=color, alpha=.6,
                   edgecolors='white', linewidths=.45, zorder=3)
        ax.scatter(values.median(), row, marker='D', s=52, color=color,
                   edgecolors='white', linewidths=.8, zorder=4)
        ax.text(1.04, row, f'{values.gt(0).sum()}/{len(gains)}',
                transform=ax.get_yaxis_transform(), va='center', color=INK, fontweight='bold')
    xmin = np.floor(gains.min().min() - .15)
    xmax = np.ceil(gains.max().max() + .15)
    ax.set(xlim=(xmin, xmax), ylim=(len(keys) - .5, -.5),
           xlabel='MAE da parcial − MAE do modelo (p.p.)')
    ax.set_yticks(range(len(keys)), labels=[METHODS[method][0] for method in keys])
    ax.tick_params(axis='y', length=0)
    ax.spines['left'].set_visible(False)
    ax.text(0, 1.035, 'Piora', transform=ax.transAxes, color=MUTED, va='bottom')
    ax.text(1, 1.035, 'Melhora', transform=ax.transAxes, color=MUTED, va='bottom', ha='right')
    ax.text(1.04, 1.035, 'MAE menor', transform=ax.transAxes, color=MUTED, va='bottom')

    save_figure(fig, folder, 'fig02_ganho_mae')


def figure_convergence(president, results, folder):
    fig, (ax, counts) = plt.subplots(1, 2, figsize=(TEXT_WIDTH, 3.0), layout='constrained')
    fig.get_layout_engine().set(wspace=.07)
    trajectory = president.loc[president.year.eq(2022) & president.method.eq('boosting')].sort_values('fraction_sections')
    swing_traj = president.loc[president.year.eq(2022) & president.method.eq('swing')].sort_values('fraction_sections')
    x = 100 * trajectory.fraction_sections.to_numpy()
    y = trajectory.error_pp.to_numpy()
    xs = 100 * swing_traj.fraction_sections.to_numpy()
    ys = swing_traj.error_pp.to_numpy()
    first = np.flatnonzero(y <= TOLERANCE)[0]
    stable_x = float(results.loc[
        results.cargo.eq('Presidente') & results.ano.eq(2022)
        & results.metodo.eq('boosting') & results.tolerancia_pp.eq(TOLERANCE), 'secoes_pct',
    ].item())
    stable = int(np.searchsorted(x, stable_x))
    color = METHODS['boosting'][1]
    swing_color, swing_dash = METHODS['swing'][1], METHODS['swing'][2]

    ax.axhspan(0, TOLERANCE, color='#f2edf5', zorder=0)
    ax.axhline(TOLERANCE, color=MUTED, lw=1, ls=(0, (2, 2)), zorder=2)
    ax.step(xs, ys, where='post', color=swing_color, ls=swing_dash, lw=1.35, alpha=.9, zorder=2.8)
    ax.step(x, y, where='post', color=color, ls=METHODS['boosting'][2], lw=1.65, zorder=3)
    ax.scatter(x[[first, stable]], y[[first, stable]], s=29, facecolor=['white', color],
               edgecolor=color, linewidth=1.2, clip_on=False, zorder=4)
    for i, label, text_position in (
        (first, '1ª entrada (Boosting)', (6, .95)),
        (stable, 'Entrada definitiva', (56, .81)),
    ):
        ax.annotate(f'{label}\n{pt(x[i])}%', (x[i], y[i]),
                    xytext=text_position, color=INK, fontsize=8.8, linespacing=1.22,
                    arrowprops={'arrowstyle': '-', 'color': MUTED, 'lw': .85, 'shrinkB': 5})
    ax.set(title='A   Presidencial de 2022', ylabel='Erro absoluto (p.p.)',
           ylim=(0, max(1.12, y.max() * 1.08)))
    ax.set_yticks(np.arange(0, ax.get_ylim()[1], .5))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:g}'.replace('.', ',')))

    subset = results.loc[results.cargo.eq('Governador') & results.tolerancia_pp.eq(TOLERANCE)]
    groups = subset.groupby('metodo')
    for method in ('hierarchical', 'swing', 'boosting', 'poststrat', 'parcial'):
        name, line_color, dash = METHODS[method]
        fractions = np.sort(groups.get_group(method).secoes_pct)
        counts.step(np.r_[0, fractions, 100], np.r_[0, np.arange(1, len(fractions) + 1), len(fractions)],
                    where='post', label=name, color=line_color, ls=dash, lw=1.55, zorder=3)
    n = subset[['ano', 'uf']].drop_duplicates().shape[0]
    counts.set(title='B   Disputas de governador', ylabel='Disputas já convergidas', ylim=(0, n * 1.06))
    counts.set_yticks(np.linspace(0, n, 5, dtype=int))
    handles, labels = counts.get_legend_handles_labels()
    fig.legend(handles, labels, loc='outside lower center', ncols=5, frameon=False,
               handlelength=2.2, columnspacing=1.15)

    for panel in (ax, counts):
        panel.set(xlabel='Seções apuradas (%)', xlim=(0, 100), xticks=np.arange(0, 101, 20))
        panel.grid(axis='y')
    counts.set_xticks((0, 25, 50, 75, 100))
    counts.axvline(50, color=GRID, lw=.85, zorder=1)
    save_figure(fig, folder, 'fig03_convergencia_sustentada')


def table_scope(president, governors, folder):
    pres = at_end(president).groupby('year').observed_sections.agg(['size', 'sum'])
    gov = at_end(governors).groupby('year').observed_sections.agg(['size', 'sum'])
    table = pres.join(gov, lsuffix='_pres', rsuffix='_gov').reset_index()
    table.columns = ['ano', 'disputas_presidente', 'secoes_presidente', 'disputas_governador', 'secoes_governador']
    table.to_csv(folder / 'tab01_recorte.csv', index=False)
    rows = [
        ' & '.join([str(year), *(f'{value:,}'.replace(',', r'\,') for value in values)]) + r' \\'
        for year, *values in table.itertuples(index=False, name=None)
    ]
    latex = r"""% Gerado por scripts/build_artigo.py.
\begin{table}[t]
\centering
\caption{Disputas e seções avaliadas no segundo turno.}
\label{tab:recorte}
\setlength{\tabcolsep}{4pt}
\begin{tabular}{@{}lrrrr@{}}
\toprule
& \multicolumn{2}{c}{Presidente} & \multicolumn{2}{c}{Governador} \\
\cmidrule(lr){2-3}\cmidrule(lr){4-5}
Ano & Disputas & Seções & Disputas & Seções \\
\midrule
""" + '\n'.join(rows) + r"""
\bottomrule
\end{tabular}
\end{table}
"""
    (folder / 'tab01_recorte.tex').write_text(latex, encoding='utf-8')


def table_president(metrics, results, folder):
    columns = {f'{method}__mae_1_50': method for method in METHODS}
    mae = metrics.set_index('year')[list(columns)].rename(columns=columns)
    tidy = mae.rename_axis(index='ano', columns='metodo').stack().rename('mae_pp')
    stable = results.loc[results.cargo.eq('Presidente') & results.tolerancia_pp.eq(TOLERANCE)]
    stable = stable.set_index(['ano', 'metodo']).secoes_pct.rename('convergencia_05_pct')
    tidy.to_frame().join(stable).to_csv(folder / 'tab02_resultados_presidenciais.csv')
    rows = []
    for method, (label, _, _) in METHODS.items():
        error = [pt(value, 2) for value in mae[method]]
        fractions = [pt(stable.loc[(year, method)]) for year in mae.index]
        rows.append(' & '.join([label, *error, *fractions]) + r' \\')
    latex = r"""% Gerado por scripts/build_artigo.py.
\begin{table*}[t]
\centering
\caption{Resultados presidenciais por ano. O MAE resume os marcos de 1\% a 50\%.
A convergência indica a primeira fração de seções a partir da qual o erro fica
em até 0,5 p.p. em todos os snapshots restantes, até 100\% das seções.}
\label{tab:resultados-presidenciais}
\setlength{\tabcolsep}{10pt}
\begin{tabular}{@{}lrrrrrr@{}}
\toprule
& \multicolumn{3}{c}{MAE (p.p.)} & \multicolumn{3}{c}{Convergência (\% das seções)} \\
\cmidrule(lr){2-4}\cmidrule(lr){5-7}
Abordagem & 2018 & 2022 & 2026 & 2018 & 2022 & 2026 \\
\midrule
""" + '\n'.join(rows) + r"""
\bottomrule
\end{tabular}
\end{table*}
"""
    (folder / 'tab02_resultados_presidenciais.tex').write_text(latex, encoding='utf-8')


def mae_comparison_letters(medians, pairs):
    """Label maximal groups of methods that share no significant pairwise difference."""
    methods = medians.sort_values(kind='stable').index.tolist()
    significant = {
        frozenset((row.a, row.b)) for row in pairs.itertuples(index=False) if row.p_holm < MAE_ALPHA
    }
    groups = []
    for size in range(len(methods), 0, -1):
        for candidate in combinations(methods, size):
            group = frozenset(candidate)
            if any(group <= existing for existing in groups):
                continue
            if any(frozenset(pair) in significant for pair in combinations(candidate, 2)):
                continue
            groups.append(group)

    groups.sort(key=lambda group: tuple(i for i, method in enumerate(methods) if method in group))
    return {
        method: ''.join(chr(ord('A') + i) for i, group in enumerate(groups) if method in group)
        for method in methods
    }


def table_governors(metrics, results, pairs, folder):
    limits = {1.0: 'convergencia_10_pct', .5: 'convergencia_05_pct', .25: 'convergencia_025_pct'}
    mae = wide(metrics, 'mae_1_50').median().rename('mae_mediano_pp')
    governors = results.loc[results.cargo.eq('Governador')]
    convergence = governors.groupby(['metodo', 'tolerancia_pp']).secoes_pct.median().unstack()
    summary = mae.rename_axis('metodo').to_frame().join(convergence[list(limits)].rename(columns=limits))
    summary.insert(1, 'letras_mae', summary.index.map(mae_comparison_letters(mae, pairs)))
    summary = summary.sort_values(['letras_mae', 'mae_mediano_pp'])
    summary.to_csv(folder / 'tab03_resultados_governadores.csv')
    rows = [
        ' & '.join([METHODS[method][0], pt(error, 2), letters, *(pt(value) for value in fractions)]) + r' \\'
        for method, error, letters, *fractions in summary.itertuples()
    ]
    latex = r"""% Gerado por scripts/build_artigo.py.
\begin{table}[t]
\centering
\caption{Medianas nas 32 disputas estaduais. O MAE cobre os marcos de 1\% a 50\%.
As letras resumem as comparações pareadas do MAE pelo teste de Wilcoxon com correção de Holm.
Abordagens sem letras em comum diferem ao nível de """ + fmt_num(100 * MAE_ALPHA) + r"""\%.
As linhas são ordenadas pelas letras e, para letras iguais, pelo MAE mediano.
A convergência indica o percentual de seções a partir do qual o erro permanece dentro da tolerância até o fim.}
\label{tab:resultados-governadores}
\setlength{\tabcolsep}{2.5pt}
\begin{tabular}{@{}lrcrrr@{}}
\toprule
& & & \multicolumn{3}{c}{Convergência (\% das seções)} \\
\cmidrule(lr){4-6}
Abordagem & MAE (p.p.) & Letras & 1,0 p.p. & 0,5 p.p. & 0,25 p.p. \\
\midrule
""" + '\n'.join(rows) + r"""
\bottomrule
\end{tabular}
\end{table}
"""
    (folder / 'tab03_resultados_governadores.tex').write_text(latex, encoding='utf-8')


def table_pairwise(pairs, folder):
    pairs.to_csv(folder / 'tab04_comparacao_estatistica.csv', index=False)
    labels = {method: label for method, (label, _, _) in METHODS.items()}
    labels.update(parcial='Parcial', poststrat='Pós-estrat.')
    rows = []
    for row in pairs.itertuples(index=False):
        comparison = rf'{labels[row.a]} \(\times\) {labels[row.b]}'
        difference = pt(row.median_diff_a_minus_b, 2)
        if difference.startswith('-'):
            difference = r'\ensuremath{-}' + difference[1:]
        p = r'\textless{} 0,001' if row.p_holm < .001 else pt(row.p_holm, 3)
        if row.p_holm < MAE_ALPHA:
            p = rf'\textbf{{{p}}}'
        rows.append(' & '.join([comparison, difference, f'{row.a_better} / {row.b_better}', p]) + r' \\')
    alpha = fmt_num(MAE_ALPHA).replace(',', '{,}')
    latex = r"""% Gerado por scripts/build_artigo.py.
\begin{table}[t]
\centering
\caption{Wilcoxon bilateral para o MAE nas 32 disputas estaduais.
\(\Delta\) é a mediana das diferenças de MAE \(A-B\).
As contagens indicam quantas disputas tiveram MAE menor com \(A\) e com \(B\), nessa ordem.
Em negrito, \(p<""" + alpha + r"""\) após correção de Holm para os dez pares.}
\label{tab:comparacao-estatistica}
\setlength{\tabcolsep}{4pt}
\begin{tabular}{@{}lrrr@{}}
\toprule
Par (\(A\times B\)) & \(\Delta\) (p.p.) & Melhor em \(A/B\) & \(p\) (Holm) \\
\midrule
""" + '\n'.join(rows) + r"""
\bottomrule
\end{tabular}
\end{table}
"""
    (folder / 'tab04_comparacao_estatistica.tex').write_text(latex, encoding='utf-8')


def fmt_num(value):
    return str(int(value)) if float(value).is_integer() else str(value).replace('.', ',')


def table_hyperparameters(penalties_json, boosting_json, folder):
    folds = {(f['method'], f['held_out_year']): f['multipliers'] for f in penalties_json['folds']}
    b_folds = {c['year']: c for c in boosting_json['choices']}
    years = [2018, 2022, 2026]
    csv_rows, tex_rows = [], []

    specs = [
        ('poststrat', 'Pós-estrat.', r'\(m_t\)', 5, lambda m: fmt_num(m['turnout'])),
        ('swing', 'Swing', r'\((m_t, m_{\text{nac}})\)', 30,
         lambda m: f"({fmt_num(m['turnout'])}; {fmt_num(m['national'])})"),
        ('hierarchical', 'Hierárquico', r'\((m_t, m_{\text{nac}}, m_u, m_\ell)\)', 750,
         lambda m: f"({fmt_num(m['turnout'])}; {fmt_num(m['national'])}; {fmt_num(m['upper'])}; {fmt_num(m['lower'])})"),
    ]
    for key, label, params_tex, n_cfg, formatter in specs:
        chosen = [formatter(folds[(key, y)]) for y in years]
        csv_rows.append({'metodo': key, 'configs': n_cfg, **{f'ano_{y}': c for y, c in zip(years, chosen)}})
        tex_rows.append(' & '.join([label, params_tex, str(n_cfg), *chosen]) + r' \\')

    b_chosen = [f"({b_folds[y]['depth']}; {b_folds[y]['trees']})" for y in years]
    csv_rows.append({'metodo': 'boosting', 'configs': 4, **{f'ano_{y}': c for y, c in zip(years, b_chosen)}})
    tex_rows.append(' & '.join(['Boosting', r'\((d, K)\)', '4', *b_chosen]) + r' \\')

    pd.DataFrame(csv_rows).to_csv(folder / 'tab05_hiperparametros.csv', index=False)
    latex = r"""% Gerado por scripts/build_artigo.py.
\begin{table*}[t]
\centering
\caption{Espaço de busca e hiperparâmetros selecionados deixando um ano de fora (\textit{leave-one-year-out}) pelo menor MAE de 1\% a 50\% nas disputas estaduais dos outros dois anos. Grades: \(m_t \in \{0; 0{,}3; 1; 3; 10\}\), \(m_{\text{nac}} \in \{0; 0{,}1; 0{,}3; 1; 3; 10\}\), \(m_u, m_\ell \in \{0{,}1; 0{,}3; 1; 3; 10\}\), profundidade \(d \in \{1, 2\}\) e árvores \(K \in \{10, 30\}\) (taxa de aprendizado \(0{,}1\), mínimo de 5 unidades por folha e \(m_t = 1\)).}
\label{tab:hiperparametros}
\setlength{\tabcolsep}{7pt}
\begin{tabular}{@{}llrrrr@{}}
\toprule
& & & \multicolumn{3}{c}{Escolha para o ano avaliado} \\
\cmidrule(lr){4-6}
Modelo & Parâmetros otimizados & Grade & 2018 & 2022 & 2026 \\
\midrule
""" + '\n'.join(tex_rows) + r"""
\bottomrule
\end{tabular}
\end{table*}
"""
    (folder / 'tab05_hiperparametros.tex').write_text(latex, encoding='utf-8')


def sha256(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'artigo',
                        help='Diretório para as figuras, as tabelas e o manifesto.')
    args = parser.parse_args()

    parquet_keys = ['presidente', 'governador', 'boosting', 'ordem_real', 'ordem_aleatoria']
    data = {name: pd.read_parquet(ROOT / SOURCES[name]) for name in parquet_keys}
    penalties_json = json.loads((ROOT / SOURCES['selecao_penalidades']).read_text(encoding='utf-8'))
    boosting_json = json.loads((ROOT / SOURCES['selecao_boosting']).read_text(encoding='utf-8'))
    boost = data['boosting']
    pres = with_boosting(data['presidente'], boost.loc[boost.office.eq('Presidente')], ['year'])
    keys = ['year', 'uf']
    gov = with_boosting(data['governador'], boost.loc[boost.office.eq('Governador')], keys)
    m_pres = contest_metrics(pres, ['year'])
    m_gov = contest_metrics(gov, keys)
    pairs = pairwise(wide(m_gov, 'mae_1_50'))
    real = contest_metrics(data['ordem_real'], keys)
    random_summary = data['ordem_aleatoria']
    results = convergence_by_contest(pres, gov)

    plt.rcParams.update({
        'font.family': 'DejaVu Sans', 'font.size': 9.5, 'axes.labelsize': 9.5,
        'axes.titlesize': 10.5, 'axes.titleweight': 'bold', 'axes.titlelocation': 'left',
        'axes.spines.right': False, 'axes.spines.top': False, 'axes.linewidth': .7,
        'axes.edgecolor': MUTED, 'axes.labelcolor': INK, 'text.color': INK,
        'xtick.color': MUTED, 'ytick.color': MUTED, 'grid.color': GRID, 'grid.linewidth': .65,
        'axes.axisbelow': True, 'legend.fontsize': 9, 'pdf.fonttype': 42,
    })

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.build-artigo-', dir=args.output_dir) as directory:
        stage = Path(directory)
        figures, tables = stage / 'figuras', stage / 'tabelas'
        for folder in (figures, tables):
            folder.mkdir()
        figure_arrival_order(real, random_summary, figures, tables)
        figure_mae_gain(m_gov, figures)
        figure_convergence(pres, results, figures)
        table_scope(pres, gov, tables)
        table_president(m_pres, results, tables)
        table_governors(m_gov, results, pairs, tables)
        table_pairwise(pairs, tables)
        table_hyperparameters(penalties_json, boosting_json, tables)
        results.to_csv(tables / 'convergencia_por_disputa.csv', index=False)

        files = sorted(path.relative_to(stage) for path in stage.glob('*/*') if path.is_file())
        manifest = {
            'generator': str(Path(__file__).resolve().relative_to(ROOT)),
            'sources': {path: sha256(ROOT / path) for path in SOURCES.values()},
            'artifacts': {str(path): sha256(stage / path) for path in files},
        }
        for path in files:
            target = args.output_dir / path
            target.parent.mkdir(parents=True, exist_ok=True)
            (stage / path).replace(target)
        manifest_path = stage / 'MANIFESTO.json'
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        manifest_path.replace(args.output_dir / manifest_path.name)
    print(f'3 figuras e 5 tabelas geradas em {args.output_dir}')


if __name__ == '__main__':
    main()
