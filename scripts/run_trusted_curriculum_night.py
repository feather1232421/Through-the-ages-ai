"""Fail-closed smoke -> 1000-round curriculum -> queued battle/audits."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from scripts.train_trusted_curriculum import write_json


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--checkpoint',type=Path,required=True)
    parser.add_argument('--control-checkpoint',type=Path,required=True)
    parser.add_argument('--dataset',type=Path,required=True)
    parser.add_argument('--resume',action='store_true')
    args=parser.parse_args()
    root=args.root.resolve()
    # Check all queued entry points before spending hours on training.
    from scripts.evaluate_lite import evaluate_checkpoints
    import scripts.summarize_lite_evaluations
    import scripts.audit_lite_economy
    (root/('resume-launch-lock' if args.resume else 'launch-lock')).mkdir()
    (root/'queue.pid').write_text(str(os.getpid()))
    common=[sys.executable,'-u','-m','scripts.train_trusted_curriculum',
        '--dataset',str(args.dataset),'--checkpoint',str(args.checkpoint),'--workers','8']
    jobs=[('smoke',common+['--rounds','8','--seed-base','11000000','--output',str(root/'smoke')]),
          ('train',common+['--rounds','1000','--seed-base','12000000','--output',str(root/'train'),
                          '--evaluations','--control-checkpoint',str(args.control_checkpoint)])]
    try:
        preflight=root/'evaluation-preflight.json'
        if not preflight.exists():
            write_json(root/'queue-state.json',dict(stage='evaluation-preflight',queue_pid=os.getpid(),time=time.time()))
            result=evaluate_checkpoints(args.checkpoint,args.checkpoint,seeds=(9939000,),
                device='cuda',include_random=False,archive_dir=root/'preflight-failures',
                replay_dir=root/'preflight-replays')
            assert len(result['head_to_head']['runs'])==2
            write_json(preflight,result)
        if args.resume:
            jobs=[('train',jobs[1][1]+['--resume'])]
        for name,command in jobs:
            with (root/f'{name}.log').open('a' if args.resume else 'x') as stream:
                process=subprocess.Popen(command,stdout=stream,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
                write_json(root/'queue-state.json',dict(stage=name,pid=process.pid,queue_pid=os.getpid(),time=time.time()))
                rc=process.wait()
            if rc:
                raise RuntimeError(f'{name} exited {rc}; subsequent jobs stopped')
            status=json.loads((root/name/'status.json').read_text())
            assert status['stage']=='complete'
            if name=='smoke':
                rows=[json.loads(p.read_text()) for p in sorted((root/name).glob('round-*.json'))]
                assert len(rows)==8 and all(r['used_decisions']==2048 for r in rows)
                seconds=sum(sum(r['timing'].values()) for r in rows)/8
                write_json(root/'smoke-summary.json',dict(rounds=8,mean_round_seconds=seconds,
                    estimated_training_hours=seconds*1000/3600,
                    note='estimate excludes queued evaluations, checkpoint I/O, and audits'))
        reports=sorted((root/'train').glob('eval-*.json'))
        assert len(reports)==4
        for module,filename,extra in [('scripts.summarize_lite_evaluations','long-report.md',['--long']),
                                       ('scripts.audit_lite_economy','economy-report.md',[])]:
            command=[sys.executable,'-m',module,'--reports',*map(str,reports),
                     '--output',str(root/filename),*extra]
            write_json(root/'queue-state.json',dict(stage=module,queue_pid=os.getpid(),time=time.time()))
            subprocess.run(command,check=True)
        write_json(root/'queue-state.json',dict(stage='complete',queue_pid=os.getpid(),time=time.time()))
    except Exception as error:
        write_json(root/'queue-state.json',dict(stage='failed',error=repr(error),queue_pid=os.getpid(),time=time.time()))
        raise


if __name__=='__main__':
    main()
