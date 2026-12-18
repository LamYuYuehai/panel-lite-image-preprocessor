"""Stage the independent public V291 overlay over the verified V29 runtime.

No local training directory or private model bundle is accepted by this installer.
"""
from pathlib import Path, PurePosixPath
import argparse, hashlib, json, os, shutil, subprocess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(site):
    source = Path(__file__).resolve().parent
    site = site.resolve()
    manifest_path = source / 'preprocessor-v291-release.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    assert manifest['format'] == 'imprint-v291-public-release-v1'
    assert manifest['private_models_published'] is False
    app = source / 'preprocessor-v291'
    assert {p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file()} == set(manifest['entries'])
    prepared = []
    for name, expected in manifest['entries'].items():
        rel = PurePosixPath(name)
        assert not rel.is_absolute() and '..' not in rel.parts and '\\' not in name and ':' not in name
        path = app / name
        assert not path.is_symlink() and path.resolve().is_relative_to(app.resolve())
        raw = path.read_bytes()
        assert len(raw) == expected['bytes'] and digest(path) == expected['sha256'], name
        prepared.append((name, raw))
    baseline = site / 'tools/preprocessor-v29'
    old_manifest = json.loads((source / 'preprocessor-v29-release.json').read_text(encoding='utf-8'))
    for name, expected in old_manifest['entries'].items():
        path = baseline / name
        assert path.is_file() and path.stat().st_size == expected['bytes'] and digest(path) == expected['sha256'], name
    target = site / 'tools/preprocessor-v291'
    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(baseline, target, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('board29.js', 'learning29.js', 'build.json', '*.pt', '*.pth'))
    for name, raw in prepared:
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    commit = os.environ.get('GITHUB_SHA') or subprocess.check_output(
        ['git', '-C', str(source.parent), 'rev-parse', 'HEAD'], text=True).strip()
    build = {'release': manifest['release'], 'commit_sha': commit,
             'manifest_sha256': digest(manifest_path),
             'public_baseline_sha256': manifest['public_baseline_sha256'],
             'github_actions': os.environ.get('GITHUB_ACTIONS') == 'true',
             'private_models_published': False,
             'default_weights': 'existing public V29 frozen D0; private V291 bundle is loaded on device'}
    (target / 'build.json').write_text(json.dumps(build, indent=2), encoding='utf-8')
    for name in ['deploy_v291.py', 'preprocessor-v291-release.json']:
        (site / 'tools' / name).unlink(missing_ok=True)
    print(json.dumps({'release': manifest['release'], 'verified_overlay_files': len(prepared),
                      'destination': 'tools/preprocessor-v291/', 'private_data': False}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--site', type=Path, required=True)
    install(parser.parse_args().site)
