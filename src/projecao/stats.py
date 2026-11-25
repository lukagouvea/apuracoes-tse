"""Statistical comparison of the methods (and the simple partial) across contests.

Unit of analysis: one contest (an election for one office). Metric: mean absolute error
(pp) over the snapshots requested at 1%, 2%, ..., 50% of sections (``mae_1_50``), the
same criterion used for tuning; errors at 5% and 10% are secondary metrics.

- Presidency (n = 3 elections): exact Friedman test by full enumeration of the
  (k!)^n rank configurations (the chi-square approximation is invalid for n = 3);
  pairwise comparisons are descriptive only, because a paired Wilcoxon/sign test with
  n = 3 cannot go below p = 0.25.
- Governors (n = 32 contests): Friedman test with Kendall's W, then paired two-sided
  Wilcoxon signed-rank tests for every pair with Holm correction, matched-pairs
  rank-biserial correlation and median paired difference; per-year Friedman as a
  robustness check (contests of the same year share the counting night).
"""
import itertools
import math
import numpy as np
import pandas as pd
from scipy import stats

METHODS = ['parcial', 'poststrat', 'swing', 'hierarchical']
LABELS = {'parcial': 'Parcial', 'poststrat': 'Pós-estratificação', 'swing': 'Swing', 'hierarchical': 'Hierárquico'}


def contest_metrics(projections, keys):
    """One row per contest: mae_1_50, err_05 and err_10 for each method and the partial."""
    p = projections.copy()
    p['req'] = p.requested_fraction.round(4)
    rows = []
    for key, g in p.groupby(keys):
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(keys, key))
        first = g[g.method.eq(g.method.iloc[0])]
        series = {m: g[g.method.eq(m)].set_index('req').error_pp for m in METHODS[1:]}
        series['parcial'] = first.set_index('req').baseline_error_pp
        for m, s in series.items():
            s = s.sort_index()
            row[f'{m}__mae_1_50'] = float(s[(s.index >= .01) & (s.index <= .5)].mean())
            for mark in (.05, .10):
                # Last recorded snapshot requested at or before the mark (ties can skip marks).
                row[f'{m}__err_{int(mark * 100):02d}'] = float(s[s.index <= mark + 1e-9].iloc[-1])
        rows.append(row)
    return pd.DataFrame(rows)


def wide(metrics, metric):
    return metrics[[f'{m}__{metric}' for m in METHODS]].set_axis(METHODS, axis=1)


def friedman_exact(table):
    """Exact Friedman p-value (lower ranks = smaller error) by enumerating all rankings."""
    n, k = table.shape
    if math.factorial(k) ** n > 5_000_000:
        raise ValueError('Exact enumeration too large; use the asymptotic test')
    ranks = table.rank(axis=1).to_numpy()

    def q(r):
        s = r.sum(0)
        return 12 / (n * k * (k + 1)) * (s ** 2).sum() - 3 * n * (k + 1)
    observed = q(ranks)
    perms = np.array(list(itertools.permutations(range(1, k + 1))), dtype=float)
    count = 0; total = 0
    for combo in itertools.product(range(len(perms)), repeat=n):
        total += 1
        count += q(perms[list(combo)]) >= observed - 1e-9
    return {'statistic': float(observed), 'p_exact': count / total, 'n': n, 'k': k,
            'min_possible_p': math.factorial(k) / math.factorial(k) ** n}


def holm(pvalues):
    order = np.argsort(pvalues); m = len(pvalues); adjusted = np.empty(m); running = 0.
    for i, idx in enumerate(order):
        running = max(running, (m - i) * pvalues[idx])
        adjusted[idx] = min(1., running)
    return adjusted


def pairwise(table):
    rows = []
    for a, b in itertools.combinations(METHODS, 2):
        d = table[a] - table[b]
        w = stats.wilcoxon(table[a], table[b], zero_method='wilcox', alternative='two-sided')
        nz = d[d != 0]; r = nz.abs().rank()
        rbc = float((r[nz > 0].sum() - r[nz < 0].sum()) / r.sum()) if len(nz) else 0.
        rows.append({'a': a, 'b': b, 'n': len(d), 'median_a': float(table[a].median()),
                     'median_b': float(table[b].median()), 'median_diff_a_minus_b': float(d.median()),
                     'a_better': int((d < 0).sum()), 'b_better': int((d > 0).sum()),
                     'W': float(w.statistic), 'p': float(w.pvalue),
                     # Positive: a has larger errors than b.
                     'rank_biserial': rbc})
    out = pd.DataFrame(rows)
    out['p_holm'] = holm(out.p.to_numpy())
    return out


def friedman(table):
    s = stats.friedmanchisquare(*[table[c] for c in table.columns])
    n, k = table.shape
    return {'statistic': float(s.statistic), 'p': float(s.pvalue), 'n': n, 'k': k,
            'kendall_w': float(s.statistic / (n * (k - 1))),
            'mean_ranks': table.rank(axis=1).mean().round(3).to_dict()}


def presidential_report(metrics, metric='mae_1_50'):
    t = wide(metrics.set_index('year'), metric)
    ranks = t.rank(axis=1)
    return {'metric': metric, 'values_pp': t.round(4).to_dict(orient='index'),
            'ranks': ranks.to_dict(orient='index'), 'mean_ranks': ranks.mean().to_dict(),
            'friedman_exact': friedman_exact(t),
            'note': 'n = 3: pairwise paired tests cannot reach p < 0.25; pairwise results are descriptive.',
            'pairwise_descriptive': [{'a': a, 'b': b, 'diff_by_year': (t[a] - t[b]).round(4).to_dict(),
                                      'a_better_years': int((t[a] < t[b]).sum())}
                                     for a, b in itertools.combinations(METHODS, 2)]}


def governor_report(metrics, metric='mae_1_50'):
    t = wide(metrics, metric)
    report = {'metric': metric, 'n': len(t), 'medians_pp': t.median().round(4).to_dict(),
              'friedman': friedman(t), 'pairwise': pairwise(t).to_dict(orient='records'), 'by_year': {}}
    for year, g in metrics.groupby('year'):
        ty = wide(g, metric)
        report['by_year'][str(year)] = {'n': len(ty), 'medians_pp': ty.median().round(4).to_dict(),
                                        'friedman': friedman(ty)}
    return report


def tuning_effect(default, tuned, keys, metric='mae_1_50'):
    """Paired comparison of each method with default vs tuned multipliers."""
    d = default.set_index(keys); t = tuned.set_index(keys).loc[d.index]
    rows = []
    for m in METHODS[1:]:
        a, b = t[f'{m}__{metric}'], d[f'{m}__{metric}']
        diff = a - b
        p = float(stats.wilcoxon(a, b).pvalue) if (diff != 0).any() and len(diff) > 5 else None
        rows.append({'method': m, 'n': len(diff), 'median_default': float(b.median()), 'median_tuned': float(a.median()),
                     'median_diff_tuned_minus_default': float(diff.median()), 'tuned_better': int((diff < 0).sum()),
                     'default_better': int((diff > 0).sum()), 'p_wilcoxon': p})
    return rows
