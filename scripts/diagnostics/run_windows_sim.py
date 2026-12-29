r"""Run this checkout with an existing native Windows simulator Python.

For a WSL checkout, first use ``pushd \\wsl.localhost\DISTRO\path`` in cmd.exe.
Keep that temporary drive mapping alive until this process exits. USD relative
references fail through UNC paths; retaining the mapped asset path avoids that
without editing any USD files or copying an older project checkout.

Usage: <sim-python.exe> scripts\diagnostics\run_windows_sim.py <script> [args...]
"""
from __future__ import annotations

import importlib.metadata
import importlib.util
import os
from pathlib import Path
import runpy
import sys


def dependency_version(name: str) -> str:
    """Report source-tree Isaac extensions without importing them before Kit starts."""
    if name in ("isaaclab", "leisaac"):
        spec = importlib.util.find_spec(name)
        if spec is not None and spec.origin:
            parent = Path(spec.origin).parent.parent
            manifest, section = (("config/extension.toml", "package") if name == "isaaclab"
                                 else ("pyproject.toml", "project"))
            path = parent / manifest
            if path.is_file():
                if sys.version_info >= (3, 11):
                    import tomllib as toml
                else:
                    import toml

                package = toml.loads(path.read_text(encoding="utf-8"))[section]
                if section == "package" or package.get("name") == name:
                    return package["version"]
    return importlib.metadata.version(name)


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("Use a native Windows simulator Python, not WSL Python.")
    # resolve() turns a mapped drive back into UNC, which breaks USD references.
    root = Path(__file__).absolute().parents[2]
    if str(root).startswith("\\\\"):
        raise SystemExit("Map this checkout with cmd.exe pushd before launching.")
    if len(sys.argv) < 2:
        raise SystemExit("Expected a repository script followed by its arguments.")
    script = root / sys.argv[1]
    if not script.is_file():
        raise SystemExit(f"Script does not exist: {script}")
    os.chdir(root)
    sys.path.insert(0, str(root / "packages/simulator/src"))
    sys.path.insert(0, str(root))
    import simulator

    simulator.ASSETS_ROOT = root / "packages/simulator/assets"
    print("SOURCE_ROOT", root, flush=True)
    print("SIMULATOR_SOURCE", simulator.__file__, flush=True)
    print("ASSETS_ROOT", simulator.ASSETS_ROOT, flush=True)
    print("PYTHON", sys.executable, flush=True)
    print("VERSIONS", {name: dependency_version(name)
                       for name in ("isaacsim", "isaaclab", "leisaac", "lerobot")}, flush=True)
    # Recording callers must explicitly choose a fresh HF_LEROBOT_HOME.
    sys.argv = [str(script), *sys.argv[2:]]
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
