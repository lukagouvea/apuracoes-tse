"""Summary tables for the governor replays (errors at milestones and convergence).

Usage: python scripts/summarize_governors.py reports/governadores-20261125/historical
Writes marcos.csv (signed and absolute error per contest/method/milestone, plus the
simple partial) and convergencia.csv (first sampled fraction after which the error stays
below 1.0/0.5/0.25 pp) next to projections.parquet.
"""
import json
import sys
from pathlib import Path
import pandas as pd

MARKS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5]


def main(run):
    run = Path(run)
    p = pd.read_parquet(run / 'projections.parquet')
    meta = json.loads((run / 'run.json').read_text())
    rows = []
    for (year, uf, method), g in p.groupby(['year', 'uf', 'method']):
        g = g.sort_values('fraction_sections')
        for m in MARKS:
            # Last projection available at fraction <= m (step convention used in the panels).
            q = g[g.fraction_sections <= m + 1e-12]
            if q.empty:
                continue
            r = q.iloc[-1]
            rows.append({'year': year, 'uf': uf, 'method': method, 'mark': m, 'fraction_sections': r.fraction_sections,
                         'error_signed_pp': (r.share_a - r.final_share_a) * 100, 'error_pp': r.error_pp,
                         'partial_signed_pp': (r.baseline_share_a - r.final_share_a) * 100,
                         'partial_error_pp': r.baseline_error_pp})
    marks = pd.DataFrame(rows)
    marks.to_csv(run / 'marcos.csv', index=False)
    conv = [{'year': c['year'], 'uf': c['uf'], 'method': m, 'threshold_pp': float(e), 'fraction': f}
            for c in meta['contests'] for m, d in c['convergence'].items() for e, f in d.items()]
    pd.DataFrame(conv).to_csv(run / 'convergencia.csv', index=False)
    print(f'{run}: {marks[["year", "uf"]].drop_duplicates().shape[0]} contests')
    table = marks.pivot_table(index='mark', columns='method', values='error_pp', aggfunc='median')
    table['parcial'] = marks[marks.method.eq('poststrat')].groupby('mark').partial_error_pp.median()
    print('Median absolute error (pp) across contests\n', table.round(2).to_string())
    c = pd.DataFrame(conv)
    print('Median convergence fraction (contests that never converge count as 1.0)\n',
          c.fillna({'fraction': 1.0}).pivot_table(index='threshold_pp', columns='method', values='fraction', aggfunc='median').round(3).to_string())


if __name__ == '__main__':
    main(sys.argv[1])
