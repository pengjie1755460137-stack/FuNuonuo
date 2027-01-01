"""Rebuild a fresh source tree's runtime data from its matching Mac app."""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from funuonuo import VERSION
from snapshots import validate_bundle
from tools.release_assets import asset_files


def restore(bundle, root=ROOT):
    target = root/'work'
    if target.exists() or target.is_symlink():
        raise FileExistsError('已有 work 目录，请改用全新解压的源码目录')
    validate_bundle(bundle, 'v'+VERSION)
    files = asset_files(bundle/'Contents/Resources', packaged=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        work = Path(tmp)/'work'
        for name, source in files.items():
            dest = work/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        asset_files(work)
        work.rename(target)
    return len(files)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    args = parser.parse_args()
    print('已恢复运行资源', restore(args.app), '个文件')
