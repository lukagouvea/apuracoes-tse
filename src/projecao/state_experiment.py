"""Replay of the three methods on second-round governor contests.

Same protocol as the presidential study: only revealed sections enter each snapshot,
the final result stays in the evaluator. Differences, all recorded in ``run.json``:

- unit: municipality (zone in DF); strata: IBGE intermediate -> immediate regions
  (poststrat uses immediate regions; hierarchical shrinks state -> intermediate -> immediate);
- penalties: the presidential defaults are expressed in votes, so they are rescaled by
  (contest first-round valid votes / national presidential first-round valid votes of the
  same year), keeping the same relative strength. These are initial values, not tuned.
"""
import json
import platform
from dataclasses import replace
from pathlib import Path
import pandas as pd
from .data import SECTION, history_from_municipal
from .download import atomic_json, sha256
from .experiment import reveal_order, evaluate, code_hashes
from .governor import load_contest, strata
from .models import Config, convergence
from .study import load_study

METHODS = ['poststrat', 'swing', 'hierarchical']


def contest_history(sections, ref, meta):
    units = pd.concat([sections[['uf', 'municipality']], ref[['uf', 'municipality']]]).drop_duplicates()
    ref = ref.rename(columns={'votes_a': 'ref_a', 'votes_b': 'ref_b', 'valid_votes': 'ref_size'})
    return history_from_municipal(ref, sections[SECTION], strata(units, meta['uf'], meta['unit']))


def penalty_scale(root, year, meta):
    national = json.loads((Path(root) / 'processed' / str(year) / 'first_turn_reference.json').read_text())
    return meta['reference_valid_votes'] / national['valid_votes']


def run_contest(root, contest, marks, device='cpu', mode='historical', seed=42):
    year, uf = contest['year'], contest['uf']
    sections, ref, order, meta = load_contest(root, year, uf)
    for k in ['candidate_a', 'candidate_b', 'unit']:
        if meta[k] != contest[k]:
            raise ValueError(f'{year} {uf}: {k} differs between config and preparation')
    history = contest_history(sections, ref, meta)
    ordered = reveal_order(sections, order if mode == 'historical' else None, seed)
    scale = penalty_scale(root, year, meta)
    base = Config(device=device)
    rows, conv = [], {}
    for method in METHODS:
        cfg = replace(base, method=method, lambda_region=base.lambda_region * scale,
                      lambda_uf=base.lambda_uf * scale, lambda_turnout=base.lambda_turnout * scale)
        r = evaluate(ordered, history, cfg, marks)
        for x in r:
            x.update(year=year, uf=uf, office='Governador', turn=2, reference_turn=1, mode=mode,
                     unit=meta['unit'], penalty_scale=scale)
        rows.extend(r)
        conv[method] = {str(e): convergence([x['fraction_sections'] for x in r], [x['error_pp'] for x in r], e)
                        for e in load_study()['convergence_thresholds_pp']}
    info = {'year': year, 'uf': uf, 'unit': meta['unit'], 'sections': meta['sections'], 'units': meta['units'],
            'strata_upper': int(history.frame.upper.nunique()), 'strata_lower': int(history.frame.lower.nunique()),
            'penalty_scale': scale, 'final_share_a': meta['final_share_a'],
            'candidate_a': meta['candidate_a'], 'candidate_b': meta['candidate_b'],
            'name_a': meta['name_a'], 'name_b': meta['name_b'], 'convergence': conv,
            'sections_sha256': meta['sections_sha256'], 'reference_sha256': meta['reference_sha256'],
            'order_sha256': meta['order_sha256']}
    last = {m: [x for x in rows if x['method'] == m][-1]['error_pp'] for m in METHODS}
    print(f'{year} {uf} {mode}: {len(rows) // 3} snapshots, final errors '
          + ', '.join(f'{m}={e:.4f}' for m, e in last.items()), flush=True)
    return rows, info


def run_contests(root, contests, output, marks, device='cpu', mode='historical', seed=42):
    output = Path(output)
    if output.exists():
        raise ValueError(f'Output already exists: {output}; choose a new output path')
    all_rows, infos = [], []
    for contest in contests:
        rows, info = run_contest(root, contest, marks, device, mode, seed)
        all_rows.extend(rows); infos.append(info)
    output.mkdir(parents=True)
    frame = pd.DataFrame(all_rows)
    frame.to_parquet(output / 'projections.parquet', index=False, compression='zstd')
    import importlib.metadata as md
    import torch
    atomic_json(output / 'run.json', {
        'office': 'Governador', 'turn': 2, 'reference_turn': 1, 'mode': mode, 'seed': seed, 'device': device,
        'milestones': marks, 'methods': METHODS, 'defaults': Config().__dict__,
        'penalties': 'Presidential defaults multiplied by penalty_scale per contest (relative strength kept; not tuned).',
        'strata': 'IBGE 2017 intermediate (upper) and immediate (lower) regions; DF: zones as units, one stratum.',
        'study': load_study(), 'contests': infos, 'code_sha256': code_hashes(),
        'geography_sha256': sha256(Path(__file__).resolve().parents[2] / 'configs' / 'geografia_municipios.csv'),
        'python': platform.python_version(),
        'packages': {n: md.version(n) for n in ['torch', 'numpy', 'pandas', 'pyarrow']},
        'torch': torch.__version__})
    return all_rows
