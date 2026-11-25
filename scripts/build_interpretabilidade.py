"""Interpretation tables and figures for the linear estimators (tuned penalties).

Usage: python scripts/build_interpretabilidade.py --root /data/tse
Output: reports/interpretabilidade-20261125/
- coeficientes_presidente.parquet / coeficientes_governadores.parquet: b0, b1, b2 (pp per SD)
  at every snapshot, for every level (national/state, upper and lower strata);
- contribuicoes_presidente.parquet / contribuicoes_governadores.parquet: exact split of
  projection - partial among pending strata;
- figures: coeficientes_presidente.png, contribuicoes_presidente.png,
  hierarquico_presidente.png, coeficientes_governadores.png.
Penalties: multipliers chosen leaving the year out (reports/ajuste-20261125/selection.json).
"""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from projecao.data import SECTION, make_history, load_first_turn_reference
from projecao.experiment import load_historical_order, reveal_order
from projecao.explain import coefficient_paths, contributions
from projecao.governor import load_contests, load_contest
from projecao.state_experiment import contest_history, penalty_scale
from projecao.tuning import fold_multipliers, make_config

OUT = Path('reports/interpretabilidade-20261125')
YEARS = [2018, 2022, 2026]
MARKS = [i / 100 for i in range(1, 101)]
KEY_MARKS = [.05, .1, .2, .5]
REGION_NAMES = {'N': 'Norte', 'NE': 'Nordeste', 'CO': 'Centro-Oeste', 'SE': 'Sudeste', 'S': 'Sul', 'EX': 'Exterior'}
# Reference categorical palette (validated light-mode slots), assigned in fixed order.
SERIES = ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300']
INK, MUTED, GRID = '#20272b', '#5f5e5a', '#d9d8d2'


def presidential(root, folds):
    elections = json.loads(Path('configs/elections.json').read_text())
    coefs, contribs = [], []
    for year in YEARS:
        cfg = elections[str(year)]
        ref, _ = load_first_turn_reference(root, year, (cfg['candidate_a'], cfg['candidate_b']))
        current = pd.read_parquet(Path(root) / 'processed' / str(year) / 'sections.parquet')
        history = make_history(ref, current[SECTION])
        order, _ = load_historical_order(root, year, current)
        ordered = reveal_order(current, order)
        truth = current.votes_a.sum() / (current.votes_a.sum() + current.votes_b.sum())
        for method in ['poststrat', 'swing', 'hierarchical']:
            config = make_config(method, fold_multipliers(folds, method, year), 1.)
            if method != 'poststrat':
                coefs.append(coefficient_paths(ordered, history, config, MARKS).assign(year=year))
            contribs.append(contributions(ordered, history, config, KEY_MARKS, truth).assign(year=year))
        print(f'presidente {year}', flush=True)
    return pd.concat(coefs, ignore_index=True), pd.concat(contribs, ignore_index=True)


def governors(root, folds):
    coefs, contribs = [], []
    for c in load_contests():
        sections, ref, order, meta = load_contest(root, c['year'], c['uf'])
        history = contest_history(sections, ref, meta)
        ordered = reveal_order(sections, order)
        scale = penalty_scale(root, c['year'], meta)
        for method in ['swing', 'hierarchical']:
            config = make_config(method, fold_multipliers(folds, method, c['year']), scale)
            coefs.append(coefficient_paths(ordered, history, config, MARKS).assign(year=c['year'], uf=c['uf']))
            contribs.append(contributions(ordered, history, config, KEY_MARKS, meta['final_share_a'])
                            .assign(year=c['year'], uf=c['uf']))
    return pd.concat(coefs, ignore_index=True), pd.concat(contribs, ignore_index=True)


def style(plt):
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.edgecolor': MUTED, 'axes.labelcolor': INK, 'xtick.color': MUTED,
                         'ytick.color': MUTED, 'axes.titlecolor': INK, 'axes.titlelocation': 'left'})


def fig_coefficients(coefs, path):
    import matplotlib.pyplot as plt
    style(plt)
    labels = {'b0': 'b0 · swing uniforme', 'b1': 'b1 · preferência no 1º turno (por DP)',
              'b2': 'b2 · porte do município (por DP)'}
    nat = coefs[(coefs.method == 'swing') & (coefs.level == 'national') & (coefs.fraction_sections >= .01)]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True, constrained_layout=True)
    for ax, year in zip(axes, YEARS):
        g = nat[nat.year == year]
        for coef, color in zip(['b0', 'b1', 'b2'], SERIES):
            ax.plot(g.fraction_sections * 100, g[coef], color=color, lw=2, label=labels[coef])
        ax.axhline(0, color=MUTED, lw=.8)
        if year == 2018:
            ax.axvline(48, color=MUTED, lw=1, ls=':')
            ax.text(49, .03, ' entram AC, AM, MS,\n MT, RO e RR', transform=ax.get_xaxis_transform(), fontsize=8, color=MUTED, va='bottom')
        ax.set_title(f'Presidente {year}')
        ax.set_xlabel('Seções apuradas (%)'); ax.set_xlim(0, 100); ax.grid(color=GRID, lw=.6, alpha=.6)
    axes[0].set_ylabel('Coeficiente (p.p.)')
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, loc='outside lower center', ncols=3, frameon=False)
    fig.suptitle('Swing: coeficientes nacionais ao longo da apuração (λ ajustados)', x=.01, ha='left', fontsize=12, color=INK)
    fig.savefig(path, dpi=200); plt.close(fig)


def fig_contributions(contribs, path, mark=.1, method='swing'):
    import matplotlib.pyplot as plt
    style(plt)
    c = contribs[(contribs.level == 'upper') & (contribs.method == method) & (contribs.requested_fraction == mark)]
    regions = ['N', 'NE', 'CO', 'SE', 'S', 'EX']
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharex=True, constrained_layout=True)
    lo, hi = min(c.contribution_pp.min(), 0), max(c.contribution_pp.max(), 0)
    axes[0].set_xlim(lo - 1.4, hi + 1.4)
    for ax, year in zip(axes, YEARS):
        g = c[c.year == year].set_index('group').reindex(regions).fillna(0.)
        y = np.arange(len(regions))
        ax.barh(y, g.contribution_pp, color=[SERIES[i] for i in range(len(regions))], height=.6)
        ax.set_yticks(y, [REGION_NAMES[r] for r in regions]); ax.invert_yaxis()
        ax.axvline(0, color=MUTED, lw=.8); ax.grid(axis='x', color=GRID, lw=.6, alpha=.6)
        row = c[c.year == year].iloc[0]
        ax.set_title(f'Presidente {year}')
        ax.text(.98, .03, f'parcial {row.partial * 100:.2f}% → projeção {row.projection * 100:.2f}%\n'
                f'correção {row.correction * 100:+.2f} p.p. · final {row.final * 100:.2f}%',
                transform=ax.transAxes, ha='right', va='bottom', fontsize=8.5, color=INK)
        for yi, v in zip(y, g.contribution_pp):
            if abs(v) >= .005:
                ax.text(v, yi, f' {v:+.2f} ', va='center', ha='left' if v >= 0 else 'right', fontsize=8.5, color=INK)
    axes[1].set_xlabel('Contribuição para projeção − parcial (p.p.)')
    fig.suptitle(f'De onde vem a correção da parcial: swing aos {int(mark * 100)}% das seções, por região pendente',
                 x=.01, ha='left', fontsize=12, color=INK)
    fig.savefig(path, dpi=200); plt.close(fig)


def fig_hierarchical(coefs, path, marks=(.1, .5)):
    import matplotlib.pyplot as plt
    style(plt)
    h = coefs[(coefs.method == 'hierarchical')]
    regions = ['N', 'NE', 'CO', 'SE', 'S']
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True, constrained_layout=True)
    width = .38
    for ax, year in zip(axes, YEARS):
        for j, (mark, color) in enumerate(zip(marks, SERIES)):
            g = h[(h.year == year) & np.isclose(h.requested_fraction, mark)]
            nat = g[g.level == 'national'].b0.iloc[0]
            up = g[g.level == 'upper'].set_index('group').reindex(regions)
            x = np.arange(len(regions)) + (j - .5) * width
            ax.bar(x, up.b0 - nat, width=width * .92, color=color, label=f'{int(mark * 100)}% das seções')
            for xi, (dev, w) in enumerate(zip(up.b0 - nat, up.data_weight)):
                if np.isfinite(dev):
                    ax.text(x[xi], dev, f'{w:.2f}', ha='center', va='bottom' if dev >= 0 else 'top', fontsize=7, color=MUTED)
        ax.axhline(0, color=MUTED, lw=.8); ax.grid(axis='y', color=GRID, lw=.6, alpha=.6)
        ax.set_xticks(np.arange(len(regions)), [REGION_NAMES[r] for r in regions], fontsize=9)
        ax.set_title(f'Presidente {year}')
    axes[0].set_ylabel('b0 da região − b0 nacional (p.p.)')
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, loc='outside lower center', ncols=2, frameon=False)
    fig.suptitle('Hierárquico: desvio regional do swing uniforme (rótulo: peso dos dados próprios, votos/(votos+λ))',
                 x=.01, ha='left', fontsize=12, color=INK)
    fig.savefig(path, dpi=200); plt.close(fig)


def fig_governors(coefs, path, mark=.5):
    import matplotlib.pyplot as plt
    style(plt)
    g = coefs[(coefs.method == 'swing') & (coefs.level == 'national') & np.isclose(coefs.requested_fraction, mark)].copy()
    # A is the lower ballot number, so the signs of b0 and b2 are arbitrary; b1 is invariant to swapping A and B.
    g['b0'] = g.b0.abs(); g['b2'] = g.b2.abs()
    fig, ax = plt.subplots(figsize=(10, 4.2), constrained_layout=True)
    offsets = {2018: -.2, 2022: 0., 2026: .2}
    for (year, color) in zip(YEARS, SERIES):
        part = g[g.year == year]
        for i, coef in enumerate(COEF_ORDER):
            ax.scatter(np.full(len(part), i + offsets[year]), part[coef], s=28, color=color,
                       edgecolor='white', linewidth=.8, label=str(year) if i == 0 else None, zorder=3)
    ax.axhline(0, color=MUTED, lw=.8)
    ax.set_xticks(range(3), ['|b0| · swing uniforme', 'b1 · preferência no 1º turno\n(não depende de quem é A)', '|b2| · porte do município'])
    ax.set_ylabel('Coeficiente (p.p. por DP)'); ax.grid(axis='y', color=GRID, lw=.6, alpha=.6)
    ax.legend(frameon=False, title='Ano', loc='upper right')
    ax.set_title(f'Governadores: coeficientes do swing (nível estadual) aos {int(mark * 100)}% das seções, uma marca por disputa')
    fig.savefig(path, dpi=200); plt.close(fig)


COEF_ORDER = ['b0', 'b1', 'b2']


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', type=Path, default=Path('/data/tse'))
    ap.add_argument('--selection', type=Path, default=Path('reports/ajuste-20261125/selection.json'))
    a = ap.parse_args()
    folds = json.loads(a.selection.read_text())['folds']
    OUT.mkdir(parents=True, exist_ok=True)
    pc, pk = presidential(a.root, folds)
    gc, gk = governors(a.root, folds)
    for name, frame in [('coeficientes_presidente', pc), ('contribuicoes_presidente', pk),
                        ('coeficientes_governadores', gc), ('contribuicoes_governadores', gk)]:
        frame.to_parquet(OUT / f'{name}.parquet', index=False, compression='zstd')
    fig_coefficients(pc, OUT / 'coeficientes_presidente.png')
    fig_contributions(pk, OUT / 'contribuicoes_presidente.png')
    fig_hierarchical(pc, OUT / 'hierarquico_presidente.png')
    fig_governors(gc, OUT / 'coeficientes_governadores.png')
    print('written', OUT)


if __name__ == '__main__':
    main()
