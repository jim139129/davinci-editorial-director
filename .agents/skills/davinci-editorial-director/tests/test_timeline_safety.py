#!/usr/bin/env python3
"""
Unit tests for the Target-Locked Fail-Closed Timeline Backup Protocol published in
references/09-resolve21-mcp-execution-bridge.md.
Directly extracts `get_project_identity`, `capture_planning_target`, and
`create_verified_backup_timeline` from the Markdown manual and tests:
1. Auto-incrementing backup names (_AI_v1, _AI_v2 -> _AI_v3)
2. TOCTOU Target Drift protection: aborts if user switched Timeline A -> B or Project A -> B
   between planning and execution!
3. Legacy Project objects without `GetUniqueId()` (RootFolder UniqueId + Project Name fallback)
4. Empty/whitespace/None UniqueId rejection on project, original timeline, duplicate timeline, and active timeline
5. DuplicateTimeline failure, SetCurrentTimeline failure, and wrong active timeline switch aborts.
"""

import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
BRIDGE_DOC = SKILL_ROOT / "references" / "09-resolve21-mcp-execution-bridge.md"


class MockTimeline:
    def __init__(self, name: str, unique_id, dup_factory=None):
        self._name = name
        self._uid = unique_id
        self._dup_factory = dup_factory

    def GetName(self):
        return self._name

    def GetUniqueId(self):
        return self._uid

    def DuplicateTimeline(self, new_name: str):
        if self._dup_factory is not None:
            return self._dup_factory(new_name)
        return MockTimeline(new_name, f"uid_{new_name}")


class MockFolder:
    def __init__(self, uid: str):
        self._uid = uid

    def GetUniqueId(self):
        return self._uid


class MockMediaPool:
    def __init__(self, root_uid: str):
        self._root = MockFolder(root_uid)

    def GetRootFolder(self):
        return self._root


class MockProject:
    def __init__(
        self,
        current_tl,
        project_uid="proj_uid_001",
        project_name="DemoProject",
        existing_tls=None,
        set_tl_ok=True,
        override_active_after_set=None,
    ):
        self._current = current_tl
        self._proj_uid = project_uid
        self._name = project_name
        self._timelines = list(existing_tls or ([current_tl] if current_tl else []))
        self._set_ok = set_tl_ok
        self._override_active = override_active_after_set

    def GetUniqueId(self):
        return self._proj_uid

    def GetName(self):
        return self._name

    def GetCurrentTimeline(self):
        return self._current

    def GetTimelineCount(self):
        return len(self._timelines)

    def GetTimelineByIndex(self, idx: int):
        return self._timelines[idx - 1]

    def SetCurrentTimeline(self, tl):
        if not self._set_ok:
            return False
        self._current = self._override_active if self._override_active is not None else tl
        return True


class LegacyMockProjectNoUid:
    """Simulates Resolve builds where Project lacks GetUniqueId() and uses RootFolder ID + Project Name."""

    def __init__(self, current_tl, root_uid="root_folder_001", project_name="LegacyProj"):
        self._current = current_tl
        self._mp = MockMediaPool(root_uid)
        self._name = project_name
        self._timelines = [current_tl] if current_tl else []

    def GetName(self):
        return self._name

    def GetMediaPool(self):
        return self._mp

    def GetCurrentTimeline(self):
        return self._current

    def GetTimelineCount(self):
        return len(self._timelines)

    def GetTimelineByIndex(self, idx: int):
        return self._timelines[idx - 1]

    def SetCurrentTimeline(self, tl):
        self._current = tl
        return True


class MockProjectManager:
    def __init__(self, project):
        self._project = project

    def GetCurrentProject(self):
        return self._project


class MockResolve:
    def __init__(self, project):
        self._pm = MockProjectManager(project)

    def GetProjectManager(self):
        return self._pm


def load_safety_helpers_from_manual():
    text = BRIDGE_DOC.read_text(encoding="utf-8")
    py_blocks = re.findall(r"```python\r?\n(.*?)```", text, flags=re.S)
    if not py_blocks:
        raise RuntimeError("No ```python block found in 09-resolve21-mcp-execution-bridge.md")
    ns = {}
    exec(py_blocks[0], ns)
    for required in ("get_project_identity", "capture_planning_target", "create_verified_backup_timeline"):
        if required not in ns:
            raise RuntimeError(f"`{required}` not found in manual code block")
    return ns["capture_planning_target"], ns["create_verified_backup_timeline"]


def run_all_safety_tests() -> list[str]:
    errors: list[str] = []
    try:
        capture_fn, backup_fn = load_safety_helpers_from_manual()
    except Exception as exc:
        return [str(exc)]

    # 1. Happy path + auto-incrementing version when _AI_v1 and _AI_v2 already exist
    orig = MockTimeline("Cut", "uid_orig_001")
    existing = [orig, MockTimeline("Cut_AI_v1", "uid_v1"), MockTimeline("Cut_AI_v2", "uid_v2")]
    proj = MockProject(orig, project_uid="proj_alpha", existing_tls=existing)
    resolve_obj = MockResolve(proj)
    exp_proj_id, exp_tl_id, _ = capture_fn(resolve_obj)
    active_tl, backup_name = backup_fn(resolve_obj, exp_proj_id, exp_tl_id)
    if backup_name != "Cut_AI_v3" or active_tl.GetUniqueId() != "uid_Cut_AI_v3":
        errors.append(f"Auto-increment backup failed: got name={backup_name}, id={active_tl.GetUniqueId()}")

    # 2. TOCTOU Timeline Drift: AI planned on Timeline A, user switched to Timeline B before execution
    tl_a = MockTimeline("TimelineA", "uid_tl_A")
    tl_b = MockTimeline("TimelineB", "uid_tl_B")
    proj_drift = MockProject(tl_a, project_uid="proj_alpha", existing_tls=[tl_a, tl_b])
    res_drift = MockResolve(proj_drift)
    p_id, t_id, _ = capture_fn(res_drift)
    # Simulate user clicking Timeline B in Resolve UI before execution runs
    proj_drift.SetCurrentTimeline(tl_b)
    try:
        backup_fn(res_drift, p_id, t_id)
        errors.append("CRITICAL: Failed to abort when user switched from Timeline A to Timeline B!")
    except RuntimeError:
        pass

    # 3. TOCTOU Project Drift: AI planned on Project Alpha, user opened Project Beta before execution
    proj_beta = MockProject(MockTimeline("TimelineA", "uid_tl_A"), project_uid="proj_beta")
    try:
        backup_fn(MockResolve(proj_beta), p_id, t_id)
        errors.append("CRITICAL: Failed to abort when active project changed from Alpha to Beta!")
    except RuntimeError:
        pass

    # 4. Legacy Project without Project.GetUniqueId() fallback & drift check
    leg_tl = MockTimeline("DocEdit", "uid_doc_1")
    leg_proj = LegacyMockProjectNoUid(leg_tl, root_uid="rf_100", project_name="DocFilm")
    leg_res = MockResolve(leg_proj)
    lp_id, lt_id, _ = capture_fn(leg_res)
    _, leg_backup = backup_fn(leg_res, lp_id, lt_id)
    if leg_backup != "DocEdit_AI_v1":
        errors.append(f"Legacy project backup failed: {leg_backup}")

    # 5. Must reject empty/None expected IDs, project IDs, and original timeline IDs
    for bad_val in ("", "   ", None):
        try:
            backup_fn(MockResolve(MockProject(orig)), bad_val, "uid_orig_001")
            errors.append(f"Failed to abort on empty expected_project_id: {bad_val!r}")
        except RuntimeError:
            pass
        try:
            backup_fn(MockResolve(MockProject(orig)), "proj_alpha", bad_val)
            errors.append(f"Failed to abort on empty expected_timeline_id: {bad_val!r}")
        except RuntimeError:
            pass
        try:
            capture_fn(MockResolve(MockProject(MockTimeline("Cut", bad_val), project_uid="proj_alpha")))
            errors.append(f"Failed to abort capture on invalid timeline UniqueId: {bad_val!r}")
        except RuntimeError:
            pass
        try:
            capture_fn(MockResolve(MockProject(orig, project_uid=bad_val)))
            errors.append(f"Failed to abort capture on invalid project UniqueId: {bad_val!r}")
        except RuntimeError:
            pass

    # 6. Must reject empty/None/duplicate UniqueId on duplicated timeline (even if active also has "")
    for bad_dup_uid in ("", "   ", None, "uid_orig_001"):
        t_orig = MockTimeline(
            "Cut",
            "uid_orig_001",
            dup_factory=lambda name, uid=bad_dup_uid: MockTimeline(name, uid),
        )
        try:
            backup_fn(MockResolve(MockProject(t_orig, project_uid="proj_alpha")), "proj_alpha", "uid_orig_001")
            errors.append(f"Failed to abort on invalid duplicate UniqueId: {bad_dup_uid!r}")
        except RuntimeError:
            pass

    # 7. Must abort if DuplicateTimeline returns None or SetCurrentTimeline fails or wrong active timeline
    t_fail_dup = MockTimeline("Cut", "uid_orig_001", dup_factory=lambda _: None)
    try:
        backup_fn(MockResolve(MockProject(t_fail_dup, project_uid="proj_alpha")), "proj_alpha", "uid_orig_001")
        errors.append("Failed to abort when DuplicateTimeline returned None")
    except RuntimeError:
        pass

    t_ok = MockTimeline("Cut", "uid_orig_001")
    try:
        backup_fn(
            MockResolve(MockProject(t_ok, project_uid="proj_alpha", set_tl_ok=False)),
            "proj_alpha",
            "uid_orig_001",
        )
        errors.append("Failed to abort when SetCurrentTimeline returned False")
    except RuntimeError:
        pass

    for wrong_active in (t_ok, MockTimeline("Other", "uid_wrong"), MockTimeline("Empty", "")):
        try:
            backup_fn(
                MockResolve(MockProject(t_ok, project_uid="proj_alpha", override_active_after_set=wrong_active)),
                "proj_alpha",
                "uid_orig_001",
            )
            errors.append(f"Failed to abort when active timeline stayed {wrong_active.GetUniqueId()!r}")
        except RuntimeError:
            pass

    return errors


if __name__ == "__main__":
    errs = run_all_safety_tests()
    if errs:
        print("[FAIL] test_timeline_safety failed:")
        for e in errs:
            print(f"  - {e}")
        sys.exit(1)
    print("[PASS] test_timeline_safety passed (TOCTOU project/timeline drift, empty IDs, auto-increment verified)!")
    sys.exit(0)
