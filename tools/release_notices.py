"""Collect installed dependency notices beside a release binary."""

from __future__ import annotations

import sys
import sysconfig
from importlib.metadata import distributions
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def main(destination: Path) -> None:
    """Archive the dependency inventory and installed license files."""
    inventory = [
        f"Python {sys.version.split()[0]}",
        "Collected from the build environment. It includes build-only dependencies.",
        "",
    ]
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        for distribution in sorted(distributions(), key=lambda item: item.metadata["Name"].lower()):
            name = distribution.metadata["Name"]
            if name.lower() == "sanguosha":
                continue
            inventory.append(f"{name}=={distribution.version}")
            for relative in distribution.files or ():
                filename = relative.name.lower()
                if not filename.startswith(("license", "copying", "notice")):
                    continue
                if ".." in relative.parts:
                    continue
                archive.write(distribution.locate_file(relative), f"{name}/{relative.as_posix()}")
        for license_path in (
            Path(sysconfig.get_path("stdlib")) / "LICENSE.txt",
            Path(sys.base_prefix) / "LICENSE.txt",
        ):
            if license_path.is_file():
                archive.write(license_path, "Python/LICENSE.txt")
                break
        archive.writestr("dependencies.txt", "\n".join(inventory) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
