# 09 · DaVinci Resolve 21.2+ MCP 实战桥接、安全回滚与避坑指南

本手册解决一个核心工程问题：**如何把剪辑思路与审美判断安全、准确地落地为 DaVinci Resolve Studio 21.2.2+ 原生 MCP 的工具调用，做到“失败即停、零污染原工程、接口精确对齐”。**

---

## 一、Resolve 21.2.2+ 原生 MCP 核心工具精确定义

在调用 `run_script` 编写自定义 Python/Lua 脚本前，优先使用原生 MCP 提供的专用工具，并严格注意其真实接口签名与参数行为：

1. **读时间线结构：`describe_timeline`**
   - 返回当前时间线的轨道布局、片段帧范围（入出点/时长）、标记点等结构化数据。
   - **转写文稿注意**：音频转写**默认关闭**！需要读取台词时必须显式传入 `include_transcript=True`，且前提是对应素材已在达芬奇内完成语音转写。
   - **边界澄清（不含片段静态音量）**：`describe_timeline` 不直接返回音频片段的静态增益值；若需检查片段静态音量，应通过 `run_script` 调用片段级接口 **`item.GetProperties()`** 读取 **`AudioVolume`** 属性。平均镜头时长（ASL）与切点密度等指标也需由 Agent 根据片段起止帧范围自行推算。
2. **读调色与看画面：`describe_grade` + `get_thumbnails` / `get_image`**
   - `describe_grade`：直接读取片段的节点图结构、色彩管理信息与调色元数据；调色诊断应**先调 `describe_grade` 核查管线与节点，再调 `get_image` 检视渲染画面**。
   - `get_thumbnails` / `get_image`：分别用于多镜头景别鸟瞰与指定时间码高清渲染静帧抽检。
3. **读写 LUT 与 DCTL：`write_dctl` / `generate_lut` / `list_luts`**
   - **精确查询方式**：枚举已有 LUT 调用 `list_luts()`；枚举已有 DCTL 调用 **`list_luts(kind="dctl")`**（注意：MCP 中**不存在** `list_dctls` 工具）。
   - **优先专用写入工具**：始终通过 `write_dctl` 与 `generate_lut` 写入资产，不要在脚本中硬编码操作系统路径直接写盘。
   - **严禁覆写共享同名文件**：`write_dctl` 支持覆写同名文件，一旦覆盖，**整个工程乃至原时间线中所有引用该 DCTL 的节点都会自动刷新改变**！每次生成或调整风格必须附加项目标识与递增版本号（如 `MyProj_FilmicRollOff_v1.dctl`）。
4. **异步场景切点检测：`Timeline.DetectSceneCuts()` + `project.GetDetectSceneCutsStatus()`**
   - 在**新建的独立拉片副本时间线**上调用 `timeline.DetectSceneCuts()` 后，场景分析可能是异步执行的，**严禁立即读取片段统计 ASL**！
   - 必须轮询 `project.GetDetectSceneCutsStatus()` 检查状态（返回值包括 `"Inactive"`、`"Analyzing"`、`"Complete"`、`"Cancelled"`）：当状态为 `"Analyzing"` 时有界等待；若出现 `"Cancelled"`、超时或异常回落至 `"Inactive"` 则中止统计并报错；仅在确认 `"Complete"` 后再调用 `describe_timeline` 统计镜头。
5. **片段级响度测量：`item.AnalyzeAudioLevels(standard)` + `timeline.GetNormalizeAudioModes()`**
   - `AnalyzeAudioLevels` 是 **TimelineItem（片段级）** 方法，且**必须传入有效的响度标准参数 `standard`**（不可省略该标准参数无参调用）。
   - 先通过 `modes = timeline.GetNormalizeAudioModes()` 获取当前支持的标准列表，做综合响度分析时**必须排除仅用于峰值分析的 `"Sample Peak Program"` 与 `"True Peak"` 模式**（应选取如 `ITU-R BS.1770-4` / `EBU R128` 等响度标准）。
6. **查接口必调：`get_docs`、`get_whats_new`、`search_scripting_api`、`get_scripting_api`**
   - `get_docs` 默认列出内置文档与 `"SKILLS.md"` 操作章节，可传 `section` 按节读取；调用不熟悉的 API 前务必先用 `search_scripting_api` 核对签名。

---

## 二、非破坏性安全事务协议（Target-Locked Fail-Closed Protocol）

Resolve Scripting API 的批量修改无法通过一次 `Ctrl+Z` 原子撤回；且在「AI 分析规划 $\rightarrow$ 等待确认 $\rightarrow$ 执行脚本」的间隙，用户可能在达芬奇界面里切换了当前激活的时间线甚至切换了项目（TOCTOU 目标漂移风险）。

任何写入/修改时间线或调色的任务，**必须在规划阶段先锁定目标项目与原时间线指纹，并在执行前重新核对一致后才允许创建副本，任一步不符立即中止写入（Fail-Closed）**：

```text
[规划期: 记录 expected_project_id 与 expected_timeline_id]
        │
        ▼
[1. 执行前重取当前项目与激活时间线 ID，若与规划期不一致立即中止（防剪错目标）]
        │
        ▼
[2. 扫描现有名称自动递增副本名] ──► [3. 创建副本并断言非空且新 UniqueId != 原 ID]
        │
        ▼
[4. 切换并断言激活 UniqueId == 副本 ID] ──► [5. 隔离共享调色群组 / 本地调色版本 / 唯一 DCTL 名]
        │
        ▼
[6. 执行修改并逐项校验返回值；任一关键步骤返回空/False/ID异常，立即停止一切写入]
```

### 防目标漂移、防空 ID 与自动递增备份标准代码（Python `run_script` 骨架）
```python
def get_project_identity(project) -> str:
    """获取当前项目稳定唯一标识：优先使用 Project.GetUniqueId()，兼容旧接口 RootFolder UniqueId + 项目名。"""
    if not project:
        raise RuntimeError("ABORT: 未检测到打开的达芬奇项目")
    if hasattr(project, "GetUniqueId"):
        pid = project.GetUniqueId()
        if not isinstance(pid, str) or not pid.strip():
            raise RuntimeError("ABORT: 无法获取有效的 Project UniqueId")
        return pid.strip()

    mp = project.GetMediaPool() if hasattr(project, "GetMediaPool") else None
    rf = mp.GetRootFolder() if (mp and hasattr(mp, "GetRootFolder")) else None
    rf_id = rf.GetUniqueId() if (rf and hasattr(rf, "GetUniqueId")) else ""
    pname = project.GetName() if hasattr(project, "GetName") else ""
    if not isinstance(rf_id, str) or not rf_id.strip() or not isinstance(pname, str) or not pname.strip():
        raise RuntimeError("ABORT: 无法构建有效的项目唯一指纹 (RootFolder ID / Project Name 为空)")
    return f"{rf_id.strip()}::{pname.strip()}"


def capture_planning_target(resolve) -> tuple[str, str, str]:
    """在 Stage 1/2 分析与规划阶段调用，锁定目标项目 ID 与目标时间线 ID。"""
    project = resolve.GetProjectManager().GetCurrentProject()
    project_id = get_project_identity(project)
    tl = project.GetCurrentTimeline()
    if not tl:
        raise RuntimeError("ABORT: 当前无激活时间线")
    tl_id = tl.GetUniqueId()
    if not isinstance(tl_id, str) or not tl_id.strip():
        raise RuntimeError("ABORT: 无法获取有效的目标时间线 UniqueId")
    return project_id, tl_id.strip(), (tl.GetName() or "Timeline")


def create_verified_backup_timeline(
    resolve,
    expected_project_id: str,
    expected_timeline_id: str,
    tag: str = "AI",
):
    """在 Stage 3 执行阶段调用：强制核对当前项目与时间线未发生漂移后，再创建并切换至递增副本。"""
    if not isinstance(expected_project_id, str) or not expected_project_id.strip():
        raise RuntimeError("ABORT: 缺少规划阶段锁定的 expected_project_id")
    if not isinstance(expected_timeline_id, str) or not expected_timeline_id.strip():
        raise RuntimeError("ABORT: 缺少规划阶段锁定的 expected_timeline_id")

    project = resolve.GetProjectManager().GetCurrentProject()
    current_project_id = get_project_identity(project)
    if current_project_id != expected_project_id.strip():
        raise RuntimeError(
            f"ABORT: 目标项目已变化（预期 {expected_project_id}，当前 {current_project_id}），已停止写入以防跨项目误操作"
        )

    orig_tl = project.GetCurrentTimeline()
    if not orig_tl:
        raise RuntimeError("ABORT: 当前无激活时间线")

    # Step 1: 严格拒绝空 ID，并核对当前激活时间线仍为规划阶段分析的目标时间线 A（防切到 B 后误剪 B）
    orig_id = orig_tl.GetUniqueId()
    if not isinstance(orig_id, str) or not orig_id.strip():
        raise RuntimeError("ABORT: 无法获取有效原时间线 UniqueId，拒绝执行修改")
    orig_id = orig_id.strip()
    if orig_id != expected_timeline_id.strip():
        raise RuntimeError(
            f"ABORT: 当前激活时间线已变化（规划目标 ID={expected_timeline_id}，当前激活 ID={orig_id}），已停止写入以防剪错时间线"
        )

    # Step 2: 枚举已有时间线名称，自动递增版本号防止与已有 _AI_v1 冲突
    orig_name = orig_tl.GetName() or "Timeline"
    existing_names = set()
    tl_count = int(project.GetTimelineCount() or 0)
    for idx in range(1, tl_count + 1):
        tl_obj = project.GetTimelineByIndex(idx)
        if tl_obj and tl_obj.GetName():
            existing_names.add(tl_obj.GetName())

    version_num = 1
    while f"{orig_name}_{tag}_v{version_num}" in existing_names:
        version_num += 1
    backup_name = f"{orig_name}_{tag}_v{version_num}"

    # Step 3: 创建副本并强校验副本对象与新 UniqueId（拒绝空 ID 或与原 ID 相同）
    dup_tl = orig_tl.DuplicateTimeline(backup_name)
    if not dup_tl:
        raise RuntimeError(f"ABORT: DuplicateTimeline('{backup_name}') 失败，已停止写入")

    dup_id = dup_tl.GetUniqueId()
    if not isinstance(dup_id, str) or not dup_id.strip() or dup_id.strip() == orig_id:
        raise RuntimeError("ABORT: 副本时间线 UniqueId 无效或与原时间线冲突，已停止写入")
    dup_id = dup_id.strip()

    # Step 4: 切换时间线并严格核对当前激活 UniqueId == dup_id
    if not project.SetCurrentTimeline(dup_tl):
        raise RuntimeError("ABORT: 切换至副本时间线失败")

    active_tl = project.GetCurrentTimeline()
    active_id = active_tl.GetUniqueId() if active_tl else None
    if not isinstance(active_id, str) or active_id.strip() != dup_id or active_id.strip() == orig_id:
        raise RuntimeError("ABORT: 副本激活态 UniqueId 核验失败，拒绝执行修改")

    return active_tl, backup_name
```

### 共享资源与调色隔离三项必查
1. **本地调色版本核验（Local Color Version）**：调用 `item.AddVersion("AI_Grade_v1", 0)`（`0` 代表本地版本 Local Version，严防污染 Remote Version 远程全局调色）后，必须核验当前激活版本已切换成功。
2. **共享调色群组（Color Groups）保护**：修改群组级节点（Group Pre-Clip / Post-Clip）会同步改变原时间线及其他时间线里属于同一 Group 的所有镜头！自动化调色默认**仅操作副本时间线片段的 Clip 级本地节点**；确需改动共享 Group 时必须事先获得用户明确授权。
3. **外部 LUT / DCTL 唯一命名**：调用 `write_dctl` 或 `generate_lut` 时附加项目名与递增版本号，绝不覆写已有生产文件。

---

## 三、全包统一技术基准参数（Single Source of Truth）

| 技术项 | 全包统一基准值 | 明确的题材例外条件 |
|---|---|---|
| **疑似误切碎帧（Flash-Frame）阈值** | **`< 6 帧`**（24fps 下约 `< 0.25s`）报警排查 | 高燃混剪极速断奏段、预告片 Act 3 闪切或故意设计的故障视觉风除外 |
| **四层功能音轨架构** | **`DX 对白层` / `AMB 环境层` / `SFX 音效层` / `MX 音乐层`** | 简单单人项目映射为 4 单轨（`A1 DX`、`A2 AMB`、`A3 SFX`、`A4 MX`）；标准双轨组项目映射为 8 轨（`A1-A2 DX`、`A3-A4 AMB`、`A5-A6 SFX`、`A7-A8 MX`） |
| **片尾收束规范** | 横屏中长片与叙事短片默认留 **`1.0 ～ 2.0s`** 视觉与音乐尾音余韵 | 追求高重播率的竖屏无缝循环切片（Seamless Loop Shorts）按首尾节拍闭环齐切 |
| **调色节点结构** | 手动 `DaVinci YRGB` 用 **6 节点（含首尾 CST）**；全局 `RCM / ACES` 用 **4 节点（禁建首尾 CST）** | 严禁在 RCM 开启状态下重复挂载技术还原 CST/LUT |
| **时间线打标（Markers）触发策略** | **剪辑执行模式**：对 API 受限项自动在副本时间线打移交 Marker；<br>**纯审片模式**：默认只输出文字报告（零写入），仅在用户确认后在副本时间线写入审片 Marker | 绝不未经确认直接在用户原始主时间线上批量刷入审片标记 |

---

## 四、能力边界矩阵与优雅降级策略

| 创意后期需求 | MCP 可直接自动化完成 | API 常见限制 / 陷阱 | 优雅降级与高质感落地策略 |
|---|---|---|---|
| **粗剪组装与防跳切** | 媒体池分箱色标、按 `describe_timeline(include_transcript=True)` 入出点新组时间线、设置静态重构图缩放（如 1.15x）。 | 复杂多轨交错波纹删减易导致下游音画错位。 | 在新建副本时间线上按规划好的 EDL 先铺 `V1/DX` 主干，再将 B-Roll 覆盖至 `V2`，保持主干同步基准稳固。 |
| **转场与 J/L-Cut** | 放置基础转场、独立轨道排布。 | 素材首尾余量（Handles）不足时 `AddTransition()` 会**静默缩短或失败**。 | 组装片段时预留 ≥12～24 帧余量；无法通过脚本稳妥滑移音画切点处，打 🔵 **Blue Marker** 注明建议帧偏移。 |
| **动态关键帧与曲线变速** | 静态属性（固定缩放/位置/静态倍速）。 | Inspector 动态贝塞尔关键帧曲线与非线性 Speed Ramp 支持受限（先查 `get_whats_new`）。 | 包装动画优先用带缓动的 Fusion 合成；高帧率曲线变速打 🟣 **Purple Marker** 注明推荐曲线与 Optical Flow 设置。 |
| **调色与镜头匹配** | `describe_grade` 读节点、节点 **CDL** 平衡、`write_dctl` / `generate_lut` / `list_luts(kind="dctl")` 管理唯一命名风格资产、应用 `.drx` 静帧。 | 无法从零交互式手绘 Power Window 遮罩、曲线控制点、HSL Qualifier 或启动面部跟踪。 | CDL 对齐相邻镜头曝光色温 + [Filmic_RollOff.dctl](../assets/Filmic_RollOff.dctl) 塑造影调；局部遮罩与跟踪打 🟡 **Yellow Marker** 移交人工。 |
| **声音分层与响度** | 按 `DX / AMB / SFX / MX` 四层分轨排布、`item.GetProperties()` 核查 `AudioVolume`、`item.AnalyzeAudioLevels(standard)` 片段响度分析。 | 细粒度 Fairlight 插件内部动态包络与听感瑕疵无法仅靠脚本闭环。 | 在 `AMB` 功能层铺好 Room Tone、对齐 `SFX` 时间点、分段设置 `MX` 避让音量基准，关键混音交界打 🟢 **Green Marker** 交人工试听精修。 |

---

## 五、分色时间线标记规范（Marker Color Protocol）

- 🔵 **Blue（剪辑与节奏微调）**：J-Cut / L-Cut 帧级错位建议、气口呼吸帧微调、动作切点帧精修。
- 🩵 **Cyan（画面与 B-Roll 补充）**：口播缺乏视觉支撑处，建议替换或补拍的 B-Roll 画面与景别。
- 🟣 **Purple（变速与动效曲线）**：Speed Ramping 变速曲线关键点（需开启 Optical Flow / Speed Warp）、复杂平滑运镜关键帧。
- 🟡 **Yellow（二级调色与局部光影）**：需手绘 Power Window 压暗背景、面部跟踪眼神光、HSL Qualifier 二级选色。
- 🟢 **Green（声音试听与混音）**：需人耳试听确认的对白接缝交叉淡化、重音 SFX 融合度、BGM 避让过渡与母线 LUFS 终检。
- 🔴 **Red（审片警告与质量风险）**：已核实的跳切/越轴、素材脱机、源帧率不足强行慢放导致的重复帧风险，或待人工试听排查的疑似音频碰撞区。
