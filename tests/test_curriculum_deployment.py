"""Queued evaluation/audits must import inside the deployed archive alone."""
import os
from pathlib import Path
import subprocess
import sys
import tarfile

from scripts.package_trusted_curriculum import package


def test_archive_includes_all_queue_entry_points(tmp_path):
    root=Path(__file__).resolve().parents[1]
    dataset=tmp_path/'dataset'
    dataset.mkdir()
    (dataset/'manifest.json').write_text('{}')
    (dataset/'report.md').write_text('test')
    (dataset/'positions').mkdir()
    # A temporary minimal source root keeps this test independent of private data.
    import shutil
    source=tmp_path/'source'
    source.mkdir()
    for name in ('src','scripts'):
        shutil.copytree(root/name,source/name,ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(root/'battle.py',source/'battle.py')
    shutil.copytree(dataset,source/'dataset')
    archive=tmp_path/'code.tar.gz'
    package(source,source/'dataset',archive)
    extracted=tmp_path/'extracted'
    with tarfile.open(archive) as tar:
        assert 'battle.py' in tar.getnames()
        tar.extractall(extracted,filter='data')
    env=dict(os.environ,PYTHONPATH=str(extracted/'src')+os.pathsep+str(extracted))
    subprocess.run([sys.executable,'-c',
        'import scripts.train_trusted_curriculum; import scripts.run_trusted_curriculum_night; '
        'import scripts.evaluate_lite; import scripts.summarize_lite_evaluations; '
        'import scripts.audit_lite_economy; import battle'],cwd=extracted,env=env,check=True)
