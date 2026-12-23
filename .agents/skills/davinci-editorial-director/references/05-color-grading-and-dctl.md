# 05 · 达芬奇色彩科学、镜头匹配与 DCTL 调色美学

高级调色的第一标志不是“滤镜味有多浓”，而是**“整条片子几十个镜头像在同一个真实世界里拍出来的，且人物肤色干净通透、视觉重心一目了然”**。

---

## 一、调色三大原则（Colorist's Principles）

1. **先一级还原与匹配，后二级风格化（Balance Before Look）**
   曝光没齐、白平衡一冷一暖、黑位一高一低时，直接套 LUT 或风格化调色只会把色偏放大。
2. **人眼会视觉疲劳，相邻帧对比、节点元数据与示波器不会（Compare & Inspect）**
   切忌孤立盯着单帧盲调。调色前后应配合 MCP 的 `describe_grade`（核查当前色彩管理与节点信息）与 `get_image`（抽取**前一镜头尾帧**与**当前镜头首帧**对比亮度反差、色温冷暖和肤色倾向）。
3. **保护肤色与视觉重心（Skin Tone & Focal Hierarchy）**
   无论环境风格偏冷峻还是偏复古，人物健康肤色应在矢量示波器肤色线附近保持自然血色，避免肤色发绿、死灰或过饱和溢出。

---

## 二、色彩空间管理与双模式节点树规范（防双重转换冲突）

动手调色前，**必须先通过工程设置或 `describe_grade` 确认当前项目的色彩管理模式**。不同模式对应截然不同的节点树结构，**严禁混用导致双重色彩空间转换（Double CST）**：

### 模式 A：`DaVinci YRGB`（手动节点级色彩管理 —— 推荐精细控制）
工程未开启全局自动转换，由首尾 CST（Color Space Transform）节点显式构建 `DaVinci Wide Gamut (DWG) / DaVinci Intermediate` 宽色域三明治管线（**标准 6 节点**）：

```text
[01_CST_In] ──► [02_Exposure] ──► [03_WB_Match] ──► [04_Look_DCTL] ──► [05_Focus_Skin] ──► [06_CST_Out_Grain]
```

- `01_CST_In`：将相机源空间（如 S-Log3 / C-Log3 / V-Log / BRAW）统一转换至 `DWG / DaVinci Intermediate`（按需前置降噪）。
- `02_Exposure`：对齐主体曝光与反差（Rec.709 监看下人物受光面肤色一般参考 `55 ～ 70 IRE`，暗部保留细节不死黑）。
- `03_WB_Match`：用节点 CDL（`Slope` / `Offset` / `Power`）修正偏色，对齐相邻镜头冷暖与黑位。
- `04_Look_DCTL`：挂载风格化 DCTL 或胶片 Look（默认在片段本地节点操作，避免直接修改共享 Color Group 影响其他时间线，详见 `09` 安全规范）。
- `05_Focus_Skin`：局部光影重塑与肤色微调（若需 Power Window + 跟踪，打 🟡 Yellow Marker 移交人工）。
- `06_CST_Out_Grain`：从 `DWG / DaVinci Intermediate` 转换至交付空间（如 `Rec.709 Gamma 2.4` 或 `sRGB`），按需叠加微弱胶片颗粒。

### 模式 B：`DaVinci YRGB Color Managed (RCM)` 或 `ACES`（全局自动色彩管理）
工程已在底层自动完成输入到工作空间及输出空间的转换。此时采用**精简 4 核心节点，严禁在节点树首尾再建 CST 或套技术还原 LUT**：

```text
[01_Exposure] ──► [02_WB_Match] ──► [03_Look_DCTL] ──► [04_Focus_Grain]
```

---

## 三、色彩视觉层级建议（Color Hierarchy Heuristics）

- **减法色彩密度（Subtractive Density）**：高饱和色块适度收敛明度比荧光高亮更耐看，但必须严格限制衰减下限以防暗部死黑。
- **主次退让**：突出主体往往不靠拉高主体饱和度，而靠适度收敛杂乱背景的明度反差与艳度。
- **分题材色彩倾向参考**（依项目风格灵活调整）：
  - *科技评测 / 现代口播*：中性清透白平衡，柔和高光滚降，肤色干净。
  - *纪实人文 / 情绪叙事*：适度保留自然环境光比，克制的冷暖分离（Split-tone 建议 ≤ 15%）。
  - *美食烹饪 / 手作器物*：保护暖琥珀、鲜红与翠绿色相纯净度，避免暗部打入过多青绿冷色造成食物失鲜观感。

---

## 四、Resolve 21.2+ MCP 调色落地（`write_dctl` + CDL + `get_image`）

在 Resolve 21.2.2+ 原生 MCP 中，优先使用专用工具 **`describe_grade`**、**`write_dctl`**、**`generate_lut`** 与 **`list_luts`**（查询已有 DCTL 传 **`list_luts(kind="dctl")`**，注意不存在 `list_dctls` 工具）。

### 1. DCTL 编写五大数学与工程安全铁律
1. **禁止覆写共享同名文件**：调用 `write_dctl` 时使用带项目与递增版本标识的唯一文件名（如 `ProjName_FilmicRollOff_v1.dctl`），防止覆写文件导致原工程已挂载该文件的节点同步突变。
2. **全流程宽色域负值与符号不变性（Full-Pipeline Sign Invariance）**：
   - 反差阶段：负超色域值保持线性透传（`x <= 0.0f` 原样返回 `x`）；
   - 饱和度与密度阶段：仅在非负能量上计算饱和度，软门限 `_fmaxf(max_pos, 0.02f)` 杜绝近零除数放大，`density_factor` 严格钳制在 `[0.75f, 1.0f]` 且仅缩放正通道；
   - 冷暖分离阶段：通过 `gamut_gate = smooth_step(0.0f, 0.095f, _fminf(r, _fminf(g, b)))` 门控色温偏移（因三次 Hermite 曲线在 $t=3/4$ 处斜率比值上限为 $9/(8 \times 0.095) \times 0.08 \approx 0.947 < 1$，从微积分上严格保证任何正灰阶与暗部像素在 `±0.08` 极限冷暖分离下绝不会跌破 `0` 变成负值，同时任一通道 `<= 0.0f` 时偏移严格归零）！
3. **中性灰轴零色偏（Neutral Axis Invariance）**：默认参数下任意中性灰 `(v, v, v)` 输出严格保持 `R == G == B`；开启冷暖分离时，纯黑（`0.0`）与中灰支点（`Pivot`）偏移严格为 `0` 且维持 Rec.709 亮度守恒。
4. **独立肤色色相保护（Skin-Tone Hue Protection）**：在对立色度空间（`Cr/Cb`）构建暖橙红肤色相位窗口（`compute_skin_mask`），平滑衰减肤色区域的密度压暗与冷暖染色。
5. **独立资产与源码级回归校验**：标准 DCTL 源码独立维护于 [Filmic_RollOff.dctl](../assets/Filmic_RollOff.dctl)，下方代码块与该资产文件由自动化测试强制保持字节级一致，并经 C++ 实编与 Python 双擎回归测试校验。

### 2. 标准安全电影感滚降与肤色保护 DCTL（同步自 `assets/Filmic_RollOff.dctl`）
```c
// Canonical DCTL Asset: assets/Filmic_RollOff.dctl
// Deploy via Resolve 21.2+ MCP `write_dctl` tool using a unique project/version filename.
DEFINE_UI_PARAMS(p_Contrast, Contrast Slope, DCTLUI_SLIDER_FLOAT, 1.08, 0.80, 1.40, 0.01)
DEFINE_UI_PARAMS(p_Pivot, Midgray Pivot, DCTLUI_SLIDER_FLOAT, 0.40, 0.18, 0.60, 0.01)
DEFINE_UI_PARAMS(p_HighlightRoll, Highlight Soft Roll, DCTLUI_SLIDER_FLOAT, 0.35, 0.00, 1.00, 0.01)
DEFINE_UI_PARAMS(p_ColorDensity, Film Color Density, DCTLUI_SLIDER_FLOAT, 0.15, 0.00, 0.50, 0.01)
DEFINE_UI_PARAMS(p_SkinProtect, Skin Tone Protect, DCTLUI_SLIDER_FLOAT, 0.80, 0.00, 1.00, 0.01)
DEFINE_UI_PARAMS(p_SplitWarmCool, Split Warm-Cool, DCTLUI_SLIDER_FLOAT, 0.00, -0.08, 0.08, 0.005)

__DEVICE__ float smooth_step(float edge0, float edge1, float x) {
    float denom = _fmaxf(edge1 - edge0, 1e-5f);
    float t = _fminf(_fmaxf((x - edge0) / denom, 0.0f), 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

__DEVICE__ float apply_contrast_and_rolloff(float x, float contrast, float pivot, float roll) {
    // Out-of-gamut negative values pass through linearly: no NaN, no sign flip, C0 continuous at 0
    if (x <= 0.0f) {
        return x;
    }
    float c = pivot * _powf(x / pivot, contrast);
    float knee = 0.75f;
    if (c > knee && roll > 0.0f) {
        float excess = c - knee;
        c = knee + (excess / (1.0f + excess * roll * 2.0f));
    }
    return c;
}

__DEVICE__ float compute_skin_mask(float r_pos, float g_pos, float b_pos, float luma, float sat) {
    float cr = r_pos - luma;
    float cb = b_pos - luma;
    float chroma_mag = _hypotf(cr, cb);
    if (chroma_mag < 1e-4f) {
        return 0.0f;
    }
    float angle = _atan2f(-cb, cr);
    float angle_dist = _fabs(angle - 0.56f);
    float hue_gate = 1.0f - smooth_step(0.22f, 0.55f, angle_dist);
    float sat_gate = smooth_step(0.05f, 0.15f, sat) * (1.0f - smooth_step(0.65f, 0.88f, sat));
    float luma_gate = smooth_step(0.04f, 0.12f, luma);
    return hue_gate * sat_gate * luma_gate;
}

__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B) {
    float r = apply_contrast_and_rolloff(p_R, p_Contrast, p_Pivot, p_HighlightRoll);
    float g = apply_contrast_and_rolloff(p_G, p_Contrast, p_Pivot, p_HighlightRoll);
    float b = apply_contrast_and_rolloff(p_B, p_Contrast, p_Pivot, p_HighlightRoll);

    float r_pos = _fmaxf(r, 0.0f);
    float g_pos = _fmaxf(g, 0.0f);
    float b_pos = _fmaxf(b, 0.0f);
    float max_pos = _fmaxf(r_pos, _fmaxf(g_pos, b_pos));
    float min_pos = _fminf(r_pos, _fminf(g_pos, b_pos));
    float sat = (max_pos - min_pos) / _fmaxf(max_pos, 0.02f);
    sat = _fminf(_fmaxf(sat, 0.0f), 1.0f);

    float luma = 0.2126f * r_pos + 0.7152f * g_pos + 0.0722f * b_pos;
    float skin_mask = compute_skin_mask(r_pos, g_pos, b_pos, luma, sat);
    float effect_scale = 1.0f - (skin_mask * _fminf(_fmaxf(p_SkinProtect, 0.0f), 1.0f));

    float density_atten = sat * p_ColorDensity * 0.30f * effect_scale;
    float density_factor = _fminf(_fmaxf(1.0f - density_atten, 0.75f), 1.0f);

    r = (r > 0.0f) ? (r * density_factor) : r;
    g = (g > 0.0f) ? (g * density_factor) : g;
    b = (b > 0.0f) ? (b * density_factor) : b;

    // Gamut-gated, pivot-symmetric split toning:
    // min_raw <= 0 -> gamut_gate == 0 (never flips negative channels positive, nor pushes positive channels <= 0)
    if (_fabs(p_SplitWarmCool) > 1e-5f) {
        float min_raw = _fminf(r, _fminf(g, b));
        float gamut_gate = smooth_step(0.0f, 0.095f, min_raw);
        float black_guard = smooth_step(0.0f, 0.06f, luma);
        float shadow_w = black_guard * (1.0f - smooth_step(0.06f, p_Pivot, luma));
        float highlight_w = smooth_step(p_Pivot, _fminf(p_Pivot + 0.45f, 0.95f), luma);
        float delta = (highlight_w - shadow_w) * p_SplitWarmCool * effect_scale * gamut_gate;
        r += delta;
        b -= delta;
        g -= delta * ((0.2126f - 0.0722f) / 0.7152f);
    }

    return make_float3(r, g, b);
}
```
