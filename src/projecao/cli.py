import argparse
import json
import sys
from pathlib import Path
import numpy as np
from .download import YEARS, download, storage_estimate
from .data import prepare_all, prepare_first_turn_reference
from .audit import audit_all
from .experiment import run_experiment
from .study import load_study,evaluation_years


def parser():
    p=argparse.ArgumentParser(description='Projeções eleitorais: dados TSE e replay sem vazamento')
    p.add_argument('--root',default='/data/tse',type=Path)
    p.add_argument('--config',default='configs/elections.json',type=Path)
    sub=p.add_subparsers(dest='command',required=True)
    for name in ['download','prepare','audit']:
        s=sub.add_parser(name); s.add_argument('--years',type=int,nargs='+',default=list(YEARS),choices=YEARS)
        if name=='download': s.add_argument('--kinds',nargs='+',choices=['votes','summary','totals','bu','detail'],default=['votes','summary','totals'])
    sub.add_parser('storage')
    s=sub.add_parser('prepare-reference',help='Prepare first-turn references for the three second-turn experiments')
    s.add_argument('--years',type=int,nargs='+',default=list(evaluation_years()),choices=evaluation_years())
    s=sub.add_parser('discover-governors',help='List second-round governor contests in the BU archives and write configs/governors.json')
    s.add_argument('--years',type=int,nargs='+',default=list(evaluation_years()),choices=evaluation_years())
    s.add_argument('--contests',type=Path,default=Path('configs/governors.json'))
    s=sub.add_parser('prepare-governors',help='Prepare second-round governor contests listed in configs/governors.json')
    s.add_argument('--contests',type=Path,default=Path('configs/governors.json'))
    s.add_argument('--only',nargs='+',help='Restrict to YEAR:UF items, e.g. 2018:SP')
    s=sub.add_parser('experiment-governors',help='Replay the three methods on prepared governor contests')
    s.add_argument('--contests',type=Path,default=Path('configs/governors.json'))
    s.add_argument('--only',nargs='+',help='Restrict to YEAR:UF items, e.g. 2018:SP')
    s.add_argument('--device',choices=['cpu','cuda'],default='cpu')
    s.add_argument('--mode',choices=['historical','simulated'],default='historical')
    s.add_argument('--seed',type=int,default=42)
    s.add_argument('--output',type=Path,required=True)
    s.add_argument('--grid-step',type=float,default=.01)
    s=sub.add_parser('tune',help='Grid search of the penalty multipliers on governor races, leave-one-year-out selection and tuned replays')
    s.add_argument('--contests',type=Path,default=Path('configs/governors.json'))
    s.add_argument('--output',type=Path,required=True)
    s.add_argument('--workers',type=int)
    s.add_argument('--reuse-grid',action='store_true',help='Reuse <output>/grid.parquet instead of recomputing it')
    s.add_argument('--grid-step',type=float,default=.01)
    for name in ['smoke','experiment']:
        s=sub.add_parser(name)
        s.add_argument('--year',type=int,default=2026,choices=evaluation_years())
        s.add_argument('--device',choices=['cpu','cuda'],default='cuda')
        s.add_argument('--mode',choices=['historical','simulated'],default='simulated')
        s.add_argument('--seed',type=int,default=42)
        s.add_argument('--output',type=Path,required=True)
        s.add_argument('--milestones',type=float,nargs='+',default=load_study()['smoke_milestones'])
        s.add_argument('--grid-step',type=float,help='Additional grid spacing as a fraction, e.g. .01')
    return p


def main():
    p=parser(); a=p.parse_args()
    try:
        if a.command=='download':
            failures=download(a.root,a.years,a.kinds)
            return 1 if failures else 0
        if a.command=='storage':
            rows=storage_estimate(a.root)
            print(json.dumps({k:sum(x.get('bytes',0) for x in rows if x.get('kind')==k and x.get('status')==200) for k in ['votes','totals','bu']},indent=2)); return 0
        if a.command=='audit':
            rows=audit_all(a.root,a.years)
            return 1 if any(r.get('totals',{}).get('status')=='mismatch' for r in rows) else 0
        if a.command=='tune':
            return tune(a)
        if a.command in {'discover-governors','prepare-governors','experiment-governors'}:
            return governors(a)
        elections=json.loads(a.config.read_text())
        if a.command=='prepare-reference':
            for year in a.years:
                cfg=elections[str(year)]
                prepare_first_turn_reference(a.root,year,(cfg['candidate_a'],cfg['candidate_b']))
            return 0
        if a.command=='prepare':
            rows=prepare_all(a.root,elections,a.years)
            return 1 if any(r.get('status')=='missing_source' for r in rows) else 0
        marks=a.milestones
        if a.grid_step is not None:
            if not 0<a.grid_step<=1: raise ValueError('--grid-step must be in (0,1]')
            marks=sorted(set(marks+np.arange(a.grid_step,1.,a.grid_step).tolist()+[1.]))
        run_experiment(a.root,a.year,elections,a.output,a.device,a.mode,a.seed,marks)
        return 0
    except (ValueError,OSError,RuntimeError,KeyError) as e:
        print(f'Error: {e}',file=sys.stderr); return 1

def tune(a):
    import pandas as pd
    from .governor import load_contests
    from .download import atomic_json
    from . import tuning
    contests=load_contests(a.contests); out=a.output
    if a.reuse_grid: grid=pd.read_parquet(out/'grid.parquet')
    else:
        if out.exists(): raise ValueError(f'Output already exists: {out}; use --reuse-grid or a new path')
        grid=tuning.grid_search(a.root,contests,out,a.workers)
    folds=tuning.select(grid)
    atomic_json(out/'selection.json',{'criterion':'mean absolute error (pp) at 1%..50% of sections',
        'selection':'leave-one-year-out over governor contests; each contest weighs the same',
        'base':tuning.BASE,'grid':tuning.GRID,'default':tuning.DEFAULT,'folds':folds})
    for f in folds:
        print(f"{f['method']:>12} sem {f['held_out_year']}: {f['multipliers']} | teste {f['test_criterion_selected']:.3f} (padrão {f['test_criterion_default']:.3f})",flush=True)
    marks=sorted(set([.001,.002,.005]+np.arange(a.grid_step,1.,a.grid_step).round(10).tolist()+[1.]))
    tuning.run_tuned_governors(a.root,contests,folds,out/'governadores',[m for m in marks if m>=.01])
    tuning.run_tuned_presidential(a.root,evaluation_years(),folds,out/'presidente',marks)
    return 0


def governors(a):
    from .governor import discover, load_contests, prepare_contest
    from .download import atomic_json
    if a.command=='discover-governors':
        rows=discover(a.root,a.years)
        atomic_json(a.contests,{'office':'Governador','turn':2,'reference':'same-year first round',
            'finalists':'A = lower ballot number','contests':rows})
        print(f'{len(rows)} contests -> {a.contests}'); return 0
    rows=load_contests(a.contests)
    if a.only:
        wanted={tuple(x.split(':')) for x in a.only}
        rows=[r for r in rows if (str(r['year']),r['uf']) in wanted]
        if len(rows)!=len(wanted): raise ValueError(f'Unknown contests in --only: {a.only}')
    if a.command=='prepare-governors':
        metas=[prepare_contest(a.root,r) for r in rows]
        failed=[(m['year'],m['uf']) for m in metas if m['status']!='complete']
        if failed: print(f'Checks failed: {failed}',file=sys.stderr)
        return 1 if failed else 0
    from .state_experiment import run_contests
    marks=sorted(set(load_study()['smoke_milestones']+np.arange(a.grid_step,1.,a.grid_step).round(10).tolist()+[1.]))
    run_contests(a.root,rows,a.output,marks,a.device,a.mode,a.seed)
    return 0


if __name__=='__main__': sys.exit(main())
