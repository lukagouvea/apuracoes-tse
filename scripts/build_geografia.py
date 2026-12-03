"""Build the TSE -> IBGE municipal geography table used as strata in state races.

Sources (downloaded once, hashes recorded in configs/geografia_municipios.json):
- IBGE localities API (regional division of 2017: immediate/intermediate regions);
- TSE <-> IBGE municipal code table maintained at github.com/betafcc/Municipios-Brasileiros-TSE.

Usage: python scripts/build_geografia.py [--ibge ibge.json --tse tse.csv]
Without files, both sources are downloaded. Output: configs/geografia_municipios.csv.
"""
import argparse
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import requests

IBGE_URL = 'https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado'
TSE_URL = 'https://raw.githubusercontent.com/betafcc/Municipios-Brasileiros-TSE/master/municipios_brasileiros_tse.csv'
# Municipalities absent from the community table (created after it was last updated).
MANUAL = [
    # codigo_tse, uf, nome, codigo_ibge
    ('73709', 'MT', 'BOA ESPERANÇA DO NORTE', 5101837),  # installed 2025; name/code checked in TSE BU 2026 and IBGE API
]


def fetch(url, path):
    if path:
        return Path(path).read_bytes()
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    return r.content


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--ibge'); p.add_argument('--tse')
    p.add_argument('--out', type=Path, default=Path('configs/geografia_municipios.csv'))
    a = p.parse_args()
    ibge_raw = fetch(IBGE_URL, a.ibge); tse_raw = fetch(TSE_URL, a.tse)
    ibge = pd.DataFrame(json.loads(ibge_raw))
    ibge = ibge.rename(columns={'municipio-id': 'codigo_ibge', 'municipio-nome': 'nome_ibge', 'UF-sigla': 'uf_ibge',
        'regiao-imediata-id': 'imediata_id', 'regiao-imediata-nome': 'imediata',
        'regiao-intermediaria-id': 'intermediaria_id', 'regiao-intermediaria-nome': 'intermediaria'})
    tse = pd.read_csv(io.BytesIO(tse_raw), dtype={'codigo_tse': str, 'codigo_ibge': 'int64'})
    if MANUAL:
        tse = pd.concat([tse, pd.DataFrame(MANUAL, columns=['codigo_tse', 'uf', 'nome_municipio', 'codigo_ibge'])], ignore_index=True)
    tse['municipality'] = tse.codigo_tse.str.strip().str.zfill(5)
    f = tse.merge(ibge[['codigo_ibge', 'nome_ibge', 'uf_ibge', 'imediata_id', 'imediata', 'intermediaria_id', 'intermediaria']],
                  on='codigo_ibge', how='left', validate='one_to_one')
    if f.imediata_id.isna().any():
        raise ValueError(f'IBGE code without region: {f.loc[f.imediata_id.isna(), ["municipality", "uf"]].to_dict("records")}')
    if f.uf.ne(f.uf_ibge).any():
        raise ValueError('UF mismatch between TSE and IBGE tables')
    if f.duplicated(['uf', 'municipality']).any():
        raise ValueError('Duplicate TSE municipality code')
    out = f[['uf', 'municipality', 'nome_municipio', 'codigo_ibge', 'imediata_id', 'imediata', 'intermediaria_id', 'intermediaria']]
    out = out.astype({'imediata_id': 'int64', 'intermediaria_id': 'int64'}).sort_values(['uf', 'municipality'])
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out, index=False)
    meta = {'retrieved_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'rows': len(out),
            'sources': [{'url': IBGE_URL, 'sha256': hashlib.sha256(ibge_raw).hexdigest()},
                        {'url': TSE_URL, 'sha256': hashlib.sha256(tse_raw).hexdigest()}],
            'manual_rows': MANUAL, 'output_sha256': hashlib.sha256(a.out.read_bytes()).hexdigest(),
            'note': 'Strata for state races: intermediate region (upper level) and immediate region (lower level), IBGE 2017.'}
    a.out.with_suffix('.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2) + '\n')
    print(f'{len(out)} municipalities -> {a.out}')


if __name__ == '__main__':
    main()
