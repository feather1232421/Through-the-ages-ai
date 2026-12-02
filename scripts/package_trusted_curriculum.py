"""Package every queued entry point, including the root battle dependency."""
import argparse
from pathlib import Path
import tarfile


def package(root, dataset, output):
    paths=[]
    for name in ('src','scripts','tests'):
        paths.extend(p for p in (root/name).rglob('*') if p.is_file()
                     and '__pycache__' not in p.parts and p.suffix not in ('.pyc','.pyo'))
    paths.append(root/'battle.py')
    paths.extend([dataset/'manifest.json',dataset/'report.md'])
    paths.extend(p for p in (dataset/'positions').rglob('*') if p.is_file())
    with tarfile.open(output,'x:gz') as archive:
        for path in sorted(set(paths)):
            archive.add(path,arcname=path.relative_to(root).as_posix())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    package(Path.cwd(),args.dataset.resolve(),args.output.resolve())
