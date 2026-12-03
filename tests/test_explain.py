import unittest
import pandas as pd
from projecao.experiment import reveal_order
from projecao.explain import coefficient_paths, contributions
from projecao.models import Config, History


def race():
    h = History(pd.DataFrame({'uf': ['SP', 'SP', 'BA', 'BA'], 'municipality': ['1', '2', '3', '4'],
                              'region': ['SE', 'SE', 'NE', 'NE'], 'n_sections': [2, 2, 2, 2],
                              'ref_share': [.4, .5, .6, .7], 'ref_per_section': [100.] * 4,
                              'ref_size': [200., 400., 200., 800.], 'matched': [True] * 4}))
    sections = pd.DataFrame({'uf': ['SP', 'SP', 'SP', 'SP', 'BA', 'BA', 'BA', 'BA'],
                             'municipality': ['1', '1', '2', '2', '3', '3', '4', '4'], 'zone': ['1'] * 8,
                             'section': [str(i) for i in range(8)],
                             'votes_a': [45, 47, 52, 50, 70, 72, 80, 78], 'votes_b': [55, 53, 48, 50, 30, 28, 20, 22]})
    order = sections[['uf', 'municipality', 'zone', 'section']].assign(
        timestamp=pd.to_datetime([f'2022-10-30 17:0{i}:00' for i in range(8)]))
    return h, reveal_order(sections, order)


class ExplainTests(unittest.TestCase):
    def test_contributions_add_up_to_projection_minus_partial(self):
        h, ordered = race()
        for method in ['poststrat', 'swing', 'hierarchical']:
            c = contributions(ordered, h, Config(method=method, lambda_turnout=0), [.25, .5, 1.])
            for (_, level), g in c.groupby(['requested_fraction', 'level']):
                self.assertAlmostEqual(g.contribution_pp.sum(), g.correction.iloc[0] * 100, places=9)
            # At 100% nothing is pending.
            self.assertTrue((c[c.requested_fraction == 1.].contribution_pp.abs() < 1e-12).all())

    def test_coefficient_paths_levels(self):
        h, ordered = race()
        p = coefficient_paths(ordered, h, Config(method='hierarchical', lambda_turnout=0), [.5, 1.])
        self.assertEqual(set(p.level), {'national', 'upper', 'lower'})
        nat = p[(p.level == 'national') & (p.requested_fraction == 1.)].iloc[0]
        self.assertEqual(nat.train_units, 4)
        self.assertTrue(((p.data_weight >= 0) & (p.data_weight <= 1)).all())
        with self.assertRaises(ValueError):
            coefficient_paths(ordered, h, Config(method='poststrat'), [1.])


if __name__ == '__main__':
    unittest.main()
