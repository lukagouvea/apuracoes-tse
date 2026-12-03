import unittest
import numpy as np
import pandas as pd
from projecao.eda import coverage_by_stratum, municipal_swing, partial_curve
from projecao.races import Race
from projecao.experiment import reveal_order
from projecao.models import History


def toy():
    h = History(pd.DataFrame({'uf': ['SP', 'SP', 'BA', 'BA'], 'municipality': ['1', '2', '3', '4'],
                              'region': ['SE', 'SE', 'NE', 'NE'], 'n_sections': [2, 2, 2, 2],
                              'ref_share': [.4, .5, .6, .7], 'ref_per_section': [100.] * 4,
                              'ref_size': [200., 400., 200., 800.], 'matched': [True] * 4}))
    sections = pd.DataFrame({'uf': ['SP'] * 4 + ['BA'] * 4, 'municipality': ['1', '1', '2', '2', '3', '3', '4', '4'],
                             'zone': ['1'] * 8, 'section': [str(i) for i in range(8)],
                             'votes_a': [45, 47, 52, 50, 70, 72, 80, 78], 'votes_b': [55, 53, 48, 50, 30, 28, 20, 22]})
    order = sections[['uf', 'municipality', 'zone', 'section']].assign(
        timestamp=pd.to_datetime([f'2022-10-30 17:0{i}:00' for i in range(8)]))
    return h, reveal_order(sections, order)


def toy_race():
    h, ordered = toy()
    sections = ordered.drop(columns=['timestamp', 'batch'])
    return Race(2022, 'BR', 'Presidente', 'A', 'B', sections, h, ordered, 1., 'municipality')


class EdaTests(unittest.TestCase):
    def test_municipal_swing_and_partial(self):
        r = toy_race()
        f = municipal_swing(r).set_index('municipality')
        self.assertAlmostEqual(f.loc['1', 'share_a'], 92 / 200)
        self.assertAlmostEqual(f.loc['1', 'swing'], 92 / 200 - .4)
        p = partial_curve(r, np.array([.25, 1.]))
        self.assertAlmostEqual(p.partial.iloc[0], 92 / 200)
        self.assertAlmostEqual(p.partial.iloc[1], r.final_share_a)

    def test_coverage_reaches_one(self):
        c = coverage_by_stratum(toy_race(), 'region', np.array([.5, 1.]))
        self.assertTrue((c[c['mark'] == 1.].covered == 1.).all())
        self.assertEqual(c[(c['mark'] == .5) & (c.region == 'SE')].covered.iloc[0], 1.)


if __name__ == '__main__':
    unittest.main()
