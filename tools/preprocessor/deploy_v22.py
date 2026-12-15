"""Verify and install only the Image Preprocessor V2.3 public web bundle."""
from pathlib import Path, PurePosixPath
import argparse, hashlib, json, re, tempfile, zipfile

FORMAT = 'panel-lite-v22-public-model-bundle-v1'
FORBIDDEN = {'.git', '__pycache__', '.venv', 'local_data', 'sample_images', 'validation', 'fixtures', 'model_assets'}
PRIVATE_SUFFIXES = {'.jpg', '.jpeg', '.png', '.npz', '.npy', '.f32', '.pt', '.csv', '.pyc'}
# Exactly one audited, explicitly published inference checkpoint. Training data,
# optimizer snapshots and every other .pt path remain outside the public bundle.
PUBLIC_CHECKPOINTS = {
    'models/jet-drain-manual2000/inference.pt': '02b0fc5d880bf9b8d3d564bb408df9c73077181cfad837ae29aac16309dbe5f4',
}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def safe_name(name):
    p = PurePosixPath(name)
    if not name or '\\' in name or p.is_absolute() or '..' in p.parts or ':' in name:
        raise ValueError('Invalid public bundle path')
    if any(part in FORBIDDEN for part in p.parts) or (p.suffix.lower() in PRIVATE_SUFFIXES and name not in PUBLIC_CHECKPOINTS):
        raise ValueError('Non-public asset is not permitted: ' + name)
    return p

def install(manifest_path, destination):
    manifest_path = Path(manifest_path).resolve()
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest.get('format') != FORMAT:
        raise ValueError('Unsupported bundle manifest')
    root = Path(destination).resolve()
    root.mkdir(parents=True, exist_ok=True)
    entries = manifest['entries']
    if not isinstance(entries, dict) or len(entries) > 1000:
        raise ValueError('Invalid entry list')
    if not 0 < manifest['archive_bytes'] < 100 * 1024 * 1024:
        raise ValueError('Unexpected archive size')
    chunks = manifest['chunks']
    if not chunks or len(chunks) > 20:
        raise ValueError('Invalid archive chunk list')
    with tempfile.TemporaryFile() as archive:
        archive_hash = hashlib.sha256()
        total = 0
        for chunk in chunks:
            name = chunk['name']
            if not re.fullmatch(r'application\.zip\.\d{3}', name):
                raise ValueError('Invalid chunk filename')
            path = manifest_path.parent / name
            if path.is_symlink():
                raise ValueError('Symlink chunk is not permitted')
            data = path.read_bytes()
            if len(data) != chunk['bytes'] or digest(data) != chunk['sha256']:
                raise ValueError('Bundle chunk failed byte/SHA verification: ' + name)
            archive.write(data)
            archive_hash.update(data)
            total += len(data)
        if total != manifest['archive_bytes'] or archive_hash.hexdigest() != manifest['archive_sha256']:
            raise ValueError('Combined archive verification failed')
        archive.seek(0)
        with zipfile.ZipFile(archive) as z:
            names = z.namelist()
            if len(names) != len(set(names)) or set(names) != set(entries):
                raise ValueError('Archive entry set differs from public manifest')
            if z.testzip() is not None:
                raise ValueError('ZIP CRC verification failed')
            # Validate every byte before replacing any deployed application file.
            for name in names:
                safe_name(name)
                data = z.read(name)
                expected = entries[name]
                if len(data) != expected['bytes'] or digest(data) != expected['sha256']:
                    raise ValueError('Public file failed SHA verification: ' + name)
                if name in PUBLIC_CHECKPOINTS and digest(data) != PUBLIC_CHECKPOINTS[name]:
                    raise ValueError('Published checkpoint differs from the audited model: ' + name)
                info = z.getinfo(name)
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('Symlink entries are not permitted')
                target = (root / name).resolve()
                if not target.is_relative_to(root) or target == root:
                    raise ValueError('Output path escapes the preprocessor directory')
            for name in names:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
    # These transport files are copied by the unchanged public-tools staging
    # step; they are not browser runtime dependencies. Remove only these files
    # from the generated preprocessor output, never from the source repository.
    for name in ['deploy_v22.py', manifest_path.name, *[c['name'] for c in chunks]]:
        p = root / name
        if p.is_file() and not p.is_symlink():
            p.unlink()
    return {'ok': True, 'files': len(entries), 'archive_sha256': manifest['archive_sha256'],
            'release': manifest['release'], 'scope': 'tools/preprocessor only'}

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--destination', required=True)
    args = parser.parse_args()
    print(json.dumps(install(args.manifest, args.destination), sort_keys=True))
