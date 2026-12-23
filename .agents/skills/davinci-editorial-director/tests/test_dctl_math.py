#!/usr/bin/env python3
"""
Direct source-level regression test for assets/Filmic_RollOff.dctl.
1. Verifies byte-parity between assets/Filmic_RollOff.dctl and the fenced C block in 05-color-grading-and-dctl.md.
2. Directly parses & transpiles the real .dctl source file into executable Python AST (zero external dependencies)
   so ANY corruption in assets/Filmic_RollOff.dctl (e.g. `return make_float3(0.f, 0.f, 0.f);`) is immediately caught.
3. When a local C++ compiler (g++, clang++, or cl) is available, ALSO #includes and compiles assets/Filmic_RollOff.dctl
   as native C++ and cross-checks 1,000+ wide-gamut / negative / split-tone / HDR / skin-tone vectors against the
   independent Python reference oracle (< 1e-5 tolerance).
4. Runs a self-sabotage check confirming a corrupted DCTL copy fails verification.
"""

import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
DCTL_PATH = SKILL_ROOT / "assets" / "Filmic_RollOff.dctl"
COLOR_DOC_PATH = SKILL_ROOT / "references" / "05-color-grading-and-dctl.md"


# --- Independent Python Reference Oracle ---

def ref_smooth_step(edge0: float, edge1: float, x: float) -> float:
    denom = max(edge1 - edge0, 1e-5)
    t = min(max((x - edge0) / denom, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def ref_apply_contrast_and_rolloff(x: float, contrast: float, pivot: float, roll: float) -> float:
    if x <= 0.0:
        return x
    c = pivot * math.pow(x / pivot, contrast)
    knee = 0.75
    if c > knee and roll > 0.0:
        excess = c - knee
        c = knee + (excess / (1.0 + excess * roll * 2.0))
    return c


def ref_compute_skin_mask(r_pos: float, g_pos: float, b_pos: float, luma: float, sat: float) -> float:
    cr = r_pos - luma
    cb = b_pos - luma
    if math.hypot(cr, cb) < 1e-4:
        return 0.0
    angle = math.atan2(-cb, cr)
    hue_gate = 1.0 - ref_smooth_step(0.22, 0.55, abs(angle - 0.56))
    sat_gate = ref_smooth_step(0.05, 0.15, sat) * (1.0 - ref_smooth_step(0.65, 0.88, sat))
    luma_gate = ref_smooth_step(0.04, 0.12, luma)
    return hue_gate * sat_gate * luma_gate


def oracle_transform(
    p_r: float,
    p_g: float,
    p_b: float,
    p_contrast: float = 1.08,
    p_pivot: float = 0.40,
    p_highlight_roll: float = 0.35,
    p_color_density: float = 0.15,
    p_skin_protect: float = 0.80,
    p_split_warm_cool: float = 0.00,
) -> tuple[float, float, float]:
    r = ref_apply_contrast_and_rolloff(p_r, p_contrast, p_pivot, p_highlight_roll)
    g = ref_apply_contrast_and_rolloff(p_g, p_contrast, p_pivot, p_highlight_roll)
    b = ref_apply_contrast_and_rolloff(p_b, p_contrast, p_pivot, p_highlight_roll)

    r_pos, g_pos, b_pos = max(r, 0.0), max(g, 0.0), max(b, 0.0)
    max_pos = max(r_pos, g_pos, b_pos)
    min_pos = min(r_pos, g_pos, b_pos)
    sat = min(max((max_pos - min_pos) / max(max_pos, 0.02), 0.0), 1.0)

    luma = 0.2126 * r_pos + 0.7152 * g_pos + 0.0722 * b_pos
    skin_mask = ref_compute_skin_mask(r_pos, g_pos, b_pos, luma, sat)
    effect_scale = 1.0 - (skin_mask * min(max(p_skin_protect, 0.0), 1.0))

    density_atten = sat * p_color_density * 0.30 * effect_scale
    density_factor = min(max(1.0 - density_atten, 0.75), 1.0)

    r = (r * density_factor) if (r > 0.0) else r
    g = (g * density_factor) if (g > 0.0) else g
    b = (b * density_factor) if (b > 0.0) else b

    if abs(p_split_warm_cool) > 1e-5:
        min_raw = min(r, g, b)
        gamut_gate = ref_smooth_step(0.0, 0.095, min_raw)
        black_guard = ref_smooth_step(0.0, 0.06, luma)
        shadow_w = black_guard * (1.0 - ref_smooth_step(0.06, p_pivot, luma))
        highlight_w = ref_smooth_step(p_pivot, min(p_pivot + 0.45, 0.95), luma)
        delta = (highlight_w - shadow_w) * p_split_warm_cool * effect_scale * gamut_gate
        r += delta
        b -= delta
        g -= delta * ((0.2126 - 0.0722) / 0.7152)

    return (r, g, b)


# --- Direct DCTL Source Transpiler (Executes actual .dctl text directly in Python) ---

def build_callable_from_dctl_source(dctl_text: str):
    """Transpiles actual DCTL C source text into a live Python callable so edits/bugs in .dctl are executed."""
    ui_defaults: dict[str, float] = {}
    lines_out: list[str] = []

    # Strip C comments
    clean = re.sub(r"//.*", "", dctl_text)
    clean = re.sub(r"/\*.*?\*/", "", clean, flags=re.S)

    for m in re.finditer(
        r"DEFINE_UI_PARAMS\(\s*(\w+)\s*,[^,]+,\s*DCTLUI_SLIDER_FLOAT\s*,\s*([+-]?\d+(?:\.\d+)?f?)",
        clean,
    ):
        name = m.group(1)
        val = float(m.group(2).rstrip("fF"))
        ui_defaults[name] = val
        lines_out.append(f"{name} = {val!r}")

    clean = re.sub(r"DEFINE_UI_PARAMS\([^)]*\)\s*", "", clean)

    # Extract __DEVICE__ functions
    func_pattern = re.compile(
        r"__DEVICE__\s+(?:float3|float)\s+(\w+)\s*\(([^)]*)\)\s*\{", re.M
    )
    pos = 0
    while True:
        m = func_pattern.search(clean, pos)
        if not m:
            break
        fn_name = m.group(1)
        raw_args = m.group(2)
        arg_names = [
            a.strip().split()[-1] for a in raw_args.split(",") if a.strip()
        ]
        # Find matching closing brace
        brace_start = m.end() - 1
        depth = 0
        end_idx = brace_start
        for i in range(brace_start, len(clean)):
            if clean[i] == "{":
                depth += 1
            elif clean[i] == "}":
                depth -= 1
                if depth == 0:
                    end_idx = i
                    break
        body = clean[brace_start + 1 : end_idx]
        pos = end_idx + 1

        lines_out.append(f"def {fn_name}({', '.join(arg_names)}):")
        indent = "    "
        # Convert simple C statements line-by-line
        for raw_line in body.splitlines():
            stmt = raw_line.strip()
            if not stmt:
                continue
            if stmt == "}":
                indent = indent[:-4] if len(indent) > 4 else "    "
                continue
            if stmt.startswith("} else"):
                indent = indent[:-4]
                lines_out.append(f"{indent}else:")
                indent += "    "
                continue
            # Strip float literal suffixes like 1.0f, 1e-5f, 0.f (without touching identifiers like _atan2f)
            stmt = re.sub(r"(?<![A-Za-z_])(\d+(?:\.\d*)?(?:e[+-]?\d+)?)[fF]\b", r"\1", stmt)
            stmt = re.sub(r"(?<![A-Za-z_])(\.\d+(?:e[+-]?\d+)?)[fF]\b", r"\1", stmt)
            # Strip leading `float ` type declarations
            stmt = re.sub(r"^float\s+", "", stmt)
            # Convert ternary `cond ? a : b` -> `(a if cond else b)`
            stmt = re.sub(
                r"=\s*\(([^?]+)\)\s*\?\s*([^:;]+)\s*:\s*([^;]+);",
                r"= (\2 if (\1) else \3)",
                stmt,
            )
            if stmt.startswith("if ") or stmt.startswith("if("):
                cond = stmt[stmt.find("(") + 1 : stmt.rfind(")")]
                cond = cond.replace("&&", " and ").replace("||", " or ")
                lines_out.append(f"{indent}if {cond}:")
                indent += "    "
                continue
            stmt = stmt.rstrip(";")
            lines_out.append(f"{indent}{stmt}")

    py_src = "\n".join(lines_out)
    namespace = {
        "_fmaxf": max,
        "_fminf": min,
        "_powf": math.pow,
        "_fabs": abs,
        "_hypotf": math.hypot,
        "_atan2f": math.atan2,
        "make_float3": lambda x, y, z: (float(x), float(y), float(z)),
    }
    exec(py_src, namespace)

    def runner(r: float, g: float, b: float, **overrides) -> tuple[float, float, float]:
        saved = {k: namespace[k] for k in ui_defaults}
        try:
            for k, v in overrides.items():
                namespace[k] = float(v)
            return namespace["transform"](1920, 1080, 0, 0, float(r), float(g), float(b))
        finally:
            namespace.update(saved)

    return runner


# --- Native C++ Compiler Harness (Compiles actual assets/Filmic_RollOff.dctl when g++/clang++/cl exists) ---

CPP_HARNESS_TEMPLATE = r"""
#include <cmath>
#include <cstdio>
#include <algorithm>

struct float3 { float x, y, z; };
static inline float3 make_float3(float x, float y, float z) { return {x, y, z}; }
static inline float _fmaxf(float a, float b) { return a > b ? a : b; }
static inline float _fminf(float a, float b) { return a < b ? a : b; }
static inline float _powf(float a, float b) { return std::pow(a, b); }
static inline float _fabs(float a) { return std::fabs(a); }
static inline float _hypotf(float a, float b) { return std::hypot(a, b); }
static inline float _atan2f(float a, float b) { return std::atan2(a, b); }

#define __DEVICE__
#define DCTLUI_SLIDER_FLOAT 0
#define DEFINE_UI_PARAMS(name, label, type, defval, minval, maxval, step) static float name = (float)(defval);

#include "TARGET_DCTL_FILE"

int main() {
    float r, g, b, c, p, hr, cd, sp, sw;
    while (std::scanf("%f %f %f %f %f %f %f %f %f", &r, &g, &b, &c, &p, &hr, &cd, &sp, &sw) == 9) {
        p_Contrast = c;
        p_Pivot = p;
        p_HighlightRoll = hr;
        p_ColorDensity = cd;
        p_SkinProtect = sp;
        p_SplitWarmCool = sw;
        float3 out = transform(1920, 1080, 0, 0, r, g, b);
        std::printf("%.7f %.7f %.7f\n", out.x, out.y, out.z);
    }
    return 0;
}
"""


def find_cpp_compiler() -> tuple[str, list[str]] | None:
    for cxx in ("g++", "clang++"):
        path = shutil.which(cxx)
        if path:
            return (cxx, [path, "-O2", "-std=c++17"])
    return None


def generate_test_vectors() -> list[tuple[float, float, float, float, float, float, float, float, float]]:
    vectors = []
    rgb_samples = [
        (0.0, 0.0, 0.0),
        (0.18, 0.18, 0.18),
        (0.40, 0.40, 0.40),
        (0.75, 0.75, 0.75),
        (1.0, 1.0, 1.0),
        (2.5, 2.5, 2.5),
        (8.0, 8.0, 8.0),
        (-0.1, 0.001, 0.0),
        (-0.1, 0.0001, 0.0),
        (-0.1, 0.000022, 0.0),
        (-0.01, 2.0, 0.5),   # Round-2 split-tone negative channel edge case!
        (0.015, 2.0, 0.5),   # Near-zero positive channel under negative split-tone!
        (0.075, 0.075, 0.075),  # Exact dark-gray extreme split-tone regression point!
        (-0.25, -0.05, 0.0),
        (0.52, 0.36, 0.27),  # Natural skin tone
        (0.72, 0.51, 0.41),  # Bright skin tone
        (0.15, 0.45, 0.85),  # Sky blue
        (0.85, 0.12, 0.10),  # Saturated red
    ]
    # Dense dark-gray & shadow ramp sweep [0.001 .. 0.150] to catch any subtle non-positive dip under extreme split-toning
    dark_ramp = [round(0.001 + i * 0.003, 5) for i in range(50)] + [0.075]
    for v in dark_ramp:
        rgb_samples.append((v, v, v))
        rgb_samples.append((v, min(v * 3.0, 1.0), min(v * 1.5, 1.0)))

    param_sets = [
        (1.08, 0.40, 0.35, 0.15, 0.80, 0.00),   # Defaults
        (1.08, 0.40, 0.35, 0.15, 0.80, 0.08),   # Max warm split
        (1.08, 0.40, 0.35, 0.15, 0.80, -0.08),  # Max cool split
        (1.40, 0.60, 0.00, 0.50, 0.00, 0.08),   # Max contrast + max pivot + max warm split
        (1.40, 0.60, 0.00, 0.50, 0.00, -0.08),  # Max contrast + max pivot + max cool split
        (0.80, 0.18, 1.00, 0.50, 0.00, 0.08),   # Min contrast + min pivot + max warm split
        (1.35, 0.32, 0.80, 0.45, 0.00, 0.06),   # Unprotected heavy look
        (1.35, 0.32, 0.80, 0.45, 0.95, 0.06),   # Protected heavy look
        (0.85, 0.50, 0.00, 0.00, 0.50, -0.05),  # Low contrast
    ]
    for c, p, hr, cd, sp, sw in param_sets:
        for r, g, b in rgb_samples:
            vectors.append((r, g, b, c, p, hr, cd, sp, sw))
    return vectors


def validate_dctl_file(dctl_file: Path, run_cpp: bool = True) -> list[str]:
    errors: list[str] = []
    if not dctl_file.exists():
        return [f"Missing DCTL asset file: {dctl_file}"]

    dctl_text = dctl_file.read_text(encoding="utf-8")
    try:
        dctl_fn = build_callable_from_dctl_source(dctl_text)
    except Exception as exc:
        return [f"Failed to parse/transpile DCTL source {dctl_file.name}: {exc}"]

    vectors = generate_test_vectors()

    # 1. Verify transpiled actual DCTL source matches reference oracle AND satisfies all math invariants
    for r, g, b, c, p, hr, cd, sp, sw in vectors:
        actual = dctl_fn(
            r,
            g,
            b,
            p_Contrast=c,
            p_Pivot=p,
            p_HighlightRoll=hr,
            p_ColorDensity=cd,
            p_SkinProtect=sp,
            p_SplitWarmCool=sw,
        )
        expected = oracle_transform(r, g, b, c, p, hr, cd, sp, sw)

        if any(math.isnan(v) or math.isinf(v) for v in actual):
            errors.append(f"NaN/Inf from DCTL source on {(r, g, b)}: {actual}")
            break

        if max(abs(a - e) for a, e in zip(actual, expected)) > 1e-5:
            errors.append(
                f"DCTL source diverged from reference oracle on {(r, g, b)} params={(c, p, hr, cd, sp, sw)}: "
                f"actual={actual} vs expected={expected}"
            )
            break

        # Strict channel sign invariance across ALL stages (including p_SplitWarmCool = +-0.08!)
        for idx, (in_c, out_c) in enumerate(zip((r, g, b), actual)):
            if in_c < 0.0 and out_c > 0.0:
                errors.append(f"Negative channel {idx} flipped positive on {(r, g, b)} sw={sw} -> {actual}")
            if in_c == 0.0 and abs(out_c) > 1e-7:
                errors.append(f"Zero channel {idx} shifted non-zero on {(r, g, b)} sw={sw} -> {actual}")
            if in_c > 0.0 and out_c <= 0.0:
                errors.append(f"Positive channel {idx} pushed <= 0 on {(r, g, b)} sw={sw} -> {actual}")

    # 2. Native C++ compile & execution check against the exact .dctl file on disk
    compiler_info = find_cpp_compiler() if run_cpp else None
    if compiler_info and not errors:
        _, cmd_prefix = compiler_info
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            copied_dctl = tmp_dir / "target.dctl"
            shutil.copy2(dctl_file, copied_dctl)
            cpp_file = tmp_dir / "harness.cpp"
            exe_file = tmp_dir / ("harness.exe" if os.name == "nt" else "harness")
            cpp_code = CPP_HARNESS_TEMPLATE.replace("TARGET_DCTL_FILE", copied_dctl.name)
            cpp_file.write_text(cpp_code, encoding="utf-8")

            comp = subprocess.run(
                [*cmd_prefix, str(cpp_file), "-o", str(exe_file)],
                capture_output=True,
                text=True,
                cwd=str(tmp_dir),
            )
            if comp.returncode != 0:
                errors.append(f"C++ compilation of {dctl_file.name} failed:\n{comp.stderr}")
            else:
                stdin_payload = "\n".join(
                    " ".join(f"{x:.7f}" for x in vec) for vec in vectors
                ) + "\n"
                proc = subprocess.run(
                    [str(exe_file)],
                    input=stdin_payload,
                    capture_output=True,
                    text=True,
                )
                if proc.returncode != 0:
                    errors.append(f"Compiled DCTL binary crashed:\n{proc.stderr}")
                else:
                    out_lines = [ln.strip() for ln in proc.stdout.strip().splitlines() if ln.strip()]
                    if len(out_lines) != len(vectors):
                        errors.append(f"C++ output count {len(out_lines)} != {len(vectors)}")
                    else:
                        for vec, line in zip(vectors, out_lines):
                            cpp_rgb = tuple(float(x) for x in line.split())
                            exp_rgb = oracle_transform(*vec)
                            if max(abs(a - e) for a, e in zip(cpp_rgb, exp_rgb)) > 2e-5:
                                errors.append(f"C++ vs Oracle mismatch on {vec[:3]}: C++={cpp_rgb} vs Ref={exp_rgb}")
                                break

    return errors


def run_all_dctl_tests() -> list[str]:
    errors: list[str] = []

    # A. Check doc fenced code block matches assets/Filmic_RollOff.dctl byte-for-byte
    if not DCTL_PATH.exists():
        return [f"Missing canonical DCTL file: {DCTL_PATH}"]
    canonical_src = DCTL_PATH.read_text(encoding="utf-8").strip()

    doc_text = COLOR_DOC_PATH.read_text(encoding="utf-8")
    c_blocks = re.findall(r"```c\r?\n(.*?)```", doc_text, flags=re.S)
    if not c_blocks:
        errors.append("No ```c DCTL block found in references/05-color-grading-and-dctl.md")
    elif c_blocks[0].strip() != canonical_src:
        errors.append("DCTL snippet in 05-color-grading-and-dctl.md is out of sync with assets/Filmic_RollOff.dctl!")

    # B. Validate real assets/Filmic_RollOff.dctl
    errors.extend(validate_dctl_file(DCTL_PATH, run_cpp=True))

    # C. Self-sabotage detection test: ensure `return make_float3(0.f, 0.f, 0.f);` MUST fail!
    with tempfile.TemporaryDirectory() as tmp:
        sabotaged = Path(tmp) / "Sabotaged.dctl"
        corrupted_src = re.sub(
            r"return\s+make_float3\([^;]+\);",
            "return make_float3(0.f, 0.f, 0.f);",
            canonical_src,
        )
        sabotaged.write_text(corrupted_src, encoding="utf-8")
        sabotage_errors = validate_dctl_file(sabotaged, run_cpp=False)
        if not sabotage_errors:
            errors.append("CRITICAL: Sabotaged DCTL (`make_float3(0,0,0)`) was NOT detected by validator!")

    return errors


if __name__ == "__main__":
    errs = run_all_dctl_tests()
    if errs:
        print("[FAIL] test_dctl_math failed:")
        for e in errs:
            print(f"  - {e}")
        sys.exit(1)
    compiler = find_cpp_compiler()
    engine_note = f"Python AST + Native {compiler[0]}" if compiler else "Python AST direct source transpiler"
    print(f"[PASS] test_dctl_math passed ({engine_note}, including negative split-tone & sabotage detection)!")
    sys.exit(0)
