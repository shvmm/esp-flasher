"""Convert one ESP-IDF build per chip into one ESP Web Tools release."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')


def merge_build(build, release):
    build = build.resolve()
    data = json.loads((build / 'flasher_args.json').read_text(encoding='utf-8'))
    chip = data['extra_esptool_args']['chip']
    family = {'esp32': 'ESP32', 'esp32s3': 'ESP32-S3'}[chip]
    settings = data['flash_settings']
    files = sorted(data['flash_files'].items(), key=lambda item: int(item[0], 0))
    if any(str(part.get('encrypted')).lower() == 'true' for part in data.values() if isinstance(part, dict)):
        raise ValueError(f'Encrypted flash segments in {build} require a different install procedure')

    output = release / f'{chip}.bin'
    if output.exists():
        raise ValueError(f'The release already contains a {family} build')
    command = [
        sys.executable, '-m', 'esptool', '--chip', chip, 'merge-bin', '--output', str(output),
        '--flash-mode', settings['flash_mode'], '--flash-freq', settings['flash_freq'],
        '--flash-size', settings['flash_size'],
    ]
    for offset, relative in files:
        part = (build / relative).resolve(strict=True)
        if not part.is_file() or not part.is_relative_to(build):
            raise ValueError(f'Invalid flash part {relative!r}')
        command.extend((offset, str(part)))
    subprocess.run(command, check=True, cwd=build)

    manifest_build = {'chipFamily': family, 'parts': [{'path': output.name, 'offset': 0}]}
    build_info = {
        'chip': chip, 'file': output.name, 'size_bytes': output.stat().st_size,
        'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
        'flash_settings': settings,
        'source_parts': [{'offset': offset, 'file': name} for offset, name in files],
    }
    return manifest_build, build_info


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--name', required=True, help='name shown by the install dialog')
    cli.add_argument('--version', required=True, help='release identifier')
    cli.add_argument('--out', required=True, type=Path, help='new versioned directory for the release')
    cli.add_argument('--improv-wait-seconds', type=int, default=0,
                     help='time to wait for Improv Serial after flashing, 0 to skip')
    cli.add_argument('builds', nargs='+', type=Path, help='directories containing ESP-IDF flasher_args.json')
    args = cli.parse_args()
    if args.improv_wait_seconds < 0:
        cli.error('The Improv wait time must be nonnegative.')
    output = args.out.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        cli.error('The release directory already exists. Choose a new version.')

    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        release = Path(work) / 'release'
        release.mkdir()
        builds, records = zip(*(merge_build(build, release) for build in args.builds))
        write_json(release / 'manifest.json', {
            'name': args.name,
            'version': args.version,
            'new_install_prompt_erase': True,
            'new_install_improv_wait_time': args.improv_wait_seconds,
            'builds': builds,
        })
        write_json(release / 'build-info.json', {'version': args.version, 'images': records})
        release.rename(output)


if __name__ == '__main__':
    main()
