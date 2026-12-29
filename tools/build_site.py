"""Build a static Pages site from verified ESP firmware release assets."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from urllib.request import urlopen

from package_firmware import write_json


ROOT = Path(__file__).resolve().parent.parent
# ESP image header chip IDs and the address of the bootloader in a merged image.
CHIPS = {"esp32": ("ESP32", 0, 0x1000), "esp32s3": ("ESP32-S3", 9, 0x0000)}
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
RELEASE_TOKEN = r"[A-Za-z0-9][A-Za-z0-9_.-]*"


def match(entry, key, pattern):
    value = entry[key]
    if not re.fullmatch(pattern, value):
        raise ValueError(f"invalid {key} {value!r}")
    return value


def check_image(data, entry):
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("release asset SHA-256 does not match the catalog")

    family, chip_id, boot_offset = CHIPS[entry["chip"]]
    partition_offset = entry["partition_offset"]
    app_offset = entry["app_offset"]
    flash_mb = entry["flash_mb"]
    if not (boot_offset < partition_offset < app_offset < len(data) <= flash_mb * 1024**2):
        raise ValueError("invalid bootloader, partition, app, or flash size")

    for name, offset in [("bootloader", boot_offset), ("application", app_offset)]:
        header = data[offset:offset + 24]
        if len(header) != 24 or header[0] != 0xE9 or int.from_bytes(header[12:14], "little") != chip_id:
            raise ValueError(f"{name} at {offset:#x} is not an image for {family}")
        if name == "bootloader" and (1 << (header[3] >> 4)) != flash_mb:
            raise ValueError("bootloader flash size does not match the board profile")

    # An ESP-IDF partition entry starts with 0x50AA, then type, subtype,
    # address, size, label and flags. Require an app partition at the declared offset.
    for offset in range(partition_offset, min(partition_offset + 0xC00, app_offset), 32):
        partition = data[offset:offset + 32]
        if partition[:2] != b"\xaa\x50":
            break
        address = int.from_bytes(partition[4:8], "little")
        if partition[2] == 0 and address == app_offset:
            return family
    raise ValueError(f"partition table has no app partition at {app_offset:#x}")


def build(output, catalog_path, repository, assets):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError(f"invalid GitHub repository {repository!r}")
    entries = json.loads(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("catalog must contain at least one entry")

    public_catalog = []
    profiles = set()
    releases = f"https://github.com/{repository}/releases"
    shutil.copytree(ROOT / "site", output)
    for entry in entries:
        firmware = match(entry, "firmware", SLUG)
        target = match(entry, "target", SLUG)
        version = match(entry, "version", RELEASE_TOKEN)
        tag = match(entry, "release", RELEASE_TOKEN)
        asset = match(entry, "asset", r"[A-Za-z0-9][A-Za-z0-9_.-]*\.bin")
        if (firmware, target) in profiles:
            raise ValueError(f"more than one recommended version for {firmware}/{target}")
        profiles.add((firmware, target))

        if assets is None:
            with urlopen(f"{releases}/download/{tag}/{asset}", timeout=30) as response:
                data = response.read(entry["flash_mb"] * 1024**2 + 1)
        else:
            data = (assets / asset).read_bytes()
        try:
            family = check_image(data, entry)
        except (KeyError, ValueError) as error:
            raise ValueError(f"{firmware}/{target} ({tag}/{asset}): {error}") from error

        relative = Path("firmware", firmware, version, target)
        directory = output / relative
        directory.mkdir(parents=True)
        (directory / asset).write_bytes(data)
        write_json(directory / "manifest.json", {
            "name": f"{entry['name']} · {entry['board']}",
            "version": version,
            "new_install_prompt_erase": True,
            "new_install_improv_wait_time": 0,
            "builds": [{"chipFamily": family, "parts": [{"path": asset, "offset": 0}]}],
        })
        public_entry = {
            "name": entry["name"],
            "board": entry["board"],
            "description": entry["description"],
            "version": version,
            "manifest": f"./{relative.as_posix()}/manifest.json",
            "release": f"{releases}/tag/{tag}",
        }
        if "companion" in entry:
            public_entry["companion"] = entry["companion"]
        public_catalog.append(public_entry)
        print(f"Verified {firmware}/{target} {version} ({family}, {len(data):,} bytes)")

    write_json(output / "catalog.json", public_catalog)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="new directory for the built site")
    cli.add_argument("--catalog", type=Path, default=ROOT / "catalog.json")
    cli.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", "shvmm/esp-flasher"))
    cli.add_argument("--assets", type=Path, help="use local release assets during development")
    args = cli.parse_args()
    output = args.output.resolve()
    if output.exists():
        cli.error(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        staged = Path(scratch) / "site"
        build(staged, args.catalog, args.repository, args.assets)
        staged.rename(output)


if __name__ == "__main__":
    main()
