"""Statistical tests of the methods, with default and tuned penalties.

Usage:
  python scripts/testes_estatisticos.py \
      --default-presidential reports/cpu-study-20261125 \
      --default-governors reports/governadores-20261125/historical \
      --tuned reports/ajuste-20261125 --boosting reports/boosting-20261125 \
      --output reports/ajuste-20261125/testes

With --boosting (projections recorded from section 6 of notebooks/experimento.ipynb), the tuned
comparison has five approaches; the default-penalty comparison keeps four.

Writes testes.json (everything), metricas_presidente.csv, metricas_governadores.csv,
pares_governadores.csv and resumo.md (tables ready for the report).
"""
import argparse
import json
from pathlib import Path
import pandas as pd
from projecao.download import atomic_json
from projecao.stats import (LABELS, contest_metrics, governor_report, presidential_report,
                            tuning_effect, year_level_report)


def load_presidential(folder):
    folder = Path(folder)
    if (folder / 'projections.parquet').exists():
        return pd.read_parquet(folder / 'projections.parquet')
    return pd.concat([pd.read_parquet(p) for p in sorted(folder.glob('grid-*/projections.parquet'))], ignore_index=True)


def fmt(x, digits=2):
    return f'{x:.{digits}f}'.replace('.', ',')


def pvalue(p):
    return '< 0,001' if p < .001 else fmt(p, 3)


def markdown(results):
    lines = []
    for variant in ['tuned', 'default']:
        r = results[variant]; name = 'λ ajustados (deixando um ano de fora)' if variant == 'tuned' else 'λ padrão'
        lines.append(f'## {name}\n')
        pres = r['presidential']
        METHODS = list(next(iter(pres['values_pp'].values())).keys())
        lines.append('### Presidente (n = 3) · erro médio absoluto de 1% a 50% (p.p.)\n')
        lines.append('| Ano | ' + ' | '.join(LABELS[m] for m in METHODS) + ' |')
        lines.append('|---|' + '---|' * len(METHODS))
        for year, v in pres['values_pp'].items():
            lines.append(f'| {year} | ' + ' | '.join(fmt(v[m]) for m in METHODS) + ' |')
        lines.append('| Posto médio | ' + ' | '.join(fmt(pres['mean_ranks'][m]) for m in METHODS) + ' |')
        f = pres['friedman_exact']
        lines.append(f'\nFriedman exato: Q = {fmt(f["statistic"])}, p = {pvalue(f["p_exact"])} '
                     f'(menor p possível com n = 3: {fmt(f["min_possible_p"], 4)}). {pres["note"]}\n')
        gov = r['governors']
        lines.append('### Governadores (n = 32) · erro médio absoluto de 1% a 50% (p.p.)\n')
        fr = gov['friedman']
        lines.append('Medianas: ' + ', '.join(f'{LABELS[m]} {fmt(gov["medians_pp"][m])}' for m in METHODS) + '.')
        lines.append(f'Friedman: χ² = {fmt(fr["statistic"])}, p = {pvalue(fr["p"])}, W de Kendall = {fmt(fr["kendall_w"])}.\n')
        lines.append('| Comparação | Mediana da diferença (p.p.) | Melhor em | p | p (Holm) | r (rank-biserial) |')
        lines.append('|---|---|---|---|---|---|')
        for row in gov['pairwise']:
            lines.append(f'| {LABELS[row["a"]]} × {LABELS[row["b"]]} | {fmt(row["median_diff_a_minus_b"])} | '
                         f'{row["a_better"]} × {row["b_better"]} | {pvalue(row["p"])} | {pvalue(row["p_holm"])} | '
                         f'{fmt(row["rank_biserial"])} |')
        lines.append('\nPor ano (robustez):\n')
        lines.append('| Ano | n | ' + ' | '.join(LABELS[m] for m in METHODS) + ' | Friedman p |')
        lines.append('|---|---|' + '---|' * len(METHODS) + '---|')
        for year, v in gov['by_year'].items():
            lines.append(f'| {year} | {v["n"]} | ' + ' | '.join(fmt(v['medians_pp'][m]) for m in METHODS)
                         + f' | {pvalue(v["friedman"]["p"])} |')
        yl = r['governors_year_level']; fe = yl['friedman_exact']
        lines.append('\nNível conservador (média das disputas por ano, n = 3):\n')
        lines.append('| Ano | ' + ' | '.join(LABELS[m] for m in METHODS) + ' |')
        lines.append('|---|' + '---|' * len(METHODS))
        for year, v in yl['values_pp'].items():
            lines.append(f'| {year} | ' + ' | '.join(fmt(v[m]) for m in METHODS) + ' |')
        lines.append(f'\nFriedman exato: Q = {fmt(fe["statistic"])}, p = {pvalue(fe["p_exact"])} '
                     f'(menor p possível: {fe["min_possible_p"]:.1e}).')
        lines.append('')
    lines.append('## Efeito do ajuste (governadores, pareado por disputa)\n')
    lines.append('| Método | Mediana padrão | Mediana ajustada | Ajustado melhor em | p (Wilcoxon) |')
    lines.append('|---|---|---|---|---|')
    for row in results['tuning_effect_governors']:
        lines.append(f'| {LABELS[row["method"]]} | {fmt(row["median_default"])} | {fmt(row["median_tuned"])} | '
                     f'{row["tuned_better"]}/{row["n"]} | {pvalue(row["p_wilcoxon"]) if row["p_wilcoxon"] is not None else "—"} |')
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--default-presidential', type=Path, default=Path('reports/cpu-study-20261125'))
    ap.add_argument('--default-governors', type=Path, default=Path('reports/governadores-20261125/historical'))
    ap.add_argument('--tuned', type=Path, default=Path('reports/ajuste-20261125'))
    ap.add_argument('--boosting', type=Path, default=Path('reports/boosting-20261125'))
    ap.add_argument('--output', type=Path, default=Path('reports/ajuste-20261125/testes'))
    a = ap.parse_args()
    tuned_pres = load_presidential(a.tuned / 'presidente')
    tuned_gov = pd.read_parquet(a.tuned / 'governadores' / 'projections.parquet')
    boosting = a.boosting / 'projections.parquet'
    if boosting.exists():
        b = pd.read_parquet(boosting)
        cols = ['year', 'method', 'requested_fraction', 'error_pp']
        tuned_pres = pd.concat([tuned_pres, b[b.office.eq('Presidente')][cols]], ignore_index=True)
        tuned_gov = pd.concat([tuned_gov, b[b.office.eq('Governador')][cols + ['uf']]], ignore_index=True)
    data = {
        'default': (contest_metrics(load_presidential(a.default_presidential), ['year']),
                    contest_metrics(pd.read_parquet(a.default_governors / 'projections.parquet'), ['year', 'uf'])),
        'tuned': (contest_metrics(tuned_pres, ['year']), contest_metrics(tuned_gov, ['year', 'uf'])),
    }
    results = {'unit': 'contest', 'metric': 'mae_1_50: mean absolute error (pp) at 1%..50% of sections'}
    for variant, (pres, gov) in data.items():
        results[variant] = {'presidential': presidential_report(pres), 'governors': governor_report(gov),
                            'governors_year_level': year_level_report(gov),
                            'secondary': {m: {'presidential': presidential_report(pres, m)['friedman_exact'],
                                              'governors': governor_report(gov, m)['friedman']}
                                          for m in ['err_05', 'err_10']}}
    results['tuning_effect_governors'] = tuning_effect(data['default'][1], data['tuned'][1], ['year', 'uf'])
    results['tuning_effect_presidential'] = tuning_effect(data['default'][0], data['tuned'][0], ['year'])
    a.output.mkdir(parents=True, exist_ok=True)
    atomic_json(a.output / 'testes.json', results)
    for variant, (pres, gov) in data.items():
        pres.assign(variant=variant).to_csv(a.output / f'metricas_presidente_{variant}.csv', index=False)
        gov.assign(variant=variant).to_csv(a.output / f'metricas_governadores_{variant}.csv', index=False)
        pd.DataFrame(results[variant]['governors']['pairwise']).to_csv(a.output / f'pares_governadores_{variant}.csv', index=False)
    text = markdown(results)
    (a.output / 'resumo.md').write_text(text)
    print(text)


if __name__ == '__main__':
    main()
