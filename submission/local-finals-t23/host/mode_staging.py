"""Mode-isolated staging file resolution for T23 standard vs fast-2d."""
from __future__ import annotations

from pathlib import Path


def standard_override_map(repo: Path) -> dict[str, Path]:
    """Return the standard-mode-only override files relative to repo."""
    return {
        "xk-main43.sh": repo / "build/20261111/renderer/standard/xk-main43.sh",
        "x1-input.sh": repo / "guest/standard/x1-input.sh",
        "y3-jwm-stock.sh": repo / "guest/standard/y3-jwm-stock.sh",
    }


def resolve_staged_files(repo: Path, launch_mode: str, variant: str = "file") -> list[tuple[Path, str]]:
    """Resolve the ordered list of (source_path, staged_name) for the requested mode.

    - In ``standard`` mode (``variant == 'file'``), the three validated standard
      overrides are selected from ``*/standard/`` while all other files come from
      the shared formal paths.
    - In ``fast-2d`` mode, all files come strictly from the shared formal paths so
      Fast2D preserves its unmodified original scripts and never inherits a prior
      standard-mode staging override.
    """
    if launch_mode not in ("standard", "fast-2d"):
        raise ValueError(f"Unsupported launch_mode: {launch_mode}")
    if variant not in ("file", "http"):
        raise ValueError(f"Unsupported variant: {variant}")
    if launch_mode == "fast-2d" and variant != "file":
        raise ValueError("fast-2d requires the file variant")

    driver = "xk-main43.sh" if variant == "file" else "xk-main24.sh"
    x4 = "xk-x4-cdp33.sh" if variant == "file" else "xk-x4-cdp22.sh"
    renderer = repo / "build/20261111/renderer"

    base_files: list[tuple[Path, str]] = [
        (repo / "pages/index.html", "index.html"),
        (repo / "guest/cdp-policy.sh", "cdp-policy.sh"),
        (repo / "guest/x1-input.sh", "x1-input.sh"),
        (repo / "guest/x2-xorg.sh", "x2-xorg.sh"),
        (repo / "guest/y3-jwm-stock.sh", "y3-jwm-stock.sh"),
        (renderer / "xk-net-t0.sh", "xk-net-t0.sh"),
        (renderer / x4, x4),
        (renderer / "xk-mem13.sh", "xk-mem13.sh"),
        (renderer / driver, driver),
        (repo / "build/20261111/browser/xk-pss-sample12.sh", "xk-pss-sample12.sh"),
        (repo / "guest/xkcdp36", "xkcdp36"),
    ]

    if launch_mode == "fast-2d":
        return base_files

    overrides = standard_override_map(repo)
    resolved: list[tuple[Path, str]] = []
    for src, name in base_files:
        override = overrides.get(name) if variant == "file" else None
        if override is not None:
            if not override.is_file():
                raise FileNotFoundError(f"Missing standard override file: {override}")
            resolved.append((override, name))
        else:
            resolved.append((src, name))
    return resolved
