import unittest
import numpy as np
import pandas as pd
from projecao.experiment import evaluate, reveal_order
from projecao.models import Config, History, Snapshot, predict
from projecao.permutations import milestone_sizes, partial_mae_for_permutation, permutation_null, summarize_contest_null
from projecao.stats import friedman_exact, holm, contest_metrics, pairwise, year_level_report
from projecao.tuning import make_config, select, configs_for, DEFAULT


class StatsTests(unittest.TestCase):
    def test_exact_friedman_matches_enumeration(self):
        # Same ranking in all three blocks: the minimum possible p, 1/(4!)^2.
        t = pd.DataFrame({'a': [1, 1, 1], 'b': [2, 2, 2], 'c': [3, 3, 3], 'd': [4, 4, 4]}, dtype=float)
        r = friedman_exact(t)
        self.assertAlmostEqual(r['statistic'], 9.0)
        self.assertAlmostEqual(r['p_exact'], 1 / 576)
        self.assertAlmostEqual(r['min_possible_p'], 1 / 576)
        # Presidential 2018-2026 ranking pattern of the default run: Q = 8.2, p = 0.0174.
        t2 = pd.DataFrame({'p': [4, 4, 4], 'ps': [3, 2, 3], 's': [1, 1, 1], 'h': [2, 3, 2]}, dtype=float)
        r2 = friedman_exact(t2)
        self.assertAlmostEqual(r2['statistic'], 8.2)
        self.assertAlmostEqual(r2['p_exact'], 10 / 576)

    def test_exact_friedman_five_methods_and_year_level(self):
        t = pd.DataFrame([[5, 4, 1, 2, 3]] * 3, columns=list('abcde'), dtype=float)
        r = friedman_exact(t)
        self.assertAlmostEqual(r['p_exact'], 1 / 120 ** 2)
        m = pd.DataFrame({'year': [2018, 2018, 2022, 2026], 'uf': list('WXYZ')})
        for i, name in enumerate(['parcial', 'poststrat', 'swing', 'hierarchical', 'boosting']):
            m[f'{name}__mae_1_50'] = [5. - i, 3. - i, 5. - i, 5. - i]
        y = year_level_report(m)
        self.assertEqual(y['values_pp'][2018]['parcial'], 4.)
        self.assertAlmostEqual(y['friedman_exact']['p_exact'], 1 / 120 ** 2)

    def test_holm(self):
        np.testing.assert_allclose(holm(np.array([.01, .04, .03])), [.03, .06, .06])

    def test_contest_metrics_and_pairwise(self):
        rows = []
        for c in range(8):
            for m, e in [('poststrat', 1.), ('swing', .5), ('hierarchical', .5 + c / 100)]:
                for f in [.01, .05, .1, .5, .9]:
                    rows.append({'uf': str(c), 'method': m, 'requested_fraction': f, 'error_pp': e,
                                 'baseline_error_pp': 2. if f <= .5 else 9.})
        m = contest_metrics(pd.DataFrame(rows), ['uf'])
        self.assertEqual(len(m), 8)
        self.assertTrue((m['parcial__mae_1_50'] == 2.).all())  # 90% snapshot excluded
        self.assertTrue((m['swing__err_10'] == .5).all())
        t = m[[c for c in m if c.endswith('__mae_1_50')]].set_axis(['parcial', 'poststrat', 'swing', 'hierarchical'], axis=1)
        p = pairwise(t)
        row = p[(p.a == 'parcial') & (p.b == 'swing')].iloc[0]
        self.assertEqual((row.a_better, row.b_better), (0, 8))
        self.assertAlmostEqual(row.rank_biserial, 1.)
        self.assertTrue((p.p_holm >= p.p).all())


class TuningTests(unittest.TestCase):
    def test_default_multipliers_reproduce_config(self):
        cfg = make_config('hierarchical', {}, 1.)
        base = Config(method='hierarchical')
        self.assertEqual(cfg, base)
        self.assertEqual(len(configs_for('poststrat')), 5)
        self.assertEqual(len(configs_for('swing')), 30)

    def test_national_penalty_shrinks_swing_to_first_round(self):
        h = History(pd.DataFrame({'uf': ['SP'] * 3, 'municipality': ['1', '2', '3'], 'region': ['SE'] * 3,
                                  'n_sections': [1, 1, 1], 'ref_share': [.5, .6, .4], 'ref_per_section': [100.] * 3,
                                  'ref_size': [100.] * 3, 'matched': [True] * 3}))
        s = Snapshot(pd.DataFrame({'uf': ['SP'], 'municipality': ['1'], 'n_observed': [1], 'votes_a': [80.], 'votes_b': [20.]}))
        free = predict(s, h, Config(method='swing', lambda_turnout=0))
        tight = predict(s, h, Config(method='swing', lambda_turnout=0, lambda_national=1e12))
        # Unpenalized: the 30-point swing of unit 1 spreads to the others; penalized: they stay at the first round.
        self.assertGreater(free.share_a, .7)
        self.assertAlmostEqual(tight.share_a, (80 + 60 + 40) / 300, places=6)

    def test_leave_one_year_out_never_uses_the_test_year(self):
        rows = []
        for year, best in [(2018, 0.), (2022, 1.), (2026, 1.)]:
            for t in [0., 1.]:
                rows.append({'year': year, 'uf': 'X', 'method': 'poststrat', 'm_turnout': t, 'm_national': 0.,
                             'm_upper': 1., 'm_lower': 1., 'criterion': 0. if t == best else 1.})
        folds = {f['held_out_year']: f for f in select(pd.DataFrame(rows))}
        self.assertEqual(folds[2018]['multipliers']['turnout'], 1.)  # chosen by 2022/2026
        self.assertEqual(folds[2018]['test_criterion_selected'], 1.)
        self.assertEqual(folds[2022]['train_contests'], 2)


class PermutationNullTests(unittest.TestCase):
    def test_fast_partial_mae_matches_evaluate_under_simulated_order(self):
        rng = np.random.default_rng(7)
        n = 120
        sections = pd.DataFrame({
            'uf': ['MG'] * n,
            'municipality': [f'{i % 6:05d}' for i in range(n)],
            'zone': ['0001'] * n,
            'section': [f'{i + 1:04d}' for i in range(n)],
            'votes_a': rng.integers(20, 120, size=n),
            'votes_b': rng.integers(20, 120, size=n),
        })
        history = History(pd.DataFrame({
            'uf': ['MG'] * 6,
            'municipality': [f'{i:05d}' for i in range(6)],
            'region': ['SE'] * 6,
            'n_sections': [20] * 6,
            'ref_share': [.5] * 6,
            'ref_per_section': [140.] * 6,
            'ref_size': [2800.] * 6,
            'matched': [True] * 6,
        }))
        marks = [round(i / 100, 2) for i in range(1, 51)]
        ordered = reveal_order(sections, order=None, seed=42)
        rows = evaluate(ordered, history, Config(method='poststrat'), marks)
        expected = float(np.mean([r['baseline_error_pp'] for r in rows]))

        va = sections.votes_a.to_numpy(dtype=np.int64)
        vv = va + sections.votes_b.to_numpy(dtype=np.int64)
        truth = int(va.sum()) / int(vv.sum())
        sizes = milestone_sizes(len(sections), marks)
        perm = np.random.default_rng(42).permutation(len(sections))
        fast = partial_mae_for_permutation(va, vv, truth, sizes, perm)
        self.assertAlmostEqual(fast, expected, places=12)

        null_maes = permutation_null(sections, marks, n_permutations=25, rng=123)
        self.assertEqual(len(null_maes), 25)
        summary = summarize_contest_null(real_mae=5.0, perm_maes=null_maes)
        self.assertEqual(summary['exceedances'], 0)
        self.assertAlmostEqual(summary['p_empirical'], 1 / 26)


if __name__ == '__main__':
    unittest.main()
