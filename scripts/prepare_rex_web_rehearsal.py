#!/usr/bin/env python3
"""Stage the minimal local rehearsal upload; this never calls Vercel or Neon."""
import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot_rehearsal_assets import ASSETS  # noqa: E402

_FILES = ('pilot_rehearsal_vercel.py', 'pilot_rehearsal.py', 'pilot_rehearsal_assets.py', 'pilot_startup.py')
_DEPENDENCIES = frozenset({
    'annotated-doc', 'annotated-types', 'anyio', 'fastapi', 'idna', 'opentelemetry-api',
    'psycopg', 'psycopg-binary', 'pydantic', 'pydantic-core', 'starlette', 'typing-extensions', 'typing-inspection',
})


def prepare(destination: Path) -> None:
    pins = dict(line.split('==', 1) for line in (ROOT / 'requirements-constraints.txt').read_text().splitlines()
                if line and line[0].isalpha() and '==' in line)
    if not _DEPENDENCIES <= pins.keys():
        raise RuntimeError('Reviewed rehearsal dependency pins are incomplete')
    destination.mkdir(mode=0o700, exist_ok=False)
    for name in _FILES:
        shutil.copyfile(ROOT / name, destination / name)
    for name, (body, _) in ASSETS.items():
        path = destination / 'public' / name.lstrip('/')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    dependencies = [f'{name}=={pins[name]}' for name in sorted(_DEPENDENCIES)]
    (destination / 'pyproject.toml').write_text(
        '[project]\nname = "rex-protected-web-rehearsal"\nversion = "0.0.0"\n'
        'requires-python = ">=3.12,<3.13"\ndependencies = ' + json.dumps(dependencies) + '\n'
        '[tool.vercel]\nentrypoint = "pilot_rehearsal_vercel:app"\n', encoding='utf-8',
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('new_directory', type=Path)
    prepare(parser.parse_args().new_directory)


if __name__ == '__main__':
    main()
