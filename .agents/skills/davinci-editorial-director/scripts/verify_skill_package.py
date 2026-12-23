#!/usr/bin/env python3
"""
Standalone-safe validator for `davinci-editorial-director`.
Scans ONLY inside `SKILL_ROOT` (never touches parent workspace/home directories),
so it runs cleanly both inside a source repo and after global installation into
`~/.claude/skills/davinci-editorial-director` or `~/.gemini/config/skills/...`.
"""

import argparse
import importlib.util
import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]


def _load_local_module(mod_name: str, rel_path: str):
    target = SKILL_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(mod_name, target)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module {mod_name} from {target}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_dctl_mod = _load_local_module("_skill_test_dctl_math", "tests/test_dctl_math.py")
_inst_mod = _load_local_module("_skill_test_installation", "tests/test_installation.py")
_safe_mod = _load_local_module("_skill_test_timeline_safety", "tests/test_timeline_safety.py")

find_cpp_compiler = _dctl_mod.find_cpp_compiler
oracle_transform = _dctl_mod.oracle_transform
run_all_dctl_tests = _dctl_mod.run_all_dctl_tests
run_installation_tests = _inst_mod.run_installation_tests
run_all_safety_tests = _safe_mod.run_all_safety_tests

BANNED_SOURCE_PATTERN = re.compile(
    r"Murch|默奇|Proferes|Glebas|影视飓风|ClipSkills|Openpod|vidmoat|AlterLab|"
    r"rea-video|VIDEO\.md|apparicio|Editroom|direct-eyes|color-logic"
)

REGRESSION_GUARD_PATTERNS = [
    (re.compile(r"< 8\s*帧"), "Conflicting `< 8 帧` threshold found (unified standard is `< 6 帧`)."),
    (re.compile(r"完播率立涨一倍"), "Unsubstantiated metric promise found."),
    (re.compile(r"user-style-profile\.md"), "Stale reference to mutable `user-style-profile.md` found."),
    (re.compile(r"\blist_dctls\b(?!`?\s*工具）|\s*工具)"), "Non-existent `list_dctls` tool prescribed."),
    (re.compile(r"AnalyzeAudioLevels\(\s*\)"), "Unparameterized `AnalyzeAudioLevels()` found (must be `item.AnalyzeAudioLevels(standard)`)."),
    (re.compile(r"A3\s*\(AMB\)"), "Hardcoded `A3 (AMB)` track conflict found (use functional `AMB` layer)."),
]

LINK_PATTERN = re.compile(r"\[[^\]]+\]\((\.[^)]+)\)")


def check_skill_files() -> list[str]:
    errors: list[str] = []

    # 1. Self-contained MIT LICENSE inside SKILL_ROOT
    skill_lic = SKILL_ROOT / "LICENSE"
    if not skill_lic.exists():
        errors.append("Missing LICENSE inside skill directory.")
    elif "MIT License" not in skill_lic.read_text(encoding="utf-8"):
        errors.append("Skill LICENSE does not contain MIT License header.")

    # 2. SKILL.md YAML frontmatter
    skill_md_path = SKILL_ROOT / "SKILL.md"
    if not skill_md_path.exists():
        return ["Missing SKILL.md"]
    skill_md = skill_md_path.read_text(encoding="utf-8")
    if not skill_md.startswith("---\n"):
        errors.append("SKILL.md missing YAML frontmatter.")
    else:
        fm = skill_md.split("---")[1]
        for field in ("name: davinci-editorial-director", "license: MIT", "description:"):
            if field not in fm:
                errors.append(f"SKILL.md frontmatter missing `{field}`.")

    # 3. Read-only style template check
    if (SKILL_ROOT / "resources" / "user-style-profile.md").exists():
        errors.append("Mutable `user-style-profile.md` must not exist inside resources/.")
    if not (SKILL_ROOT / "resources" / "style-profile-template.md").exists():
        errors.append("Missing read-only `resources/style-profile-template.md`.")

    # 4. Canonical DCTL asset check
    if not (SKILL_ROOT / "assets" / "Filmic_RollOff.dctl").exists():
        errors.append("Missing canonical DCTL asset `assets/Filmic_RollOff.dctl`.")

    # 5. Scan ONLY markdown files inside SKILL_ROOT
    skill_root_resolved = SKILL_ROOT.resolve()
    for md in sorted(SKILL_ROOT.rglob("*.md")):
        rel_name = md.relative_to(SKILL_ROOT)
        text = md.read_text(encoding="utf-8")

        hit = BANNED_SOURCE_PATTERN.search(text)
        if hit:
            errors.append(f"Prohibited non-MIT term `{hit.group(0)}` in {rel_name}")

        for pat, msg in REGRESSION_GUARD_PATTERNS:
            if pat.search(text):
                errors.append(f"{msg} ({rel_name})")

        for m in LINK_PATTERN.finditer(text):
            rel_target = m.group(1).split("#")[0]
            resolved = (md.parent / rel_target).resolve()
            if not resolved.exists():
                errors.append(f"Broken relative link in {rel_name} -> {rel_target}")
            else:
                try:
                    resolved.relative_to(skill_root_resolved)
                except ValueError:
                    errors.append(
                        f"Link escapes standalone SKILL_ROOT in {rel_name} -> {rel_target}"
                    )

    return errors


def run_skill_verification(skip_install_sim: bool = False, quiet: bool = False) -> list[str]:
    errors: list[str] = []
    errors.extend(check_skill_files())
    errors.extend(run_all_dctl_tests())
    errors.extend(run_all_safety_tests())
    if not skip_install_sim and not errors:
        errors.extend(run_installation_tests())

    if not quiet:
        compiler = find_cpp_compiler()
        cxx_label = f"Native C++ ({compiler[0]}) + Python AST" if compiler else "Python AST direct transpiler"
        print(f"=== Skill Package Verification (`{SKILL_ROOT.name}`) ===")
        print(f"  DCTL Engine : {cxx_label}")
        sample_cases = [
            ((0.4, 0.4, 0.4), 0.00),
            ((0.075, 0.075, 0.075), 0.08),
            ((-0.1, 0.000022, 0.0), 0.00),
            ((-0.01, 2.0, 0.5), 0.08),
            ((0.52, 0.36, 0.27), 0.06),
        ]
        for rgb, sw in sample_cases:
            out = oracle_transform(*rgb, p_split_warm_cool=sw)
            print(f"  DCTL in={rgb} split={sw:+.2f} -> out=({out[0]:.5f}, {out[1]:.5f}, {out[2]:.5f})")

        if errors:
            print("\n[FAIL] Skill package validation errors:")
            for err in errors:
                print(f"  - {err}")
        else:
            print("\n[PASS] Standalone skill package, DCTL source, timeline safety, and install isolation verified!")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate standalone davinci-editorial-director skill package.")
    parser.add_argument("--skip-install-sim", action="store_true", help="Internal flag used inside isolated install sub-test.")
    parser.add_argument("--quiet", action="store_true", help="Suppress stdout summary.")
    args = parser.parse_args()

    errs = run_skill_verification(skip_install_sim=args.skip_install_sim, quiet=args.quiet)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
