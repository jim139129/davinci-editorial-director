# 08 · 逆向拉片拆解与基于证据的多维审片指南

本手册涵盖两大导演能力：**开工前定量拆解参考片的视听骨架（逆向拉片）**，以及**剪辑后基于可验证证据给时间线做严谨体检（多维审片）**。

---

## 第一部分：逆向拉片工程（Reference Video Teardown）

### 1. 达芬奇原生自动切点拉片与异步完成校验
1. **副本隔离保护**：将参考成片放入独立的拉片副本时间线（如 `Ref_Teardown_AI_v1`，严禁在用户主剪辑时间线上直接跑场景检测！），严格按 `09` 手册核验非空 `UniqueId` 已切换至拉片副本后，调用 `timeline.DetectSceneCuts()` 启动场景切点检测。
2. **异步状态轮询（防半成品统计）**：
   - `DetectSceneCuts()` 触发后，**必须轮询 `project.GetDetectSceneCutsStatus()`**（可能状态：`"Inactive"`、`"Analyzing"`、`"Complete"`、`"Cancelled"`）。
   - 当返回 `"Analyzing"` 时循环等待（设合理超时上限，如 60～120 秒）；若返回 `"Cancelled"`、超时或未达 `"Complete"` 即终止，**严禁在未确认 `"Complete"` 前直接统计镜头**，以免读到尚未切开的单条整片。
3. **提取结构与自行推算指标**：
   - 检测完成后调用 `describe_timeline(include_transcript=True)` 获取所有切分片段的起止帧范围（若素材尚未生成语音转写，需先触发转写或仅做纯视觉节奏拆解，切勿编造台词）。
   - 根据返回的片段帧范围与时间线帧率，**由 Agent 自行计算**全片及各段落的平均镜头时长（ASL）、最短/最长镜头极值与切点密度曲线。
4. **视觉抽样**：调用 `get_thumbnails` / `get_image` 抽检各段落代表帧的景别、构图重心、光比色调与字幕布局。

### 2. 拉片必拆六维指标（输出至 `reference-breakdown.md`）
使用 [video-teardown-template.md](../resources/video-teardown-template.md) 拆解以下六个可迁移维度：
1. **开头前 5 秒结构**：首帧视觉抓手、前 5 秒切点次数、开场信息切入方式。
2. **节奏指纹（ASL & Pacing Profile）**：开场、展开、高潮、留白各段的平均镜头时长与突变点。
3. **景别序列交替规律**：`WS（全景） / MS（中景） / CU（特写）` 的排列组合与缩放频次。
4. **声画结构覆盖率**：轨道分布特征（视是否有分轨信息标注已验证或推断）。
5. **色彩与光影签名**：明暗反差倾向、冷暖关系、人物肤色明度区间。
6. **字幕与包装布局**：字号比例、垂直位置、重点词强调频率。

---

## 第二部分：防幻觉审片铁律 —— 三级证据标注机制（Evidence-Gated QC）

**核心红线：AI 没有耳朵直接试听时间线实时混音回放，且静态抽帧看不见帧间动态伪影。严禁在缺乏直接证据时伪造“听感打分”或断言未观测到的瑕疵！**

### 1. 工具真实证据能力边界表（对齐 Resolve 21.2.2 接口）

| 工具 / 接口 | 可直接实证的事实（`VERIFIED`） | 仅能做结构推断的线索（`INFERRED`） | 无法独立判断、必须人工核实的盲区（`UNVERIFIED`） |
|---|---|---|---|
| `describe_timeline` (`include_transcript=True`) | 轨道与片段起止帧时长、黑场空隙（Gap）、`< 6 帧` 疑似误切碎帧、已有转写文本、`AMB` 功能层是否缺失片段、`DX` 与 `MX` 片段在时间轴上是否重叠 | 对白切点紧贴且 `AMB` 层无环境音片段 $\rightarrow$ **疑似**存在数字静音断层；`DX` 与 `MX` 重叠（尚未查属性增益时） $\rightarrow$ **疑似**需核查音乐避让 | 片段静态音量值（`describe_timeline` 不返回，需查 `item.GetProperties()`）、是否存在辅音“吞字”、切口“咔哒”声、BGM 是否含冲突歌词、侧链压缩是否有抽吸感 |
| `item.GetProperties()`（通过 `run_script`） | 读取音频片段的静态属性（如 **`AudioVolume`** 静态音量增益、声像 Pan 等） | 对白与音乐重叠且 `MX` 片段 `AudioVolume` 未做衰减 $\rightarrow$ **疑似**音乐压人声（除非在 Fairlight 调音台推子/母线做了避让） | Fairlight 轨道动态关键帧包络或第三方插件内部的实时动态压限听感 |
| `get_image` / `get_thumbnails` + `describe_grade` | 抽样静态帧的构图、视线象限、字幕位置与安全区、相邻镜头曝光/色温差异、节点树结构及是否双重挂载 CST | 低源帧率素材被设为低于原生下限的慢放 $\rightarrow$ **疑似**存在重复帧卡顿或光流果冻伪影 | 未抽帧区间的瞬时穿帮、运动过程中的画面抖动或光流撕裂动态观感 |
| `item.AnalyzeAudioLevels(standard)`（通过 `run_script`） | 传入由 `timeline.GetNormalizeAudioModes()` 获取的有效响度标准（**排除仅测峰值的 `"Sample Peak Program"` 与 `"True Peak"`**）后，测得的片段客观响度数据 | 客观电平异常偏高或与对白响度差过小 $\rightarrow$ **疑似**存在削波爆音或掩蔽风险 | 真实听感是否破音失真、底噪频谱是否刺耳、唇齿音是否过重 |

### 2. 强制三级证据状态标签
在审片报告的**每一条具体问题**前，必须标明以下三种证据状态之一：
- **`[VERIFIED · 已实证]`**：有 `get_image` 实际画面帧、`describe_timeline` 确凿帧结构、`describe_grade` 节点数据、`item.GetProperties()["AudioVolume"]` 属性值或 `item.AnalyzeAudioLevels(standard)` 实测数值直接证明。
- **`[INFERRED · 结构推断]`**：根据轨道排布、片段帧率/倍速比或静态属性合理推断出的高风险点，提示用户重点核查。
- **`[UNVERIFIED · 待人工核实]`**：涉及实时听感（吞字、爆音质感、音乐歌词打架、混音平衡）或连续动态流畅度，列出检查清单请剪辑师试听/回放确认。

> **诚实评分准则**：在六维评分中，若未执行片段级 `item.AnalyzeAudioLevels(standard)` / `item.GetProperties()` 且无外部音频测量输入，声音维度只输出轨道排布核查结论，分数栏必须填写 **`N/A（待人工试听确认）`**，严禁凭空编造具体分数！

---

## 第三部分：三遍式审片流程与裁决落地

### Pass 1：结构、叙事与参数风险扫描（`describe_timeline` + 可选 `item.GetProperties()`）
- **开场节奏**：结合题材检查前 10～15 秒是否存在拖沓寒暄（慢节奏艺术剧情片/沉浸 ASMR 除外）。
- **单调长镜与碎帧排查**：标记缺乏叙事动机的超长单一静止镜头，以及 **`< 6 帧`** 的疑似误切碎帧（高燃闪切/故障风段落除外）。
- **轨道与属性风险排查**：检查 `DX / AMB / SFX / MX` 四层功能音轨完整性、对白下是否有环境音铺底；如需核查重叠音乐片段的静态音量，通过 `run_script` 读取 `item.GetProperties()` 中的 `AudioVolume`。

### Pass 2：视觉文法、调色节点与包装抽检（`describe_grade` + `get_image`）
- **色彩管线核查**：用 `describe_grade` 检查是否存在 RCM 开启却重复挂 CST 节点的双重转换错误。
- **切点与邻近帧对比**：抽检关键场次/机位切点前后帧（`cut - 2f` 与 `cut + 2f`），核实是否违背 30°/180° 连续性、视线焦点是否顺畅、相邻镜头曝光与白平衡是否断层、字幕是否落入安全区。

### Pass 3：片段级客观响度抽测与人工试听清单汇总
- 若条件允许，先从 `timeline.GetNormalizeAudioModes()` 选取非纯峰值的有效响度标准（过滤掉 `"Sample Peak Program"` 和 `"True Peak"`），对关键片段调用 `item.AnalyzeAudioLevels(standard)`；将所有无法由静态图像、属性与响度证实的听觉检查项归入 `[UNVERIFIED · 待人工核实]` 试听清单。

### 三级修改裁决与安全打标策略
使用 [film-review-report-template.md](../resources/film-review-report-template.md) 输出三级裁决：
- 🟢 **`[KEEP · 保留]`** ｜ 🟡 **`[PATCH · 局部微调]`** ｜ 🔴 **`[RE-CUT · 重剪/替换]`**
- **纯审片默认零写入**：在纯审片诉求下，**默认仅输出审片诊断报告，不修改时间线也不自动刷入标记**。仅当用户明确确认“帮我打标到时间线”或“按方案自动修复”时，严格遵循 `09` 手册的 **7 步失败即停备份协议**，在**新建并校验过非空 `UniqueId` 的副本时间线**上打分色 Marker 或执行修改。
