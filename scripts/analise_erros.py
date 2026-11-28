"""Extract exact error-analysis diagnostics for governor loss cases and presidential Swing at 0.5%."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

from projecao.download import atomic_json
from projecao.models import convergence
from projecao.stats import contest_metrics


METHODS = ['poststrat', 'swing', 'hierarchical', 'boosting']


def load_presidential_default(folder):
    folder = Path(folder)
    return pd.concat([pd.read_parquet(p) for p in sorted(folder.glob('grid-*/projections.parquet'))], ignore_index=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--tuned-pres', type=Path, default=Path('reports/ajuste-20261125/presidente/projections.parquet'))
    ap.add_argument('--tuned-gov', type=Path, default=Path('reports/ajuste-20261125/governadores/projections.parquet'))
    ap.add_argument('--default-pres', type=Path, default=Path('reports/cpu-study-20261125'))
    ap.add_argument('--default-gov', type=Path, default=Path('reports/governadores-20261125/historical/projections.parquet'))
    ap.add_argument('--boosting', type=Path, default=Path('reports/boosting-20261125/projections.parquet'))
    ap.add_argument('--disputas', type=Path, default=Path('reports/figuras/tabela_disputas.csv'))
    ap.add_argument('--output', type=Path, default=Path('reports/ajuste-20261125/testes'))
    args = ap.parse_args()

    t_pres = pd.read_parquet(args.tuned_pres)
    t_gov = pd.read_parquet(args.tuned_gov)
    d_pres = load_presidential_default(args.default_pres)
    d_gov = pd.read_parquet(args.default_gov)
    boost = pd.read_parquet(args.boosting)
    eda = pd.read_csv(args.disputas)

    # Merge boosting into tuned frames
    t_pres_all = pd.concat([t_pres, boost[boost.office.eq('Presidente')]], ignore_index=True)
    t_gov_all = pd.concat([t_gov, boost[boost.office.eq('Governador')]], ignore_index=True)

    m_gov = contest_metrics(t_gov_all, ['year', 'uf']).merge(
        eda[eda.office.eq('Governador')], on=['year', 'uf'], how='left', validate='one_to_one',
    )
    m_gov_def = contest_metrics(d_gov, ['year', 'uf'])

    # 1. Governor contests where any model has MAE_1_50 > parcial MAE_1_50
    loss_counts = {
        m: {
            'lost': int((m_gov[f'{m}__mae_1_50'] > m_gov['parcial__mae_1_50']).sum()),
            'total': int(len(m_gov)),
            'pct': float(100 * (m_gov[f'{m}__mae_1_50'] > m_gov['parcial__mae_1_50']).mean()),
        }
        for m in METHODS
    }
    any_lost_mask = np.zeros(len(m_gov), dtype=bool)
    for m in METHODS:
        any_lost_mask |= (m_gov[f'{m}__mae_1_50'] > m_gov['parcial__mae_1_50']).to_numpy()

    lost_contests = []
    for row in m_gov.loc[any_lost_mask].sort_values(['year', 'uf']).itertuples(index=False):
        lost_by = [m for m in METHODS if getattr(row, f'{m}__mae_1_50') > row.parcial__mae_1_50]
        lost_contests.append({
            'year': int(row.year),
            'uf': row.uf,
            'units': int(row.units),
            'sections': int(row.sections),
            'finalists_1t_pct': round(float(row.finalists_1t_pct), 2),
            'swing_mean_pp': round(float(row.swing_mean_pp), 2),
            'swing_sd_pp': round(float(row.swing_sd_pp), 2),
            'r2': round(float(row.r2), 3),
            'order_bias_pp': round(float(row.order_bias_pp), 2),
            'parcial_mae': round(float(row.parcial__mae_1_50), 3),
            'poststrat_mae': round(float(row.poststrat__mae_1_50), 3),
            'swing_mae': round(float(row.swing__mae_1_50), 3),
            'hierarchical_mae': round(float(row.hierarchical__mae_1_50), 3),
            'boosting_mae': round(float(row.boosting__mae_1_50), 3),
            'lost_methods': lost_by,
        })

    # Compare RR 2018 default vs tuned (small-state regularization effect)
    rr_def = d_gov[(d_gov.year == 2018) & (d_gov.uf == 'RR') & (d_gov.method == 'swing')].sort_values('fraction_sections')
    rr_tun = t_gov[(t_gov.year == 2018) & (t_gov.uf == 'RR') & (t_gov.method == 'swing')].sort_values('fraction_sections')
    small_state_rr2018 = {
        'default_mae_1_50': float(m_gov_def.query('year == 2018 and uf == "RR"')['swing__mae_1_50'].iloc[0]),
        'tuned_mae_1_50': float(m_gov.query('year == 2018 and uf == "RR"')['swing__mae_1_50'].iloc[0]),
        'default_max_err_1_5_pct': float(rr_def[rr_def.requested_fraction.between(.01, .05)].error_pp.max()),
        'tuned_max_err_1_5_pct': float(rr_tun[rr_tun.requested_fraction.between(.01, .05)].error_pp.max()),
    }

    # 2. Presidential Swing at 0.5% and mid-count trajectories (2018, 2022, 2026)
    pres_analysis = {}
    for year in [2018, 2022, 2026]:
        pres_analysis[str(year)] = {'tuned': {}, 'default': {}}
        for m in ['parcial', *METHODS]:
            if m == 'parcial':
                sub = t_pres[(t_pres.year == year) & (t_pres.method == 'swing')].sort_values('fraction_sections')
                err = sub.baseline_error_pp.to_numpy()
            else:
                sub = t_pres_all[(t_pres_all.year == year) & (t_pres_all.method == m)].sort_values('fraction_sections')
                err = sub.error_pp.to_numpy()
            frac = sub.fraction_sections.to_numpy()
            req = sub.requested_fraction.to_numpy()
            after_05 = err[req >= 0.005]
            frac_05 = frac[req >= 0.005]
            idx_max = int(np.argmax(after_05))
            after_10 = err[(req >= 0.10) & (req <= 0.60)]
            frac_10 = frac[(req >= 0.10) & (req <= 0.60)]
            idx_mid = int(np.argmax(after_10))
            pres_analysis[str(year)]['tuned'][m] = {
                'conv_10_pct': round(100 * convergence(frac.tolist(), err.tolist(), 1.0), 3),
                'conv_05_pct': round(100 * convergence(frac.tolist(), err.tolist(), 0.5), 3),
                'conv_025_pct': round(100 * convergence(frac.tolist(), err.tolist(), 0.25), 3),
                'err_at_01_pct': round(float(err[0]), 4),
                'err_at_02_pct': round(float(err[1]), 4),
                'err_at_05_pct': round(float(err[2]), 4),
                'err_at_1_pct': round(float(err[3]), 4),
                'max_err_from_05_pp': round(float(after_05[idx_max]), 4),
                'max_err_from_05_at_pct': round(100 * float(frac_05[idx_max]), 3),
                'max_err_10_60_pp': round(float(after_10[idx_mid]), 4),
                'max_err_10_60_at_pct': round(100 * float(frac_10[idx_mid]), 3),
            }
        for m in ['poststrat', 'swing', 'hierarchical']:
            sub = d_pres[(d_pres.year == year) & (d_pres.method == m)].sort_values('fraction_sections')
            err = sub.error_pp.to_numpy()
            frac = sub.fraction_sections.to_numpy()
            req = sub.requested_fraction.to_numpy()
            after_05 = err[req >= 0.005]
            frac_05 = frac[req >= 0.005]
            idx_max = int(np.argmax(after_05))
            pres_analysis[str(year)]['default'][m] = {
                'conv_05_pct': round(100 * convergence(frac.tolist(), err.tolist(), 0.5), 3),
                'conv_025_pct': round(100 * convergence(frac.tolist(), err.tolist(), 0.25), 3),
                'err_at_05_pct': round(float(err[2]), 4),
                'err_at_1_pct': round(float(err[3]), 4),
                'max_err_from_05_pp': round(float(after_05[idx_max]), 4),
                'max_err_from_05_at_pct': round(100 * float(frac_05[idx_max]), 3),
            }

    payload = {
        'governor_loss_counts': loss_counts,
        'governor_lost_contests': lost_contests,
        'small_state_rr2018_swing': small_state_rr2018,
        'presidential_trajectories': pres_analysis,
    }
    args.output.mkdir(parents=True, exist_ok=True)
    atomic_json(args.output / 'analise_erros.json', payload)

    print('=== Governor losses ===')
    for m, info in loss_counts.items():
        print(f'{m}: {info["lost"]}/{info["total"]} ({info["pct"]:.1f}%)')
    print(f'Union of contests with >=1 loss: {len(lost_contests)}/32')
    for c in lost_contests:
        print(f'  {c["year"]} {c["uf"]} (1T fin={c["finalists_1t_pct"]}%, swing={c["swing_mean_pp"]:+.1f}±{c["swing_sd_pp"]:.1f}, '
              f'bias={c["order_bias_pp"]:+.2f}): parcial={c["parcial_mae"]:.2f} | lost={c["lost_methods"]}')
    print('=== RR 2018 Swing ===', small_state_rr2018)
    for y in ['2018', '2022', '2026']:
        print(f'=== Presidential {y} (tuned) ===')
        for m, st in pres_analysis[y]['tuned'].items():
            print(f'  {m:13s}: conv05={st["conv_05_pct"]:6.2f}% conv025={st["conv_025_pct"]:6.2f}% '
                  f'err@0.5%={st["err_at_05_pct"]:.3f} err@1%={st["err_at_1_pct"]:.3f} '
                  f'max>=0.5%={st["max_err_from_05_pp"]:.4f}@{st["max_err_from_05_at_pct"]:.2f}% '
                  f'max10-60%={st["max_err_10_60_pp"]:.4f}@{st["max_err_10_60_at_pct"]:.2f}%')
        print(f'  default swing: {pres_analysis[y]["default"]["swing"]}')


if __name__ == '__main__':
    main()
