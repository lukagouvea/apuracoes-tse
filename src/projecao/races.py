"""Uniform access to the 35 evaluated races (3 presidential + 32 governor runoffs).

A race is identified by (year, uf), with uf = 'BR' for the presidency. ``load_race``
returns everything the replay needs, already audited by the loaders (hashes of the
prepared Parquets, chronology and first-round reference are checked on load).
"""
import json
from dataclasses import dataclass
from pathlib import Path
import pandas as pd
from .data import SECTION, make_history, load_first_turn_reference
from .experiment import load_historical_order, reveal_order
from .governor import load_contests, load_contest
from .models import History
from .state_experiment import contest_history, penalty_scale
from .study import evaluation_years

REPO = Path(__file__).resolve().parents[2]


@dataclass
class Race:
    year: int
    uf: str                 # 'BR' for the presidency
    office: str             # 'Presidente' | 'Governador'
    name_a: str
    name_b: str
    sections: pd.DataFrame  # second-round votes per section (universe)
    history: History        # first-round reference per unit (+ strata)
    ordered: pd.DataFrame   # sections in audited reception order, with tie batches
    scale: float            # penalty scale (1 for the presidency)
    unit: str               # 'municipality' or 'zone' (DF governor races)

    @property
    def final_share_a(self):
        return self.sections.votes_a.sum() / (self.sections.votes_a.sum() + self.sections.votes_b.sum())


def races():
    """(year, uf) of every evaluated race, presidency first."""
    return [(y, 'BR') for y in evaluation_years()] + [(c['year'], c['uf']) for c in load_contests()]


def load_race(root, year, uf):
    root = Path(root)
    if uf == 'BR':
        cfg = json.loads((REPO / 'configs' / 'elections.json').read_text())[str(year)]
        ref, _ = load_first_turn_reference(root, year, (cfg['candidate_a'], cfg['candidate_b']))
        sections = pd.read_parquet(root / 'processed' / str(year) / 'sections.parquet')
        order, _ = load_historical_order(root, year, sections)
        return Race(year, 'BR', 'Presidente', cfg['name_a'], cfg['name_b'], sections,
                    make_history(ref, sections[SECTION]), reveal_order(sections, order), 1., 'municipality')
    sections, ref, order, meta = load_contest(root, year, uf)
    return Race(year, uf, 'Governador', meta['name_a'], meta['name_b'], sections,
                contest_history(sections, ref, meta), reveal_order(sections, order),
                penalty_scale(root, year, meta), meta['unit'])
