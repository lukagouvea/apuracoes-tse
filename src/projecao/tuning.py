"""Hyperparameter tuning of the penalties with leave-one-year-out selection.

Penalties are expressed as *multipliers* of the presidential defaults, scaled by the
size of each contest (``penalty_scale`` = first-round valid votes of the contest /
national presidential first-round valid votes of the year; 1 for the presidency):

    lambda_turnout  = m_turnout  * 200_000 * scale
    lambda_national = m_national * 150_000 * scale   (new; 0 = original unpenalized top fit)
    lambda_region   = m_upper    * 300_000 * scale   (hierarchical only)
    lambda_uf       = m_lower    * 150_000 * scale   (hierarchical only)

Criterion: mean absolute error (pp) over the snapshots at 1%, 2%, ..., 50% of sections,
i.e. the average error during the first half of the count, where the methods differ.
Tuning uses only the 32 governor contests. For each held-out year Y, the multipliers
are the ones with the lowest mean criterion over the contests of the other two years
(each contest weighs the same); they are then applied to the contests of year Y,
including the presidential race of Y, which never enters the tuning.
"""
import itertools
import json
import os
from dataclasses import replace
from pathlib import Path
import numpy as np
import pandas as pd

BASE = {'turnout': 200_000., 'national': 150_000., 'upper': 300_000., 'lower': 150_000.}
GRID = {
    'turnout': [0., .3, 1., 3., 10.],
    'national': [0., .1, .3, 1., 3., 10.],
    'upper': [.1, .3, 1., 3., 10.],
    'lower': [.1, .3, 1., 3., 10.],
}
PARAMS = {'poststrat': ['turnout'], 'swing': ['turnout', 'national'],
          'hierarchical': ['turnout', 'national', 'upper', 'lower']}
DEFAULT = {'turnout': 1., 'national': 0., 'upper': 1., 'lower': 1.}
TUNING_MARKS = [round(i / 100, 2) for i in range(1, 51)]


def configs_for(method):
    names = PARAMS[method]
    return [dict(zip(names, values)) for values in itertools.product(*(GRID[n] for n in names))]


def make_config(method, multipliers, scale, device='cpu'):
    from .models import Config
    m = {**DEFAULT, **multipliers}
    return Config(method=method, device=device, lambda_turnout=m['turnout'] * BASE['turnout'] * scale,
                  lambda_national=m['national'] * BASE['national'] * scale,
                  lambda_region=m['upper'] * BASE['upper'] * scale, lambda_uf=m['lower'] * BASE['lower'] * scale)


def _snapshots(ordered, marks):
    """Observed-only snapshots at the milestones (same tie rule as experiment.evaluate)."""
    import math
    from .data import SECTION, build_snapshot
    batches = ordered.batch.to_numpy(); out = []; seen = set()
    for mark in sorted(set(marks)):
        k = min(len(ordered), max(1, math.ceil(mark * len(ordered))))
        end = int(np.searchsorted(batches, batches[k - 1], side='right'))
        if end in seen:
            continue
        seen.add(end)
        out.append((mark, end, build_snapshot(ordered.iloc[:end][SECTION + ['votes_a', 'votes_b']])))
    return out


def _governor_task(args):
    root, contest, method, configs = args
    import torch
    torch.set_num_threads(1)
    from .experiment import reveal_order
    from .governor import load_contest
    from .models import predict
    from .state_experiment import contest_history, penalty_scale
    sections, ref, order, meta = load_contest(root, contest['year'], contest['uf'])
    history = contest_history(sections, ref, meta)
    ordered = reveal_order(sections, order)
    truth = meta['final_share_a']
    snaps = _snapshots(ordered, TUNING_MARKS)
    scale = penalty_scale(root, contest['year'], meta)
    rows = []
    for multipliers in configs:
        cfg = make_config(method, multipliers, scale)
        errors = [abs(predict(s, history, cfg).share_a - truth) * 100 for _, _, s in snaps]
        rows.append({'year': contest['year'], 'uf': contest['uf'], 'method': method,
                     **{f'm_{k}': multipliers.get(k, DEFAULT[k]) for k in BASE},
                     'criterion': float(np.mean(errors)), 'snapshots': len(snaps),
                     'error_first10': float(np.mean([e for (m, _, _), e in zip(snaps, errors) if m <= .1]))})
    return rows


def grid_search(root, contests, output, workers=None):
    """Criterion for every contest x method x multiplier combination (parallel over contest/method)."""
    from multiprocessing import get_context
    output = Path(output)
    tasks = [(str(root), c, method, configs_for(method)) for c in contests for method in PARAMS]
    # Heavier tasks first for better load balance.
    tasks.sort(key=lambda t: -len(t[3]))
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    rows = []
    with get_context('spawn').Pool(workers) as pool:
        for i, part in enumerate(pool.imap_unordered(_governor_task, tasks), 1):
            rows.extend(part)
            print(f'[{i}/{len(tasks)}] {part[0]["year"]} {part[0]["uf"]} {part[0]["method"]}: '
                  f'{len(part)} configs', flush=True)
    grid = pd.DataFrame(rows).sort_values(['method', 'year', 'uf']).reset_index(drop=True)
    output.mkdir(parents=True, exist_ok=True)
    grid.to_parquet(output / 'grid.parquet', index=False, compression='zstd')
    return grid


def select(grid):
    """Leave-one-year-out choice of multipliers per method (mean criterion over training contests)."""
    keys = [f'm_{k}' for k in BASE]
    folds = []
    for method, g in grid.groupby('method'):
        default = {f'm_{k}': DEFAULT[k] for k in BASE}
        for year in sorted(g.year.unique()):
            train = g[g.year.ne(year)].groupby(keys).criterion.mean()
            test = g[g.year.eq(year)].groupby(keys).criterion.mean()
            best = train.idxmin()
            best = dict(zip(keys, best if isinstance(best, tuple) else (best,)))
            dkey = tuple(default[k] for k in keys)
            folds.append({'method': method, 'held_out_year': int(year),
                          'multipliers': {k[2:]: float(v) for k, v in best.items()},
                          'train_contests': int(g[g.year.ne(year)][['year', 'uf']].drop_duplicates().shape[0]),
                          'train_criterion_selected': float(train.min()),
                          'train_criterion_default': float(train.loc[dkey]),
                          'test_contests': int(g[g.year.eq(year)][['year', 'uf']].drop_duplicates().shape[0]),
                          'test_criterion_selected': float(test.loc[tuple(best[k] for k in keys)]),
                          'test_criterion_default': float(test.loc[dkey])})
    return folds


def fold_multipliers(folds, method, year):
    for f in folds:
        if f['method'] == method and f['held_out_year'] == year:
            return f['multipliers']
    raise KeyError((method, year))


def run_tuned_governors(root, contests, folds, output, marks):
    """Full-grid replay of each contest with the multipliers chosen without its year."""
    from .experiment import reveal_order, evaluate
    from .governor import load_contest
    from .state_experiment import contest_history, penalty_scale
    rows = []
    for c in contests:
        sections, ref, order, meta = load_contest(root, c['year'], c['uf'])
        history = contest_history(sections, ref, meta)
        ordered = reveal_order(sections, order)
        scale = penalty_scale(root, c['year'], meta)
        for method in PARAMS:
            mult = fold_multipliers(folds, method, c['year'])
            for r in evaluate(ordered, history, make_config(method, mult, scale), marks):
                r.update(year=c['year'], uf=c['uf'], office='Governador', turn=2, reference_turn=1,
                         mode='historical', unit=meta['unit'], penalty_scale=scale,
                         **{f'm_{k}': mult.get(k, DEFAULT[k]) for k in BASE})
                rows.append(r)
        print(f'tuned {c["year"]} {c["uf"]}', flush=True)
    frame = pd.DataFrame(rows)
    Path(output).mkdir(parents=True, exist_ok=True)
    frame.to_parquet(Path(output) / 'projections.parquet', index=False, compression='zstd')
    return frame


def run_tuned_presidential(root, years, folds, output, marks):
    """Presidential replay per year with the multipliers chosen on the other years' governor races."""
    from .data import SECTION, make_history, load_first_turn_reference
    from .experiment import reveal_order, evaluate, load_historical_order
    elections = json.loads((Path(__file__).resolve().parents[2] / 'configs' / 'elections.json').read_text())
    rows = []
    for year in years:
        cfg = elections[str(year)]
        ref, _ = load_first_turn_reference(root, year, (cfg['candidate_a'], cfg['candidate_b']))
        current = pd.read_parquet(Path(root) / 'processed' / str(year) / 'sections.parquet')
        history = make_history(ref, current[SECTION])
        order, _ = load_historical_order(root, year, current)
        ordered = reveal_order(current, order)
        for method in PARAMS:
            mult = fold_multipliers(folds, method, year)
            for r in evaluate(ordered, history, make_config(method, mult, 1.), marks):
                r.update(year=year, office='Presidente', turn=2, reference_turn=1, mode='historical',
                         **{f'm_{k}': mult.get(k, DEFAULT[k]) for k in BASE})
                rows.append(r)
        print(f'tuned presidential {year}', flush=True)
    frame = pd.DataFrame(rows)
    Path(output).mkdir(parents=True, exist_ok=True)
    frame.to_parquet(Path(output) / 'projections.parquet', index=False, compression='zstd')
    return frame
