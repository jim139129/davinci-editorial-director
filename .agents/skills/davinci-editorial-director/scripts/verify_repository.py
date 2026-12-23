#!/usr/bin/env python3
"""
Repository release validator for the MIT open-source repository hosting
`davinci-editorial-director`.
1. Runs full standalone `verify_skill_package.py` validation.
2. Verifies repository root `LICENSE` == `SKILL_ROOT/LICENSE` (MIT parity).
3. Verifies repository root `README.md` relative links and clean-room source filtering,
   scoping strictly to release artifacts (`README.md`, `LICENSE`, and `.agents/skills/davinci-editorial-director/**`)
   so unrelated user project files in the workspace are never falsely flagged.
"""

import argparse
import importlib.util
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]


def _load_pkg_validator():
    target = SKILL_ROOT / "scripts" / "verify_skill_package.py"
    spec = importlib.util.spec_from_file_location("_skill_verify_pkg", target)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {target}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_pkg_mod = _load_pkg_validator()
BANNED_SOURCE_PATTERN = _pkg_mod.BANNED_SOURCE_PATTERN
LINK_PATTERN = _pkg_mod.LINK_PATTERN
run_skill_verification = _pkg_mod.run_skill_verification


def resolve_repo_root(explicit_root: str | None) -> Path | None:
    if explicit_root:
        return Path(explicit_root).resolve()
    # Expected layout inside repo: <repo>/.agents/skills/davinci-editorial-director
    if len(SKILL_ROOT.parents) >= 3 and SKILL_ROOT.parent.name == "skills":
        candidate = SKILL_ROOT.parents[2]
        if (candidate / "README.md").exists() and (candidate / "LICENSE").exists():
            return candidate
    return None


def verify_repository(repo_root: Path) -> list[str]:
    errors = run_skill_verification(skip_install_sim=False, quiet=False)

    root_lic = repo_root / "LICENSE"
    skill_lic = SKILL_ROOT / "LICENSE"
    if not root_lic.exists():
        errors.append(f"Missing repository root LICENSE at {root_lic}")
    elif root_lic.read_text(encoding="utf-8").strip() != skill_lic.read_text(encoding="utf-8").strip():
        errors.append("Repository root LICENSE and skill LICENSE contents differ.")

    readme = repo_root / "README.md"
    if not readme.exists():
        errors.append(f"Missing repository root README.md at {readme}")
    else:
        text = readme.read_text(encoding="utf-8")
        hit = BANNED_SOURCE_PATTERN.search(text)
        if hit:
            errors.append(f"Prohibited non-MIT term `{hit.group(0)}` found in root README.md")
        for m in LINK_PATTERN.finditer(text):
            rel_target = m.group(1).split("#")[0]
            if not (readme.parent / rel_target).resolve().exists():
                errors.append(f"Broken relative link in root README.md -> {rel_target}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate open-source repository release readiness.")
    parser.add_argument("--repo-root", help="Explicit path to repository root.")
    args = parser.parse_args()

    repo_root = resolve_repo_root(args.repo_root)
    if repo_root is None:
        print(
            "[ERROR] Repository root not detected (skill appears to be installed standalone). "
            "Run `verify_skill_package.py` for standalone verification, or pass `--repo-root <path>`."
        )
        return 2

    errors = verify_repository(repo_root)
    if errors:
        print("\n[FAIL] Repository release verification failed:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(f"\n[PASS] Repository release verification passed (`{repo_root}`)!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
