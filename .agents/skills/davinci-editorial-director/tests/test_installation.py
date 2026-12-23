#!/usr/bin/env python3
"""
Standalone installation & sabotage end-to-end simulation test.
1. Copies ONLY the skill folder (`davinci-editorial-director/`) into an isolated temp directory
   simulating `~/.claude/skills/davinci-editorial-director` (no repo root LICENSE or README).
2. Places an unrelated project file containing `VIDEO.md` and `ClipSkills` in a parent/sibling folder
   to prove standalone skill validation never leaks outside SKILL_ROOT.
3. Runs `scripts/verify_skill_package.py` in that isolated install and asserts PASS (exit 0).
4. Deliberately corrupts `assets/Filmic_RollOff.dctl` to `return make_float3(0.f, 0.f, 0.f);`
   in the temp install and re-runs `verify_skill_package.py`, asserting FAIL (exit != 0).
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]


def run_installation_tests() -> list[str]:
    errors: list[str] = []

    with tempfile.TemporaryDirectory() as tmp:
        sim_home = Path(tmp) / "simulated_user_home"
        # Decoy unrelated file outside SKILL_ROOT containing banned repo-level terms
        decoy_dir = sim_home / "unrelated_project"
        decoy_dir.mkdir(parents=True, exist_ok=True)
        (decoy_dir / "notes.md").write_text(
            "Unrelated notes mentioning VIDEO.md and ClipSkills and Walter Murch.",
            encoding="utf-8",
        )

        installed_skill = sim_home / ".claude" / "skills" / "davinci-editorial-director"
        shutil.copytree(
            SKILL_ROOT,
            installed_skill,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )

        validator = installed_skill / "scripts" / "verify_skill_package.py"
        res_clean = subprocess.run(
            [sys.executable, "-B", str(validator), "--skip-install-sim"],
            capture_output=True,
            text=True,
            cwd=str(sim_home),
        )
        if res_clean.returncode != 0:
            errors.append(
                f"Standalone installed verify_skill_package.py failed (rc={res_clean.returncode}):\n"
                f"{res_clean.stdout}\n{res_clean.stderr}"
            )

        # Now deliberately sabotage assets/Filmic_RollOff.dctl in the installed copy
        installed_dctl = installed_skill / "assets" / "Filmic_RollOff.dctl"
        orig_dctl = installed_dctl.read_text(encoding="utf-8")
        corrupted = re.sub(
            r"return\s+make_float3\([^;]+\);",
            "return make_float3(0.f, 0.f, 0.f);",
            orig_dctl,
        )
        installed_dctl.write_text(corrupted, encoding="utf-8")

        res_corrupt = subprocess.run(
            [sys.executable, "-B", str(validator), "--skip-install-sim"],
            capture_output=True,
            text=True,
            cwd=str(sim_home),
        )
        if res_corrupt.returncode == 0:
            errors.append(
                "CRITICAL: verify_skill_package.py returned PASS even after assets/Filmic_RollOff.dctl was corrupted!"
            )

    return errors


if __name__ == "__main__":
    errs = run_installation_tests()
    if errs:
        print("[FAIL] test_installation failed:")
        for e in errs:
            print(f"  - {e}")
        sys.exit(1)
    print("[PASS] test_installation passed (standalone global install + sabotage detection verified)!")
    sys.exit(0)
