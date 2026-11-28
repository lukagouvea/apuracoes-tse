"""Run B=500 random-order permutations per governor contest for the arrival-order control."""
import argparse
import os
import platform
from pathlib import Path
import numpy as np
import pandas as pd

from projecao.download import atomic_json, sha256
from projecao.experiment import code_hashes
from projecao.governor import load_contest, load_contests
from projecao.permutations import (
    milestone_sizes,
    partial_mae_for_permutation,
    permutation_null,
    summarize_contest_null,
)
from projecao.stats import contest_metrics
from projecao.tuning import TUNING_MARKS


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data-root', type=Path, default=Path(os.environ.get('TSE_DATA_ROOT', '/data/tse')))
    ap.add_argument('--real', type=Path, default=Path('reports/governadores-20261125/historical/projections.parquet'))
    ap.add_argument('--seed42-check', type=Path, default=Path('reports/governadores-20261125/simulated-seed42/projections.parquet'))
    ap.add_argument('--permutations', type=int, default=500)
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--output', type=Path, default=Path('reports/governadores-20261125/permutacoes-500'))
    args = ap.parse_args()

    contests = load_contests()
    real_metrics = contest_metrics(pd.read_parquet(args.real), ['year', 'uf']).set_index(['year', 'uf'])
    seed42_metrics = (
        contest_metrics(pd.read_parquet(args.seed42_check), ['year', 'uf']).set_index(['year', 'uf'])
        if args.seed42_check.exists() else None
    )

    streams = np.random.SeedSequence(args.seed).spawn(len(contests))
    replica_rows, summary_rows = [], []

    for contest, stream in zip(contests, streams):
        year, uf = contest['year'], contest['uf']
        sections, _, _, meta = load_contest(args.data_root, year, uf)

        if seed42_metrics is not None:
            va = sections.votes_a.to_numpy(dtype=np.int64)
            vv = va + sections.votes_b.to_numpy(dtype=np.int64)
            truth = int(va.sum()) / int(vv.sum())
            sizes = milestone_sizes(len(sections), TUNING_MARKS)
            check_mae = partial_mae_for_permutation(
                va, vv, truth, sizes, np.random.default_rng(42).permutation(len(sections)),
            )
            expected = float(seed42_metrics.loc[(year, uf), 'parcial__mae_1_50'])
            if not np.isclose(check_mae, expected, rtol=0, atol=1e-12):
                raise ValueError(f'{year} {uf}: seed=42 check {check_mae} != {expected}')

        maes = permutation_null(sections, TUNING_MARKS, n_permutations=args.permutations, rng=stream)
        real_mae = float(real_metrics.loc[(year, uf), 'parcial__mae_1_50'])
        stats_row = summarize_contest_null(real_mae, maes)
        summary_rows.append({
            'year': int(year),
            'uf': uf,
            'sections': int(meta['sections']),
            'sections_sha256': meta['sections_sha256'],
            **stats_row,
        })
        for idx, value in enumerate(maes):
            replica_rows.append({'year': int(year), 'uf': uf, 'replica': idx, 'mae_1_50': float(value)})
        print(f'{year} {uf}: real={real_mae:.3f} pp, perm_med={stats_row["perm_median"]:.3f} '
              f'[{stats_row["perm_q025"]:.3f}, {stats_row["perm_q975"]:.3f}], p={stats_row["p_empirical"]:.4f}',
              flush=True)

    replicas = pd.DataFrame(replica_rows)
    summary = pd.DataFrame(summary_rows).sort_values(['year', 'uf']).reset_index(drop=True)
    args.output.mkdir(parents=True, exist_ok=True)
    replicas.to_parquet(args.output / 'replicas.parquet', index=False, compression='zstd')
    summary.to_parquet(args.output / 'resumo.parquet', index=False, compression='zstd')
    summary.to_csv(args.output / 'resumo.csv', index=False)

    import importlib.metadata as md
    atomic_json(args.output / 'run.json', {
        'office': 'Governador',
        'turn': 2,
        'mode': 'permutation_null',
        'seed': args.seed,
        'seed_scheme': 'np.random.SeedSequence(seed).spawn(len(contests))',
        'n_permutations': args.permutations,
        'milestones': TUNING_MARKS,
        'n_contests': len(summary),
        'seed42_equivalence_verified': seed42_metrics is not None,
        'real_source': str(args.real),
        'real_source_sha256': sha256(args.real),
        'median_of_real_mae_pp': float(summary.real_mae_1_50.median()),
        'median_of_perm_medians_pp': float(summary.perm_median.median()),
        'median_of_ratios': float(summary.ratio_real_over_median.median()),
        'contests_real_above_perm_median': int((summary.real_mae_1_50 > summary.perm_median).sum()),
        'contests_real_above_perm_q975': int((summary.real_mae_1_50 > summary.perm_q975).sum()),
        'contests_real_above_perm_max': int((summary.real_mae_1_50 > summary.perm_max).sum()),
        'code_sha256': code_hashes(),
        'python': platform.python_version(),
        'packages': {n: md.version(n) for n in ['numpy', 'pandas', 'pyarrow']},
    })


if __name__ == '__main__':
    main()
