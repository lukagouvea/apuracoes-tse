"""Build the offline experiment entry point from the versioned results/code."""
from pathlib import Path
import hashlib
import html
import json


def build():
    root = Path(__file__).resolve().parents[1]
    study = json.loads((root / 'configs/study.json').read_text())
    data = json.loads((root / 'reports/convergencia/series.json').read_text())
    snapshot = json.loads((root / 'reproducibility/tse-snapshot.json').read_text())
    code = (root / 'src/projecao/models.py').read_text()
    rows = []
    for year in study['evaluation_years']:
        e = data['elections'][str(year)]
        if (e['reference_year'], e['reference_turn']) != (year, 1):
            raise ValueError('Expected the first turn of the same year')
        rows.append('<tr><th scope="row">'+str(year)+'</th><td>'+html.escape(e['name_a'])+'</td><td>'+html.escape(e['name_b'])+'</td><td>'+f'{e["points"][-1]["observed_sections"]:,}'.replace(',', '.')+'</td></tr>')
    replacements = {
        '__MODELS_SOURCE__': html.escape(code),
        '__MODELS_SHA__': hashlib.sha256(code.encode()).hexdigest(),
        '__YEARS_TABLE__': ''.join(rows),
        '__PROJECTION_COUNT__': str(data['model_projections']),
        '__SNAPSHOT_COUNT__': str(len(next(iter(data['elections'].values()))['points'])),
        '__RAW_FILES__': str(snapshot['raw_files']),
        '__RAW_GIB__': f'{snapshot["raw_bytes"] / 1024**3:.2f}'.replace('.', ','),
    }
    # Principais resultados: lidos dos testes versionados (penalidades e boosting ajustados).
    tests = json.loads((root / 'reports/ajuste-20261125/testes/testes.json').read_text())['tuned']
    contests = json.loads((root / 'configs/governors.json').read_text())['contests']
    label = {'parcial': 'Parcial simples', 'poststrat': 'Pós-estratificação', 'swing': 'Swing',
             'hierarchical': 'Hierárquico', 'boosting': 'Gradient boosting'}
    fmt = lambda v: f'{v:.2f}'.replace('.', ',')
    pv = tests['presidential']['values_pp']; gm = tests['governors']['medians_pp']
    years = sorted(pv, key=int)
    best_p = {y: min(pv[y], key=pv[y].get) for y in years}; best_g = min(gm, key=gm.get)
    cell = lambda v, best: f'<td><strong>{fmt(v)}</strong></td>' if best else f'<td>{fmt(v)}</td>'
    results = ''.join('<tr><th scope="row">' + label[m] + '</th>' + cell(gm[m], m == best_g) +
                      ''.join(cell(pv[y][m], m == best_p[y]) for y in years) + '</tr>' for m in label)
    pres_head = ''.join(f'<th scope="col">Presidente {y}</th>' for y in years)
    fr = tests['governors']['friedman']; fe = tests['presidential']['friedman_exact']; fy = tests['governors_year_level']['friedman_exact']
    pairs = {(r['a'], r['b']): r for r in tests['governors']['pairwise']}
    pv_ = lambda v: 'p < 0,001' if v < .001 else 'p = ' + f'{v:.3f}'.replace('.', ',')
    summary = (f'Em negrito, o menor erro de cada coluna. Governadores: Friedman {pv_(fr["p"])}; com correção de Holm, '
               f'a parcial é pior que os quatro modelos e a pós-estratificação é pior que swing e hierárquico '
               f'({pv_(pairs[("poststrat", "swing")]["p_holm"])} e {pv_(pairs[("poststrat", "hierarchical")]["p_holm"])}); '
               f'swing, hierárquico e boosting não diferem significativamente. Médias anuais (n = 3): Friedman exato {pv_(fy["p_exact"])}. '
               f'Presidente (n = 3): Friedman exato {pv_(fe["p_exact"])}; comparações par a par apenas descritivas.')
    by_year = [sum(c['year'] == int(y) for c in contests) for y in years]
    replacements.update({
        '__N_RACES__': str(len(years) + len(contests)), '__N_GOV__': str(len(contests)),
        '__GOV_BY_YEAR__': f'{by_year[0]}, {by_year[1]} e {by_year[2]}',
        '__RESULTS_ROWS__': results, '__PRES_HEAD__': pres_head, '__TESTS_SUMMARY__': summary,
        '__PARCIAL_GOV__': fmt(gm['parcial']), '__SWING_GOV__': fmt(gm['swing']),
    })
    result = (root / 'templates/experimento.html').read_text()
    for token, value in replacements.items(): result = result.replace(token, value)
    (root / 'index.html').write_text(result)
    assert '__' not in result.replace('__init__', '').replace('__main__', ''), 'unreplaced placeholder'
    print('index.html: experiment, findings, four pages, reproduction and actual models.py; offline.')


if __name__ == '__main__': build()
