"""Second-round governor races: preparation from official TSE files.

Each contest (year, UF) gets its own folder ``processed/<year>/governador/<UF>/``:

- ``sections.parquet``: second-round section votes for the two finalists, from the
  BU archives (``bweb_2t_<UF>``), including sections with only blank/null votes;
- ``reference.parquet``: first-round governor votes by municipality, from
  ``votacao_candidato_munzona_<year>_<UF>.csv`` (A1, B1 and all valid votes), plus the
  number of first-round sections per municipality (presidential first-turn roster,
  same voting machines);
- ``order.parquet``: the year's audited BU-reception chronology restricted to the
  contest's sections (one BU per voting machine carries both offices);
- ``preparation.json``: finalists, totals, independent checks and hashes.

Distrito Federal has a single municipality, so its estimation unit is the electoral
zone (stored in the ``municipality`` column, marked in ``preparation.json``).
Finalist A is the lower ballot number; the error metric is symmetric.
"""
import csv
import json
import re
import zipfile
from pathlib import Path
import pandas as pd
from .data import SECTION
from .download import atomic_json, sha256

OFFICE = '3'
GEOGRAPHY = Path(__file__).resolve().parents[2] / 'configs' / 'geografia_municipios.csv'
CONTESTS = Path(__file__).resolve().parents[2] / 'configs' / 'governors.json'
ZONE_UNIT = {'DF'}


def contest_dir(root, year, uf):
    return Path(root) / 'processed' / str(year) / 'governador' / uf


def bu_archive(root, year, uf):
    found = [p for p in sorted((Path(root) / 'raw' / str(year) / 'bu').glob('*.zip'))
             if re.search(rf'_2t_{uf}_', p.name, re.I)]
    if len(found) != 1:
        raise ValueError(f'{year} {uf}: expected one BU archive, found {[p.name for p in found]}')
    return found[0]


def _bu_chunks(path, columns, chunksize=500_000):
    with zipfile.ZipFile(path) as z:
        members = [n for n in z.namelist() if n.lower().endswith('.csv')]
        if len(members) != 1:
            raise ValueError(f'{path.name}: expected one CSV, found {members}')
        with z.open(members[0]) as raw:
            header = next(csv.reader([raw.readline().decode('latin1')], delimiter=';'))
        # 2018 archives spell the UF column as "SG_ UF".
        clean = [h.replace(' ', '') for h in header]
        with z.open(members[0]) as raw:
            for f in pd.read_csv(raw, sep=';', encoding='latin1', dtype=str, keep_default_na=False,
                                 header=0, names=clean, usecols=columns, chunksize=chunksize):
                yield f


def _normalize_keys(f):
    f = f.rename(columns={'SG_UF': 'uf', 'CD_MUNICIPIO': 'municipality', 'NR_ZONA': 'zone', 'NR_SECAO': 'section'})
    for c, w in [('municipality', 5), ('zone', 4), ('section', 4)]:
        f[c] = f[c].str.strip().str.zfill(w)
    return f


def read_bu_votes(path, offices=(OFFICE,)):
    """Section roster and nominal votes per office from a second-round BU archive."""
    cols = ['NR_TURNO', 'SG_UF', 'CD_MUNICIPIO', 'NR_ZONA', 'NR_SECAO', 'CD_CARGO_PERGUNTA',
            'CD_TIPO_VOTAVEL', 'NR_VOTAVEL', 'NM_VOTAVEL', 'QT_VOTOS']
    rosters, votes = [], []
    for f in _bu_chunks(path, cols):
        f = f[f.NR_TURNO.eq('2') & f.CD_CARGO_PERGUNTA.isin(offices)]
        if f.empty:
            continue
        f = _normalize_keys(f)
        rosters.append(f[['CD_CARGO_PERGUNTA', *SECTION]].drop_duplicates())
        n = f[f.CD_TIPO_VOTAVEL.eq('1')].copy()
        n['votes'] = pd.to_numeric(n.QT_VOTOS, errors='raise').astype('int64')
        votes.append(n[['CD_CARGO_PERGUNTA', *SECTION, 'NR_VOTAVEL', 'NM_VOTAVEL', 'votes']])
    if not rosters:
        return None, None
    return (pd.concat(rosters, ignore_index=True).drop_duplicates(),
            pd.concat(votes, ignore_index=True))


def discover(root, years):
    """Contests with a second-round governor question in the BU archives."""
    contests = []
    for year in years:
        for path in sorted((Path(root) / 'raw' / str(year) / 'bu').glob('*.zip')):
            m = re.search(r'_2t_([A-Z]{2})_', path.name, re.I)
            uf = m.group(1).upper()
            if uf == 'ZZ':
                continue
            _, votes = read_bu_votes(path)
            if votes is None or votes.empty:
                continue
            totals = votes.groupby(['NR_VOTAVEL', 'NM_VOTAVEL']).votes.sum().reset_index()
            codes = sorted(totals.NR_VOTAVEL.unique(), key=int)
            if len(codes) != 2:
                raise ValueError(f'{year} {uf}: expected two finalists, found {codes}')
            names = totals.groupby('NR_VOTAVEL').NM_VOTAVEL.first()
            contests.append({'year': year, 'uf': uf, 'candidate_a': codes[0], 'candidate_b': codes[1],
                             'name_a': names[codes[0]], 'name_b': names[codes[1]],
                             'unit': 'zone' if uf in ZONE_UNIT else 'municipality'})
            print(f'found {year} {uf}: {names[codes[0]]} x {names[codes[1]]}', flush=True)
    return contests


def load_contests(path=CONTESTS):
    rows = json.loads(Path(path).read_text())['contests']
    keys = [(r['year'], r['uf']) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError('Duplicate governor contest')
    return rows


def _munzona(root, year, uf, turn):
    files = list((Path(root) / 'raw' / str(year) / 'summary').glob('*.zip'))
    if len(files) != 1:
        raise ValueError(f'{year}: expected one munzona archive')
    member = f'votacao_candidato_munzona_{year}_{uf}.csv'
    cols = ['NR_TURNO', 'SG_UF', 'CD_MUNICIPIO', 'NR_ZONA', 'CD_CARGO', 'NR_CANDIDATO',
            'QT_VOTOS_NOMINAIS', 'QT_VOTOS_NOMINAIS_VALIDOS']
    parts = []
    with zipfile.ZipFile(files[0]) as z:
        with z.open(member) as raw:
            for f in pd.read_csv(raw, sep=';', encoding='latin1', dtype=str, keep_default_na=False,
                                 usecols=cols, chunksize=500_000):
                f = f[f.CD_CARGO.eq(OFFICE) & f.NR_TURNO.eq(str(turn))]
                if len(f):
                    parts.append(f)
    if not parts:
        raise ValueError(f'{year} {uf}: no governor rows for turn {turn} in {member}')
    f = pd.concat(parts, ignore_index=True)
    f = f.rename(columns={'SG_UF': 'uf', 'CD_MUNICIPIO': 'municipality', 'NR_ZONA': 'zone', 'NR_CANDIDATO': 'candidate'})
    for c, w in [('municipality', 5), ('zone', 4)]:
        f[c] = f[c].str.strip().str.zfill(w)
    for c in ['QT_VOTOS_NOMINAIS', 'QT_VOTOS_NOMINAIS_VALIDOS']:
        f[c] = pd.to_numeric(f[c], errors='raise').astype('int64')
    f['candidate'] = f.candidate.str.strip()
    return f, files[0]


def _unit(frame, unit):
    """DF: the zone becomes the estimation unit (kept in the 'municipality' column)."""
    if unit == 'zone':
        frame = frame.copy()
        frame['municipality'] = frame['zone']
    return frame


def prepare_contest(root, contest):
    root = Path(root)
    year, uf, unit = contest['year'], contest['uf'], contest['unit']
    a, b = contest['candidate_a'], contest['candidate_b']
    out = contest_dir(root, year, uf)
    out.mkdir(parents=True, exist_ok=True)
    year_dir = root / 'processed' / str(year)

    # Second round: governor and presidential votes from the same BU archive.
    bu = bu_archive(root, year, uf)
    rosters, votes = read_bu_votes(bu, offices=(OFFICE, '1'))
    roster = rosters[rosters.CD_CARGO_PERGUNTA.eq(OFFICE)][SECTION].drop_duplicates()
    gov = votes[votes.CD_CARGO_PERGUNTA.eq(OFFICE)]
    codes = set(gov.NR_VOTAVEL)
    if codes != {a, b}:
        raise ValueError(f'{year} {uf}: finalists {sorted(codes)} differ from config {(a, b)}')
    if gov.duplicated(SECTION + ['NR_VOTAVEL']).any():
        raise ValueError(f'{year} {uf}: duplicate section/candidate rows')
    pair = gov.pivot_table(index=SECTION, columns='NR_VOTAVEL', values='votes', aggfunc='sum', fill_value=0)
    pair = pair.reindex(columns=[a, b], fill_value=0).rename(columns={a: 'votes_a', b: 'votes_b'}).reset_index()
    pair.columns.name = None
    sections = roster.merge(pair, on=SECTION, how='left', validate='one_to_one').fillna({'votes_a': 0, 'votes_b': 0})
    sections[['votes_a', 'votes_b']] = sections[['votes_a', 'votes_b']].astype('int64')
    sections = sections.sort_values(SECTION).reset_index(drop=True)

    # Independent check 1: presidential votes in the same BU archive match the prepared national sections.
    national = pd.read_parquet(year_dir / 'sections.parquet')
    national = national[national.uf.eq(uf)]
    prep = json.loads((year_dir / 'preparation.json').read_text())
    pres = votes[votes.CD_CARGO_PERGUNTA.eq('1') & votes.NR_VOTAVEL.isin([prep['candidate_a'], prep['candidate_b']])]
    pres_check = {'bu_votes_a': int(pres.loc[pres.NR_VOTAVEL.eq(prep['candidate_a']), 'votes'].sum()),
                  'bu_votes_b': int(pres.loc[pres.NR_VOTAVEL.eq(prep['candidate_b']), 'votes'].sum()),
                  'sections_votes_a': int(national.votes_a.sum()), 'sections_votes_b': int(national.votes_b.sum())}
    pres_check['status'] = 'matched' if (pres_check['bu_votes_a'], pres_check['bu_votes_b']) == (
        pres_check['sections_votes_a'], pres_check['sections_votes_b']) else 'mismatch'

    # Independent check 2: governor second-round totals against the munzona summary.
    second, summary = _munzona(root, year, uf, 2)
    official = {c: int(second.loc[second.candidate.eq(c), 'QT_VOTOS_NOMINAIS'].sum()) for c in (a, b)}
    mine = {a: int(sections.votes_a.sum()), b: int(sections.votes_b.sum())}
    totals_check = {'status': 'matched' if official == mine else 'mismatch', 'summary_totals': official,
                    'section_totals': mine, 'difference': {c: mine[c] - official[c] for c in (a, b)}}

    # Chronology: the year's audited BU-reception order, restricted to these sections.
    chronology = json.loads((year_dir / 'chronology.json').read_text())
    if not chronology.get('usable') or chronology.get('timestamp_meaning') != 'reception':
        raise ValueError(f'{year}: national chronology is not an audited reception order')
    if sha256(year_dir / 'order.parquet') != chronology.get('order_sha256'):
        raise ValueError(f'{year}: order checksum mismatch')
    order = pd.read_parquet(year_dir / 'order.parquet')
    order = sections[SECTION].merge(order, on=SECTION, how='left', validate='one_to_one')
    missing_order = int(order.timestamp.isna().sum())
    if missing_order:
        raise ValueError(f'{year} {uf}: {missing_order} governor sections without reception timestamp')

    # First round reference: municipal governor votes, sections from the presidential first-turn roster.
    first, _ = _munzona(root, year, uf, 1)
    first = _unit(first, unit)
    if not {a, b}.issubset(set(first.candidate)):
        raise ValueError(f'{year} {uf}: finalists absent from the first round')
    ref = first.groupby(['uf', 'municipality']).apply(lambda g: pd.Series({
        'votes_a': int(g.loc[g.candidate.eq(a), 'QT_VOTOS_NOMINAIS_VALIDOS'].sum()),
        'votes_b': int(g.loc[g.candidate.eq(b), 'QT_VOTOS_NOMINAIS_VALIDOS'].sum()),
        'valid_votes': int(g.QT_VOTOS_NOMINAIS_VALIDOS.sum())}), include_groups=False).reset_index()
    first_sections = pd.read_parquet(year_dir / 'first_turn_sections.parquet', columns=SECTION)
    first_sections = _unit(first_sections[first_sections.uf.eq(uf)], unit)
    counts = first_sections.groupby(['uf', 'municipality']).size().rename('ref_n').reset_index()
    ref = ref.merge(counts, on=['uf', 'municipality'], how='outer', validate='one_to_one')
    ref[['votes_a', 'votes_b', 'valid_votes']] = ref[['votes_a', 'votes_b', 'valid_votes']].fillna(0).astype('int64')
    if ref.ref_n.isna().any():
        raise ValueError(f'{year} {uf}: first-round votes in units without first-round sections: '
                         f'{ref.loc[ref.ref_n.isna(), "municipality"].tolist()}')
    ref['ref_n'] = ref.ref_n.astype('int64')
    ref = ref.sort_values(['uf', 'municipality']).reset_index(drop=True)

    sections = _unit(sections, unit)
    order = _unit(order, unit)
    if sections.duplicated(SECTION).any():
        raise ValueError(f'{year} {uf}: duplicate section key after unit mapping')

    sections.to_parquet(out / 'sections.parquet', index=False, compression='zstd')
    ref.to_parquet(out / 'reference.parquet', index=False, compression='zstd')
    order.to_parquet(out / 'order.parquet', index=False, compression='zstd')
    units = sections[['uf', 'municipality']].drop_duplicates()
    meta = {**contest, 'status': 'complete', 'office': 'Governador', 'turn': 2, 'reference_turn': 1,
            'sections': len(sections), 'units': len(units),
            'zero_valid_sections': int((sections.votes_a + sections.votes_b).eq(0).sum()),
            'votes_a': int(sections.votes_a.sum()), 'votes_b': int(sections.votes_b.sum()),
            'final_share_a': float(sections.votes_a.sum() / (sections.votes_a.sum() + sections.votes_b.sum())),
            'reference_votes_a': int(ref.votes_a.sum()), 'reference_votes_b': int(ref.votes_b.sum()),
            'reference_valid_votes': int(ref.valid_votes.sum()),
            'reference_units_without_sections_in_round2': int(len(ref.merge(units, how='left', indicator=True).query('_merge=="left_only"'))),
            'round2_units_without_reference': int(len(units.merge(ref[['uf', 'municipality']], how='left', indicator=True).query('_merge=="left_only"'))),
            'presidential_check': pres_check, 'totals_check': totals_check,
            'chronology': {'timestamp_meaning': 'reception', 'source': f'processed/{year}/order.parquet',
                           'source_order_sha256': chronology['order_sha256'],
                           'first_timestamp': str(order.timestamp.min()), 'last_timestamp': str(order.timestamp.max())},
            'sources': {'bu': str(bu.relative_to(root)), 'bu_sha256': sha256(bu),
                        'summary': str(summary.relative_to(root)), 'summary_sha256': sha256(summary),
                        'first_turn_sections_sha256': sha256(year_dir / 'first_turn_sections.parquet')},
            'sections_sha256': sha256(out / 'sections.parquet'), 'reference_sha256': sha256(out / 'reference.parquet'),
            'order_sha256': sha256(out / 'order.parquet'),
            'preference': 'A1 / (A1 + B1) by unit, first-round governor valid votes',
            'volume': 'All first-round governor valid votes per first-round section'}
    if pres_check['status'] != 'matched' or totals_check['status'] != 'matched':
        meta['status'] = 'check_failed'
    atomic_json(out / 'preparation.json', meta)
    print(f'prepared {year} {uf}: {len(sections):,} sections, {len(units)} units, '
          f'A={meta["final_share_a"]:.4f}, checks={pres_check["status"]}/{totals_check["status"]}', flush=True)
    return meta


def load_contest(root, year, uf):
    out = contest_dir(root, year, uf)
    meta = json.loads((out / 'preparation.json').read_text())
    if meta.get('status') != 'complete':
        raise ValueError(f'{year} {uf}: preparation not complete ({meta.get("status")})')
    for name in ['sections', 'reference', 'order']:
        if sha256(out / f'{name}.parquet') != meta[f'{name}_sha256']:
            raise ValueError(f'{year} {uf}: {name}.parquet checksum mismatch; prepare again')
    return (pd.read_parquet(out / 'sections.parquet'), pd.read_parquet(out / 'reference.parquet'),
            pd.read_parquet(out / 'order.parquet'), meta)


def strata(units, uf, unit, geography=GEOGRAPHY):
    """Upper/lower strata per unit: IBGE intermediate/immediate regions; DF zones share one stratum."""
    units = units[['uf', 'municipality']].drop_duplicates()
    if unit == 'zone':
        return units.assign(upper=uf, lower=uf)
    g = pd.read_csv(geography, dtype={'municipality': str})
    f = units.merge(g[['uf', 'municipality', 'imediata_id', 'intermediaria_id']], on=['uf', 'municipality'],
                    how='left', validate='one_to_one')
    if f.imediata_id.isna().any():
        raise ValueError(f'{uf}: municipalities without IBGE region: {f.loc[f.imediata_id.isna(), "municipality"].tolist()}')
    return f.assign(upper=f.intermediaria_id.astype('int64').astype(str),
                    lower=f.imediata_id.astype('int64').astype(str))[['uf', 'municipality', 'upper', 'lower']]
