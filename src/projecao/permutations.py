"""Monte Carlo permutation null distribution for the simple partial's arrival-order error."""
import math
import numpy as np
import pandas as pd


def milestone_sizes(n_sections, milestones):
    """Distinct cumulative section counts at the requested milestones (same rule as experiment.evaluate)."""
    if n_sections <= 0:
        raise ValueError('n_sections must be positive')
    if not milestones or any(not 0 < float(m) <= 1 for m in milestones):
        raise ValueError('Milestones must be in (0, 1]')
    sizes, seen = [], set()
    for mark in sorted(set(milestones)):
        k = min(n_sections, max(1, math.ceil(mark * n_sections)))
        if k not in seen:
            seen.add(k)
            sizes.append(k)
    return np.asarray(sizes, dtype=np.int64)


def partial_mae_for_permutation(votes_a, valid_votes, truth, sizes, perm):
    """Mean absolute error (pp) of the simple partial over ``sizes`` for one permutation."""
    idx = sizes - 1
    cum_v = np.cumsum(valid_votes[perm], dtype=np.int64)[idx]
    cum_a = np.cumsum(votes_a[perm], dtype=np.int64)[idx]
    mask = cum_v > 0
    if not mask.any():
        raise ValueError('Permutation produced zero valid votes at all milestones')
    errors = np.abs(cum_a[mask] / cum_v[mask] - truth) * 100.0
    return float(np.mean(errors))


def permutation_null(sections, milestones, n_permutations=500, rng=None):
    """Simulate ``n_permutations`` random arrival orders and return the array of partial MAEs (pp)."""
    if n_permutations <= 0:
        raise ValueError('n_permutations must be positive')
    va = sections.votes_a.to_numpy(dtype=np.int64)
    vb = sections.votes_b.to_numpy(dtype=np.int64)
    vv = va + vb
    total = int(vv.sum())
    if total <= 0:
        raise ValueError('No valid votes in contest')
    truth = int(va.sum()) / total
    sizes = milestone_sizes(len(sections), milestones)
    rng = np.random.default_rng(rng)
    n = len(sections)
    maes = np.empty(n_permutations, dtype=np.float64)
    for b in range(n_permutations):
        maes[b] = partial_mae_for_permutation(va, vv, truth, sizes, rng.permutation(n))
    return maes


def summarize_contest_null(real_mae, perm_maes):
    """Summary quantiles and one-sided Monte Carlo p-value P(MAE_perm >= MAE_real)."""
    perm_maes = np.asarray(perm_maes, dtype=np.float64)
    if perm_maes.ndim != 1 or len(perm_maes) == 0:
        raise ValueError('perm_maes must be a nonempty 1D array')
    q025, q25, median, q75, q975 = np.quantile(perm_maes, [.025, .25, .5, .75, .975])
    exceedances = int(np.sum(perm_maes >= real_mae - 1e-12))
    return {
        'real_mae_1_50': float(real_mae),
        'perm_mean': float(np.mean(perm_maes)),
        'perm_sd': float(np.std(perm_maes, ddof=1)) if len(perm_maes) > 1 else 0.0,
        'perm_median': float(median),
        'perm_q025': float(q025),
        'perm_q25': float(q25),
        'perm_q75': float(q75),
        'perm_q975': float(q975),
        'perm_min': float(np.min(perm_maes)),
        'perm_max': float(np.max(perm_maes)),
        'n_permutations': int(len(perm_maes)),
        'exceedances': exceedances,
        'p_empirical': float((1 + exceedances) / (len(perm_maes) + 1)),
        'ratio_real_over_median': float(real_mae / median) if median > 0 else math.inf,
    }
