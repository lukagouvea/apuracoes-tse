"""Interpretation of the linear estimators and model-agnostic local explanations.

Interpretability (intrinsic): the swing and hierarchical estimators are weighted linear
regressions of the change since the first round (swing) on three standardized
covariates, so their coefficients are read directly, in percentage points:

- b0: swing of a unit with average covariates (uniform swing);
- b1: change in swing per standard deviation of the first-round preference A1/(A1+B1)
      (negative = convergence: A grows where it was weak and falls where it was strong);
- b2: change in swing per standard deviation of log10 of the first-round valid votes
      (positive = larger places swing more toward A).

In the hierarchical estimator each group (region/UF, or IBGE intermediate/immediate
region) has its own coefficients, shrunk toward its parent. ``data_weight`` =
votes/(votes + lambda) summarizes how much the group relies on its own observed votes.

Explanation (local, model-agnostic): with observed votes A, V, observed partial p = A/V,
pending votes R_i and predicted share s_i per unit, the projection is
P = (A + sum s_i R_i) / (V + sum R_i), hence exactly

    P - p = sum_i R_i (s_i - p) / (V + sum R_i),

which attributes the correction of the projection over the partial to the pending units,
and is aggregated by stratum.
"""
import math
import numpy as np
import pandas as pd
from .data import SECTION, build_snapshot
from .models import predict

COEFS = ['b0', 'b1', 'b2']


def snapshots(ordered, marks):
    """Observed-only snapshots at the milestones, with the evaluator's tie rule."""
    batches = ordered.batch.to_numpy(); seen = set()
    for mark in sorted(set(marks)):
        k = min(len(ordered), max(1, math.ceil(mark * len(ordered))))
        end = int(np.searchsorted(batches, batches[k - 1], side='right'))
        if end in seen:
            continue
        seen.add(end)
        observed = ordered.iloc[:end][SECTION + ['votes_a', 'votes_b']]
        yield mark, end / len(ordered), build_snapshot(observed)


def coefficient_paths(ordered, history, config, marks):
    """Coefficients (pp per SD) of every level at every snapshot."""
    rows = []
    for mark, fraction, snap in snapshots(ordered, marks):
        d = {}
        predict(snap, history, config, details=d)
        if 'beta' not in d:
            raise ValueError('Coefficients exist only for swing and hierarchical')
        base = {'requested_fraction': mark, 'fraction_sections': fraction, 'method': config.method}
        rows.append({**base, 'level': 'national', 'group': 'all', 'parent': None,
                     **dict(zip(COEFS, np.array(d['beta']) * 100)), 'train_units': d['train_units'],
                     'train_votes': d['train_votes'], 'penalty': config.lambda_national,
                     'data_weight': d['train_votes'] / (d['train_votes'] + config.lambda_national)})
        for g in d['groups']:
            rows.append({**base, 'level': g['level'], 'group': str(g['group']), 'parent': g['parent'],
                         **dict(zip(COEFS, np.array(g['beta']) * 100)), 'train_units': g['train_units'],
                         'train_votes': g['train_votes'], 'penalty': g['penalty'],
                         'data_weight': g['train_votes'] / (g['train_votes'] + g['penalty']) if g['penalty'] > 0 else 1.})
    return pd.DataFrame(rows)


def contributions(ordered, history, config, marks, truth=None):
    """Exact attribution of projection - partial to the pending units, by stratum (both levels)."""
    rows = []
    for mark, fraction, snap in snapshots(ordered, marks):
        d = {}
        proj = predict(snap, history, config, details=d)
        u = d['units']; p = d['observed_a'] / d['observed_valid']
        denom = d['observed_valid'] + u.remaining.sum()
        u = u.assign(contribution=u.remaining * (u.share - p) / denom, pending_a=u.remaining * u.share)
        assert abs(u.contribution.sum() - (proj.share_a - p)) < 1e-9
        for level, col in [('upper', d['high']), ('lower', d['low'])]:
            g = u.groupby(col).agg(contribution=('contribution', 'sum'), remaining=('remaining', 'sum'),
                                   pending_a=('pending_a', 'sum')).reset_index().rename(columns={col: 'group'})
            g['pending_share_a'] = g.pending_a / g.remaining.where(g.remaining > 0)
            g['remaining_fraction'] = g.remaining / u.remaining.sum() if u.remaining.sum() > 0 else 0.
            g = g.assign(level=level, requested_fraction=mark, fraction_sections=fraction, method=config.method,
                         partial=p, projection=proj.share_a, correction=proj.share_a - p,
                         final=truth, contribution_pp=g.contribution * 100)
            rows.append(g.drop(columns=['pending_a', 'contribution']))
    return pd.concat(rows, ignore_index=True)
