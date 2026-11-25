import json, tempfile, unittest, zipfile
from pathlib import Path
import pandas as pd
from projecao.data import SECTION, history_from_municipal
from projecao.download import atomic_json, sha256
from projecao.governor import prepare_contest, load_contest, strata
from projecao.models import Config, predict, Snapshot
from projecao.state_experiment import run_contest

BU_HEADER = ['ANO_ELEICAO', 'NR_TURNO', 'SG_UF', 'CD_MUNICIPIO', 'NR_ZONA', 'NR_SECAO', 'CD_CARGO_PERGUNTA',
             'CD_TIPO_VOTAVEL', 'NR_VOTAVEL', 'NM_VOTAVEL', 'QT_VOTOS', 'DT_BU_RECEBIDO']
MZ_HEADER = ['NR_TURNO', 'SG_UF', 'CD_MUNICIPIO', 'NR_ZONA', 'CD_CARGO', 'NR_CANDIDATO',
             'QT_VOTOS_NOMINAIS', 'QT_VOTOS_NOMINAIS_VALIDOS']
# Two municipalities of Sergipe present in configs/geografia_municipios.csv.
M1, M2 = '31003', '31011'


def write_csv_zip(path, name, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = ';'.join(f'"{h}"' for h in header) + '\n' + ''.join(';'.join(f'"{v}"' for v in r) + '\n' for r in rows)
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr(name, text.encode('latin1'))


class GovernorTests(unittest.TestCase):
    contest = {'year': 2022, 'uf': 'SE', 'candidate_a': '13', 'candidate_b': '55',
               'name_a': 'A', 'name_b': 'B', 'unit': 'municipality'}

    def fixture(self, root, governor_b='55', drop_timestamp=False):
        bu = []
        # (municipality, section, gov A, gov B, pres A, pres B); section 0003 has only a blank governor vote.
        data = [(M1, '0001', 6, 4, 5, 5), (M1, '0002', 3, 7, 4, 6), (M2, '0003', 0, 0, 2, 1), (M2, '0004', 8, 2, 7, 3)]
        for i, (m, s, ga, gb, pa, pb) in enumerate(data):
            t = f'30/10/2022 17:0{i}:00'
            for cargo, code, votes in [('3', '13', ga), ('3', governor_b, gb), ('1', '13', pa), ('1', '22', pb)]:
                if votes:
                    bu.append(['2022', '2', 'SE', m, '1', s, cargo, '1', code, 'X', votes, t])
            bu.append(['2022', '2', 'SE', m, '1', s, '3', '2', '95', 'Branco', 1, t])
        write_csv_zip(root / 'raw/2022/bu/bweb_2t_SE_311020221535.zip', 'bweb_2t_SE.csv', BU_HEADER, bu)
        mz = [['1', 'SE', M1, '1', '3', '13', 20, 20], ['1', 'SE', M1, '1', '3', '55', 10, 10], ['1', 'SE', M1, '1', '3', '77', 10, 0],
              ['1', 'SE', M2, '1', '3', '13', 5, 5], ['1', 'SE', M2, '1', '3', '55', 15, 15], ['1', 'SE', M2, '1', '3', '20', 5, 5],
              ['2', 'SE', M1, '1', '3', '13', 9, 9], ['2', 'SE', M1, '1', '3', '55', 11, 11],
              ['2', 'SE', M2, '1', '3', '13', 8, 8], ['2', 'SE', M2, '1', '3', '55', 2, 2],
              ['1', 'SE', M1, '1', '1', '13', 99, 99]]
        write_csv_zip(root / 'raw/2022/summary/votacao_candidato_munzona_2022.zip',
                      'votacao_candidato_munzona_2022_SE.csv', MZ_HEADER, mz)
        out = root / 'processed/2022'; out.mkdir(parents=True)
        keys = pd.DataFrame([(('SE', m, '0001', s)) for m, s, *_ in data], columns=SECTION)
        pd.concat([keys, pd.DataFrame({'uf': ['SP'], 'municipality': ['71072'], 'zone': ['0001'], 'section': ['0001']})]).assign(
            votes_a=[5, 4, 2, 7, 9], votes_b=[5, 6, 1, 3, 9]).to_parquet(out / 'sections.parquet', index=False)
        atomic_json(out / 'preparation.json', {'candidate_a': '13', 'candidate_b': '22'})
        order = keys.assign(timestamp=pd.to_datetime([f'2022-10-30 17:0{i}:00' for i in range(4)]))
        if drop_timestamp:
            order = order.iloc[:3]
        order.to_parquet(out / 'order.parquet', index=False)
        atomic_json(out / 'chronology.json', {'usable': True, 'timestamp_meaning': 'reception', 'order_sha256': sha256(out / 'order.parquet')})
        first = pd.DataFrame([('SE', M1, '0001', '0001'), ('SE', M1, '0001', '0002'), ('SE', M2, '0001', '0003')], columns=SECTION)
        first.to_parquet(out / 'first_turn_sections.parquet', index=False)
        atomic_json(out / 'first_turn_reference.json', {'valid_votes': 1_000_000})

    def test_prepare_checks_and_reference(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); self.fixture(root)
            meta = prepare_contest(root, self.contest)
            self.assertEqual(meta['status'], 'complete')
            self.assertEqual(meta['totals_check']['status'], 'matched')
            self.assertEqual(meta['presidential_check']['status'], 'matched')
            sections, ref, order, _ = load_contest(root, 2022, 'SE')
            self.assertEqual(len(sections), 4)  # blank-only section stays in the universe
            self.assertEqual(sections.votes_a.sum(), 17)
            r1 = ref.set_index('municipality').loc[M1]
            # Annulled first-round votes (valid=0) do not count; sections come from the first-turn roster.
            self.assertEqual((r1.votes_a, r1.votes_b, r1.valid_votes, r1.ref_n), (20, 10, 30, 2))
            self.assertEqual(len(order), 4)

    def test_finalist_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); self.fixture(root, governor_b='40')
            with self.assertRaisesRegex(ValueError, 'finalists'):
                prepare_contest(root, self.contest)

    def test_missing_timestamp_is_not_imputed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); self.fixture(root, drop_timestamp=True)
            with self.assertRaisesRegex(ValueError, 'without reception timestamp'):
                prepare_contest(root, self.contest)

    def test_replay_reaches_final_result(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); self.fixture(root); prepare_contest(root, self.contest)
            rows, info = run_contest(root, self.contest, [0.25, 0.5, 1.0])
            self.assertAlmostEqual(info['penalty_scale'], 55 / 1_000_000)
            final = [r for r in rows if r['fraction_sections'] == 1.0]
            self.assertEqual(len(final), 3)
            self.assertTrue(all(r['error_pp'] < 1e-9 for r in final))

    def test_strata_and_lower_level_poststratification(self):
        units = pd.DataFrame({'uf': ['SE', 'SE'], 'municipality': [M1, M2]})
        s = strata(units, 'SE', 'municipality')
        self.assertTrue(s.lower.notna().all() and s.upper.notna().all())
        ref = pd.DataFrame({'uf': ['SE'] * 3, 'municipality': ['1', '2', '3'], 'ref_a': [50, 50, 50],
                            'ref_b': [50, 50, 50], 'ref_size': [100] * 3, 'ref_n': [1] * 3})
        universe = pd.DataFrame({'uf': ['SE'] * 3, 'municipality': ['1', '2', '3'], 'zone': ['1'] * 3, 'section': ['1', '2', '3']})
        custom = pd.DataFrame({'uf': ['SE'] * 3, 'municipality': ['1', '2', '3'], 'upper': ['u'] * 3, 'lower': ['x', 'x', 'y']})
        h = history_from_municipal(ref, universe, custom)
        snap = Snapshot(pd.DataFrame({'uf': ['SE'], 'municipality': ['1'], 'n_observed': [1.], 'votes_a': [80.], 'votes_b': [20.]}))
        p = predict(snap, h, Config(method='poststrat', device='cpu', lambda_turnout=0))
        # Unit 2 shares stratum x with the observed unit (80%); unit 3 falls back to the contest share (80%).
        self.assertAlmostEqual(p.share_a, .8)
        snap2 = Snapshot(pd.DataFrame({'uf': ['SE', 'SE'], 'municipality': ['1', '3'], 'n_observed': [1., 1.],
                                       'votes_a': [80., 20.], 'votes_b': [20., 80.]}))
        p2 = predict(snap2, h, Config(method='poststrat', device='cpu', lambda_turnout=0))
        self.assertAlmostEqual(p2.share_a, (80 + 80 + 20) / 300)


if __name__ == '__main__':
    unittest.main()
