"""Exploratory statistics of the races (uses final results: descriptive only, never fed to the models)."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from .models import KEY


def municipal_swing(race):
    """Per unit: first-round preference, final second-round share of A, swing and weight (valid votes)."""
    h = race.history.frame
    f = race.sections.groupby(KEY)[['votes_a', 'votes_b']].sum().reset_index()
    f = h.merge(f, on=KEY, how='inner')
    f = f[f.matched & ((f.votes_a + f.votes_b) > 0)].copy()
    f['valid'] = f.votes_a + f.votes_b
    f['share_a'] = f.votes_a / f.valid
    f['swing'] = f.share_a - f.ref_share
    return f


def _wsd(v, w):
    return float(np.sqrt(np.average((v - np.average(v, weights=w)) ** 2, weights=w)))


def first_round_concentration(root, race):
    """Share of first-round valid votes that went to the two finalists."""
    root = Path(root)
    if race.uf == 'BR':
        m = json.loads((root / 'processed' / str(race.year) / 'first_turn_reference.json').read_text())
        return (m['votes_a'] + m['votes_b']) / m['valid_votes']
    m = json.loads((root / 'processed' / str(race.year) / 'governador' / race.uf / 'preparation.json').read_text())
    return (m['reference_votes_a'] + m['reference_votes_b']) / m['reference_valid_votes']


def describe(root, race):
    """One row of descriptive statistics and predictability diagnostics for a race.

    - swing_sd_pp: weighted SD across units of the change since the first round;
    - residual_sd_pp / r2: what the swing regression (3 covariates, all final data) cannot / can explain;
    - order_bias_pp: weighted mean residual of the units counted in the first half of the
      reception order minus that of the second half (how much the unexplained part is
      correlated with arrival).
    """
    f = municipal_swing(race)
    w = f.valid.to_numpy(); y = f.swing.to_numpy()
    X = np.column_stack([np.ones(len(f)), f.ref_share, np.log10(f.ref_size.clip(lower=1))])
    beta = np.linalg.lstsq(X * np.sqrt(w)[:, None], y * np.sqrt(w), rcond=None)[0]
    r = y - X @ beta
    pos = race.ordered.groupby(KEY).batch.median().rename('pos').reset_index()
    arrival = f[KEY].merge(pos, on=KEY, how='left').pos.to_numpy() / race.ordered.batch.max()
    early = arrival <= .5
    bias = (np.average(r[early], weights=w[early]) - np.average(r[~early], weights=w[~early])) * 100 \
        if early.any() and (~early).any() else np.nan
    s = race.sections
    return {'year': race.year, 'uf': race.uf, 'office': race.office, 'A': race.name_a, 'B': race.name_b,
            'sections': len(s), 'units': int(race.history.frame.shape[0]),
            'valid_votes_2t': int((s.votes_a + s.votes_b).sum()), 'final_a_pct': race.final_share_a * 100,
            'finalists_1t_pct': first_round_concentration(root, race) * 100,
            'swing_mean_pp': float(np.average(y, weights=w) * 100), 'swing_sd_pp': _wsd(y, w) * 100,
            'residual_sd_pp': _wsd(r, w) * 100,
            'r2': float(1 - np.average(r ** 2, weights=w) / np.average((y - np.average(y, weights=w)) ** 2, weights=w)),
            'order_bias_pp': float(bias)}


def coverage_by_stratum(race, column='region', marks=np.linspace(.01, 1, 100)):
    """Fraction of each stratum's sections already received when the race reaches each mark."""
    o = race.ordered.merge(race.history.frame[KEY + [column]], on=KEY, how='left')
    totals = o.groupby(column).size()
    rows = []
    for m in marks:
        k = int(np.ceil(m * len(o)))
        seen = o.iloc[:k].groupby(column).size().reindex(totals.index, fill_value=0) / totals
        rows.extend({'mark': m, column: g, 'covered': v} for g, v in seen.items())
    return pd.DataFrame(rows)


def partial_curve(race, marks=np.linspace(.005, 1, 200)):
    """Simple partial (share of A among revealed valid votes) along the count."""
    a = race.ordered.votes_a.cumsum().to_numpy(); v = (race.ordered.votes_a + race.ordered.votes_b).cumsum().to_numpy()
    idx = np.maximum(np.ceil(marks * len(a)).astype(int) - 1, 0)
    with np.errstate(invalid='ignore', divide='ignore'):
        return pd.DataFrame({'mark': marks, 'partial': a[idx] / v[idx]})


# --------------------------------------------------------------------------- turnout
TURNOUT_COLS = ['NR_TURNO', 'SG_UF', 'CD_MUNICIPIO', 'NR_ZONA', 'NR_SECAO', 'CD_CARGO_PERGUNTA',
                'CD_TIPO_VOTAVEL', 'QT_APTOS', 'QT_COMPARECIMENTO', 'QT_VOTOS']
VOTE_TYPES = {'1': 'nominais', '2': 'brancos', '3': 'nulos'}


def prepare_turnout(root, year):
    """Second-round eligible voters, turnout, blank and null votes per office and municipality.

    Source: BU archives of the second round (``bweb_2t_<UF>``), which carry, per section and
    office, the number of eligible voters (QT_APTOS), voters who showed up
    (QT_COMPARECIMENTO) and votes by type (nominal, blank, null). Output:
    ``processed/<year>/comparecimento_2t.parquet`` (office 1 = president, 3 = governor), so that
    the exploratory analysis runs from the prepared data alone.
    """
    import re
    from .download import atomic_json, sha256
    from .governor import _bu_chunks, _normalize_keys
    root = Path(root); parts = []; sources = []
    for path in sorted((root / 'raw' / str(year) / 'bu').glob('*.zip')):
        sources.append({'file': str(path.relative_to(root)), 'sha256': sha256(path)})
        for f in _bu_chunks(path, TURNOUT_COLS):
            f = f[f.NR_TURNO.eq('2') & f.CD_CARGO_PERGUNTA.isin(['1', '3'])]
            if f.empty:
                continue
            f = _normalize_keys(f)
            for c in ['QT_APTOS', 'QT_COMPARECIMENTO', 'QT_VOTOS']:
                f[c] = pd.to_numeric(f[c], errors='raise').astype('int64')
            key = ['CD_CARGO_PERGUNTA', 'uf', 'municipality', 'zone', 'section']
            sec = f.groupby(key).agg(aptos=('QT_APTOS', 'first'), comparecimento=('QT_COMPARECIMENTO', 'first'))
            votes = f.pivot_table(index=key, columns='CD_TIPO_VOTAVEL', values='QT_VOTOS', aggfunc='sum', fill_value=0)
            votes = votes.reindex(columns=list(VOTE_TYPES), fill_value=0).rename(columns=VOTE_TYPES)
            parts.append(sec.join(votes).reset_index())
    if not parts:
        raise ValueError(f'{year}: no second-round BU archives')
    s = pd.concat(parts, ignore_index=True)
    key = ['CD_CARGO_PERGUNTA', 'uf', 'municipality', 'zone', 'section']
    # A section can be split between two reading chunks: sum votes, keep the (repeated) section totals.
    s = s.groupby(key, as_index=False).agg(aptos=('aptos', 'first'), aptos_max=('aptos', 'max'), aptos_min=('aptos', 'min'),
                                           comparecimento=('comparecimento', 'first'), comp_max=('comparecimento', 'max'),
                                           comp_min=('comparecimento', 'min'), nominais=('nominais', 'sum'),
                                           brancos=('brancos', 'sum'), nulos=('nulos', 'sum'))
    if (s.aptos_max != s.aptos_min).any() or (s.comp_max != s.comp_min).any():
        raise ValueError(f'{year}: inconsistent eligible/turnout counts within a section')
    out = (s.assign(secoes=1).groupby(['CD_CARGO_PERGUNTA', 'uf', 'municipality'], as_index=False)
           [['secoes', 'aptos', 'comparecimento', 'nominais', 'brancos', 'nulos']].sum()
           .rename(columns={'CD_CARGO_PERGUNTA': 'office'}))
    out['office'] = out.office.map({'1': 'Presidente', '3': 'Governador'})
    path = root / 'processed' / str(year) / 'comparecimento_2t.parquet'
    out.to_parquet(path, index=False, compression='zstd')
    atomic_json(path.with_suffix('.json'), {'year': year, 'turn': 2, 'rows': len(out), 'sha256': sha256(path),
                                            'sources': sources, 'unit': 'office x municipality (sums of sections)'})
    return out


def load_turnout(root, year):
    from .download import sha256
    path = Path(root) / 'processed' / str(year) / 'comparecimento_2t.parquet'
    meta = json.loads(path.with_suffix('.json').read_text())
    if sha256(path) != meta['sha256']:
        raise ValueError(f'{year}: comparecimento_2t.parquet checksum mismatch')
    return pd.read_parquet(path)


def turnout_summary(turnout, race):
    """Turnout figures of a race (presidency: whole country incl. abroad; governor: its UF)."""
    t = turnout[turnout.office.eq(race.office)]
    if race.uf != 'BR':
        t = t[t.uf.eq(race.uf)]
    s = t[['secoes', 'aptos', 'comparecimento', 'nominais', 'brancos', 'nulos']].sum()
    return {'aptos': int(s.aptos), 'comparecimento_pct': 100 * s.comparecimento / s.aptos,
            'brancos_pct': 100 * s.brancos / s.comparecimento, 'nulos_pct': 100 * s.nulos / s.comparecimento,
            'validos_bu': int(s.nominais), 'secoes_bu': int(s.secoes)}
