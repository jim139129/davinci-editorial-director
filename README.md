# DaVinci Editorial Director · 达芬奇创意剪辑导演与审美总控技能包

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)
[![DaVinci Resolve](https://img.shields.io/badge/DaVinci%20Resolve%20Studio-21.2%2B%20MCP-orange.svg)](./.agents/skills/davinci-editorial-director/SKILL.md)

**DaVinci Editorial Director** 是一套以 **MIT 协议** 开源的 AI Agent 视频后期导演技能包，兼容 Antigravity、Claude Code、Cursor、Codex 等支持 `SKILL.md` 规范的智能体环境。

它将**「剪辑导演大脑（叙事结构、完播率节奏、连续性视听文法、调色美学、声音设计、逆向拉片与成片审片）」**与**「操作手脚（DaVinci Resolve Studio 21.2+ 原生 MCP）」**解耦并深度桥接，让智能体从“机械执行 API 的脚本工具”升级为“先确立视听意图、看画面验效果、严守非破坏性安全底线的后期导演”。

---

## 一、核心特性

- **渐进式按需加载（Progressive Disclosure）**：闲置时仅注入极简技能描述，零上下文负担；执行任务时由总控 [SKILL.md](./.agents/skills/davinci-editorial-director/SKILL.md) 按需路由加载对应的 1～3 册专项手册。
- **16 类主流与垂直视频全覆盖**：内置从口播评测、Vlog、商业 TVC、多机位播客到纪录片、婚礼快闪、电影预告片、录屏教程、信息流广告/UGC、长转短切片、音乐 MV/舞蹈、电竞集锦、FPV 航拍与美食手作 ASMR 的差异化剪辑策略。
- **防目标漂移与失败即停（Target-Locked Fail-Closed Safety）**：规划阶段锁定项目与源时间线唯一标识，执行前重核防误剪（防 TOCTOU 切换漂移），自动递增创建备份副本、隔离共享调色群组与同名 DCTL 覆写风险，任一步校验异常立即停止写入。
- **三级证据门槛审片（Evidence-Gated QC）**：结合 `describe_timeline`、`describe_grade`、`get_image`、`item.GetProperties()` 与 `item.AnalyzeAudioLevels(standard)`，强制区分 `[VERIFIED 已实证]`、`[INFERRED 结构推断]` 与 `[UNVERIFIED 待人工核实]`，杜绝未试听虚构音频打分。
- **经数值与 C++ 实编验证的电影感 DCTL**：随附 [Filmic_RollOff.dctl](./.agents/skills/davinci-editorial-director/assets/Filmic_RollOff.dctl)，内置宽色域负通道与暗灰阶符号不变性保护、中性灰零色偏保证、柔和高光肩部滚降与对立色度空间肤色相位保护。
- **风格记忆与技能包物理隔离**：通过四级优先级（`当前指令 > 项目级风格文件 > 用户全局偏好 > 默认经验基线`）在技能目录外部管理审美偏好，避免跨客户/跨项目风格污染与升级覆盖。

---

## 二、支持的 16 类视频题材

| 题材分组 | 覆盖视频类型 | 对应核心手册 |
|---|---|---|
| **通用叙事与商业表达** | 1. 口播科普/深度评测 · 2. Vlog/旅拍纪实 · 3. 产品宣传/商业 TVC · 4. 多机位访谈/播客 · 5. 剧情短片 · 6. 高燃混剪/蒙太奇 | `01` ～ `04` |
| **强弧线纪实与预告** | 7. 纪录片/人物专题/视频论文 · 8. 婚礼电影/峰会活动快闪 · 9. 电影预告片/游戏与新品先导片 | `10` |
| **高效率知识与转化** | 10. 软件录屏/编程开发教程/课程 · 11. 信息流转化广告/电商种草/UGC · 12. 长播客/直播转竖屏高光切片 | `11` |
| **强感官律动与动作** | 13. 音乐 MV/现场 Live/舞蹈 · 14. 游戏实况/电竞 Fragmovie · 15. 体育赛事/极限运动/FPV 航拍 · 16. 美食烹饪/手作匠人/沉浸 ASMR | `12` |

---

## 三、目录结构

```text
.
├── LICENSE                                                  # 仓库级 MIT 开源许可证
├── README.md                                                # 项目说明文档
└── .agents/
    └── skills/
        └── davinci-editorial-director/
            ├── LICENSE                                      # 技能包独立 MIT 许可证（便于单目录拷贝分发）
            ├── SKILL.md                                     # 总控调度入口：四大准则 + 五步导演闭环 + 路由表
            ├── references/                                  # 12 册专业知识、垂直类型导演与 MCP 桥接手册
            │   ├── 01-story-hook-and-retention.md           # 16类视频定型矩阵、黄金开场 Hook、留存结构与文稿粗剪三遍法
            │   ├── 02-cutting-craft-and-film-grammar.md     # 切点四级优先序、切点动机、J/L-Cut、自然气口、连续性文法与视线引导
            │   ├── 03-ab-roll-and-multicam.md               # 素材五维盘点、B-Roll 声画对位与时长、双机位/访谈反应镜头文法
            │   ├── 04-pacing-rhythm-and-speed.md            # 宏观节奏波形、音乐重剪与提前2帧卡点、精确源帧率慢放与变速规范
            │   ├── 05-color-grading-and-dctl.md             # YRGB/RCM双模式节点树、邻近帧匹配、肤色保护与安全 DCTL 规范
            │   ├── 06-sound-design-and-fairlight.md         # Fairlight四层功能音轨(4/8轨映射)、Room Tone、平滑避让与 LUFS 标准
            │   ├── 07-motion-captions-and-anti-ai.md        # 去“AI廉价味”十项排查与题材例外、横竖屏安全区、Fusion 缓动手感
            │   ├── 08-teardown-and-film-review.md           # 异步场景切点逆向拉片与三级证据多模态审片指南
            │   ├── 09-resolve21-mcp-execution-bridge.md     # Resolve 21.2.2+ MCP精确接口、目标防漂移备份协议与分色Marker规范
            │   ├── 10-genre-documentary-event-and-trailer.md # 垂直类型(一)：纪录片/视频论文、婚礼与活动快闪、电影预告片/先导片
            │   ├── 11-genre-tutorial-ads-and-repurposing.md  # 垂直类型(二)：软件录屏/编程教程、信息流广告/UGC、长转短高光切片
            │   └── 12-genre-mv-gaming-action-and-asmr.md     # 垂直类型(三)：音乐MV/舞蹈Live、游戏电竞集锦、极限FPV航拍、美食ASMR
            ├── resources/                                   # 只读配套交付模板
            │   ├── style-profile-template.md                # 外部项目级/个人级风格档案只读初始化模板
            │   ├── edit-plan-template.md                    # 含目标项目/时间线 ID 指纹锁定的剪辑导演方案模板
            │   ├── video-teardown-template.md               # 参考片逆向拉片报告模板
            │   └── film-review-report-template.md           # 含三级证据状态与人工试听移交清单的审片诊断报告模板
            ├── assets/                                      # 可直接部署的调色着色器资产
            │   └── Filmic_RollOff.dctl                      # 电影感柔和高光滚降、减法色彩密度与肤色保护 DCTL 源码
            ├── scripts/                                     # 自检与发布校验脚本
            │   ├── verify_skill_package.py                  # 独立技能包自检（仅扫描技能目录内部，全局安装后可独立运行）
            │   └── verify_repository.py                     # 仓库发布级完整校验
            └── tests/                                       # 自动化回归测试套件
                ├── test_dctl_math.py                        # DCTL 源码解析 + 本地 C++ 编译双擎回归与损坏拦截测试
                ├── test_timeline_safety.py                  # 目标漂移防护、空 UniqueId 拒绝与副本版本号自动递增单测
                └── test_installation.py                     # 模拟全局独立安装与外部文件隔离端到端测试
```

---

## 四、环境要求与安装方法

### 前置环境
- **DaVinci Resolve Studio 21.2+**（已通过菜单 `File -> Setup AI Assistants` 启用官方原生 MCP 服务，并打开目标工程）。
- 支持 `SKILL.md` 与 MCP 的智能体客户端（Antigravity、Claude Code、Cursor、Codex 等）。

### 安装方式

1. **项目工作区启用**：将仓库克隆至工作区（或将 `.agents/skills/davinci-editorial-director` 放入你的工程根目录），客户端将自动发现并按需激活。
2. **全局安装（跨所有工作区生效）**：
   - **Windows (PowerShell)**：
     ```powershell
     # Antigravity 全局技能目录
     New-Item -ItemType Directory -Force "$HOME\.gemini\config\skills" | Out-Null
     Copy-Item -Recurse -Force ".\.agents\skills\davinci-editorial-director" "$HOME\.gemini\config\skills\"

     # Claude Code 全局技能目录
     New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
     Copy-Item -Recurse -Force ".\.agents\skills\davinci-editorial-director" "$HOME\.claude\skills\"
     ```
   - **macOS / Linux (Bash / Zsh)**：
     ```bash
     # Antigravity 全局技能目录
     mkdir -p ~/.gemini/config/skills
     cp -R ./.agents/skills/davinci-editorial-director ~/.gemini/config/skills/

     # Claude Code 全局技能目录
     mkdir -p ~/.claude/skills
     cp -R ./.agents/skills/davinci-editorial-director ~/.claude/skills/
     ```

---

## 五、结合 DaVinci Resolve MCP 的常用指令示例

1. **基于证据的多模态成片审片体检**
   > “用审片模式全面检查当前打开的达芬奇时间线，配合 `describe_grade` 和抽帧看看切点连续性、视线、色调与字幕安全区，输出带证据状态的审片诊断报告。”
2. **先出剪辑导演方案，确认后自动建副本初剪**
   > “读取当前媒体池和时间线素材（包含语音转写），这期是科技数码深度评测，先锁定当前时间线出一份 `edit-plan.md` 剪辑思路（重点优化前 15 秒 Hook 和中段节奏），我确认后你再按安全协议自动创建副本时间线完成初剪。”
3. **达芬奇内自动场景切分与逆向拉片**
   > “帮我把参考片复制到一条独立拉片副本时间线上跑场景切点检测，等待检测完成后统计它的节奏指纹、景别交替和开头结构输出到 `reference-breakdown.md`，再映射成当前主素材的剪辑方案。”
4. **相邻镜头色彩匹配与安全 DCTL 调色**
   > “先用 `describe_grade` 和抽帧检查当前时间线各机位的色彩管理模式与曝光白平衡差异，在副本时间线新建本地调色版本，用 CDL 把相邻镜头匹配齐，再通过 `write_dctl` 部署唯一命名的电影感高光滚降+肤色保护 DCTL 并抽图验证。”
5. **保存项目专属或个人长期风格规范**
   > “把‘口播保留自然呼吸气口、B-Roll 进出错开 8 帧做 L/J-cut、禁用花哨转场’保存为当前工作区的 `davinci-project-style.md` 项目风格规范。”

---

## 六、自动化自检与回归测试

本仓库内置完整的自动化校验套件（支持 Python 3.10+；若本机装有 `g++` 或 `clang++`，将自动启用原生 C++ 编译实测 `.dctl` 源码）：

```bash
# 1. 独立技能包自检（在仓库内或拷贝至 ~/.claude/skills 等全局目录后均可独立运行）
python ./.agents/skills/davinci-editorial-director/scripts/verify_skill_package.py

# 2. 开源仓库发布级完整校验
python ./.agents/skills/davinci-editorial-director/scripts/verify_repository.py
```

---

## 七、开源协议与致谢

本项目采用 **[MIT License](./LICENSE)** 开源发布，支持自由使用、修改、分发与商业集成。

- **行业公开标准与官方规范参考**：
  - 音频响度与真峰值规范：ITU-R BS.1770 / EBU R128
  - 色彩交换数学规范：ASC CDL v1.2
  - 接口与着色器规范：Blackmagic Design DaVinci Resolve Studio 21 Scripting API、DaVinci Wide Gamut 色彩管线与 DCTL 开发规范
- **MIT 开源社区架构启发致谢**：
  感谢以下同样采用 **MIT License** 的开源项目在 Agent Skill 模块化组织与多场景工作流上的启发：
  [`ChaiWithJai/davinci-resolve-claude-skills`](https://github.com/ChaiWithJai/davinci-resolve-claude-skills)、[`social-media-skills/video-editing-skill`](https://github.com/social-media-skills/video-editing-skill)、[`social-media-skills/ugc`](https://github.com/social-media-skills/ugc)、[`6missedcalls/video-editing-skill`](https://github.com/6missedcalls/video-editing-skill)、[`LearnPrompt/carl-design`](https://github.com/LearnPrompt/carl-design)、[`iamaanahmad/agents-video-editing-skills`](https://github.com/iamaanahmad/agents-video-editing-skills)、[`EH-bitcoin/true-story-video`](https://github.com/EH-bitcoin/true-story-video)、[`scrmedia/wedding-edit-skills`](https://github.com/scrmedia/wedding-edit-skills)、[`calesthio/generative-media-skills`](https://github.com/calesthio/generative-media-skills)、[`SkillMedev/tutorial-video-studio`](https://github.com/SkillMedev/tutorial-video-studio)、[`creatify-ai/video-ad-generator`](https://github.com/creatify-ai/video-ad-generator)、[`guigulaoshi/music-video-director-skill`](https://github.com/guigulaoshi/music-video-director-skill)、[`ZiadAbdelkarim/beat-synced-edit`](https://github.com/ZiadAbdelkarim/beat-synced-edit)、[`Viprasol-Tech/claude-video-editing-skills`](https://github.com/Viprasol-Tech/claude-video-editing-skills)。
