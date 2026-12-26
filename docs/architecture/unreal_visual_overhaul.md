# Unreal 画面重建方案

2026-10-05。适用于 `unreal` 分支。目标读者：负责实现的代理/开发者。

## 1. 背景与诊断

当前 UE 画面不如 `web` 分支的 three.js 版本。原因不是引擎能力，而是迁移方式：把 three.js 的几何、材质参数和灯光数值原样搬进 UE，只换了渲染器。具体问题（均已在代码中确认）：

1. **程序表面全部丢失。** `web` 分支 `src/presentation/proceduralSurface.ts` 通过 `onBeforeCompile` 给居住环内壁、端盖悬崖城、外壳、公园、湖面、农田、垂直农场注入 GLSL 图案（`habitatShell.ts`、`cityGreenery.ts`，共 7 处）。`Content/SceneData/residence.json` 只导出了标准 PBR 参数，这些材质在 UE 中变成纯白/纯色平面（例：材质 21、25–29 为 `color [1,1,1]` 且无贴图、无图案）。这些表面占画面面积最大，是"比 three.js 还差"的首要原因。
2. **单一仿 MeshStandardMaterial 母材质。** `scripts/unreal/prepare-assets.py` 只创建 `M_SceneLit / M_SceneUnlit / M_SceneGlass`，全部 `two_sided`；法线强度按材质序号硬编码（`ImportResidenceCommandlet.cpp` 中 `MaterialID == 0 ? .18 : ...`）。
3. **灯光单位沿用 three.js 数值。** 太阳定向光 3 lux，曝光 Manual + Bias 0，关闭物理相机曝光；室内 RectLight 用流明；SkyLight 使用引擎模板 `DaylightAmbientCubemap` 而非捕获场景/大气。自发光、天空、Lumen GI 之间没有统一的物理比例。
4. **后期缺失。** three.js 版有 ACES、曝光 0.9、VSM 软阴影、RoomEnvironment 反射、Bloom；UE 版只设置了 Bloom 0.25，无调色、无高度雾、无 AO/Lumen 质量调整。
5. **几何是 three.js 程序几何的逐三角形拷贝**，近景细节上限与网页版相同。星系/恒星系/星球场景由网页实时发送顶点，用 ProceduralMesh + Unlit 材质绘制，本质是 three.js 的重放。
6. **性能已经很差。** `docs/verification/unreal_visual_sample.md`：888×500 下 GPU 平均 57 ms（共享 GPU 条件），尚未定位开销来源。

`residence.json` 的导出脚本不在仓库中（`sourceCommit` 字段指向导出时的提交）。需要重新导出时，应在本仓库新建可复现的导出脚本，而不是依赖不存在的工具。

## 2. 目标

**总目标：** 居所（室内 + 窗外居住环城市）在同一组固定机位下，画面质量明显超过 `web` 分支 three.js 版本，且在本机（RTX 2080 Ti）1920×1080 下稳定可玩。

可验收的子目标：

| 编号 | 目标 | 验收标准 |
| --- | --- | --- |
| G1 | 程序表面恢复并超过网页版 | 7 种程序表面在 UE 中均有对应材质；固定机位截图与 `web` 分支同机位截图对比，图案、远近细节过渡、无闪烁 |
| G2 | 物理一致的光照 | 太阳/天空/室内灯/自发光使用统一物理单位；文档记录每个光源的数值与依据；无"靠曝光补偿错误光强"的设定 |
| G3 | 完整后期 | 曝光、色调映射、调色、雾、Bloom、AO/Lumen 质量参数均在关卡 PostProcessVolume 中显式设置并文档化 |
| G4 | 近景细节 | 室内家具、地面、墙面在 1 m 距离截图无明显低模折角和拉伸贴图 |
| G5 | 性能 | 1920×1080 输出（TSR，内部分辨率不低于 67%），GPU 空闲时，固定机位 GPU 平均 ≤ 25 ms、P95 ≤ 33 ms |
| G6 | 战略视图 | 银河、恒星系、星球三视图不再是 Unlit 平涂；见第 6 阶段 |

**非目标（不得改动）：** 确定性模拟、存档格式 `distant-stars-save-v3`、控制协议版本 2 与 DSG1 几何包格式、React 面板。不回退到 web 渲染。

## 3. 约束

- 资源不进 Git；新增资源须在 `asset-sources/` 或相应 README 记录来源和许可证。只使用 CC0/免费许可（ambientCG、Poly Haven、Fab 免费 Quixel 等）；**付费资源先询问，不得擅自引入**。
- `npm run unreal:prepare` 必须保持幂等，不覆盖编辑器中修改过的资产。修改已有关卡时，写**幂等的编辑器 commandlet 或 Python 脚本**按 Actor 标签更新，而不是删除重建 `Residence.umap`。
- 禁止按材质序号写特例。材质身份用名字/语义键（例如导出的 `pattern` 键或材质 `name`）。
- 不得仅凭"启用了某配置"声称改善；每一项画面或性能结论必须有截图或采样数据。
- 每阶段保留验证文档和截图，完成验证后继续下一阶段。2026-10-05 用户已授权持续推进，不再等待逐阶段人工确认。

## 4. 实现路径

### 阶段 0：基线与测量工具（先做，其他阶段依赖它）

1. 在 `Residence` 关卡中放置命名的 `CameraActor` 机位（文件夹 `Review`）：
   - `Review_Interior`：室内全景；
   - `Review_InteriorClose`：家具 1 m 近景；
   - `Review_Window`：侧窗看城市；
   - `Review_HabitatDepth`：沿居住环轴向纵深（能看到内壁、公园、湖面、农田）；
   - `Review_CapCity`：端盖悬崖城；
   - `Review_Sky`：地球/太阳/月球。
2. 写截图脚本（扩展 `scripts/unreal/tool.mjs`，例如 `npm run unreal:review`）：依次切到每个机位，跳过入场动画，固定时间，输出 1920×1080 PNG 到 `unreal/Saved/Review/<label>/`。
3. 在 `web` 分支用同等机位（相同位置/朝向/FOV）截图作为对照，存 `unreal/Saved/Review/web/`。
4. 用 `ProfileGPU` / `stat gpu` / Unreal Insights 在每个机位记录 GPU 分项（BasePass、Shadow、Lumen、Translucency、PostProcess、Nanite 等），找出现有 57 ms 的来源。
5. 产出：`docs/verification/unreal_visual_overhaul_p0.md`，包含基线截图链接和 GPU 分项表。

### 阶段 1：光照、曝光与后期（G2、G3）

1. **确定光照叙事。** 阅读 `web` 分支 `bridgeScene.ts`、`habitatShell.ts`、`habitatFrame.ts`，明确居住环内部的光从哪里来（直射太阳/镜面导光/人造光带），以及注释中"Self-lit rather than lit"等设计意图。写进验证文档，后续数值据此确定。
2. **统一物理单位：**
   - 太阳 `DirectionalLight` 用真实量级照度（约 100000 lux 量级，按叙事调整），保留 `OrbitalSky` 对方向和角直径的驱动；
   - 曝光改为物理相机参数，或 Auto Exposure（Histogram）配合合理的 EV100 上下限，室内与窗外城市都可读；
   - 室内灯按真实灯具量级（流明/坎德拉）重设，与太阳保持合理比例；
   - 自发光（窗户、霓虹、标识）按 EV 标定，材质中提供 `EmissiveEV` 或 nits 参数，不再沿用 three.js 的 0–6 颜色倍数。
3. **天空光：** `SkyLight` 改为实时捕获（Real Time Capture），与 `SkyAtmosphere` 一致；评估居住环内部是否需要额外的局部环境（内壁反弹由 Lumen 承担）。
4. **后期：** 在关卡 PostProcessVolume 中显式设置色调映射/调色（以 `web` 版的 ACES 观感为下限）、Bloom（Convolution 或标准，按太阳与霓虹调整）、Exponential Height Fog + Volumetric Fog（居住环纵深大气感）、Lumen 质量（Final Gather Quality、Scene Detail）、Virtual Shadow Maps。
5. 实现方式：新建幂等 commandlet（如 `ApplyResidenceLighting`），按 `Lighting` 文件夹中的 Actor 标签更新参数；同时修改 `ImportLights` 使新导入与之一致。
6. 产出：`docs/verification/unreal_visual_overhaul_p1.md`，含前后截图和每个光源的数值表。

### 阶段 2：程序表面材质移植（G1，收益最大）

1. **补充导出语义：** 在本仓库新建可复现的居所导出脚本（Node/TS，基于 `web` 分支场景代码或当前 `src/presentation`），为每个材质写入 `pattern` 键（`cap-inner`、`hull`、`park`、`lake`、`farm`、`vertical-farm` 等，以网页 `customProgramCacheKey` 为准），并把 `patternEdge` 顶点属性导出到 UV1/顶点色。导入器据此选择母材质，不再依赖材质序号。如果重导出不现实，最低限度在导入器中按语义键建立映射表并注明来源。
2. **移植 GLSL：** 把 `proceduralSurface.ts` 的 `surfaceHash/surfaceNoise/surfaceDetail` 写成 Material Function（`MF_SurfaceNoise` 等），`fwidth` 对应 `DDX/DDY` 的抗锯齿淡出逻辑必须保留。每种图案一个母材质或材质函数：`M_HabitatCapInner`、`M_HabitatHull`、`M_Park`、`M_Farm`、`M_VerticalFarm`。可以使用 Custom HLSL 节点，但参数（尺度、颜色、亮灯率）必须暴露为材质参数。
3. **超出网页版的部分：**
   - 湖面：Single Layer Water 或带法线动画、菲涅尔和 Lumen 反射的水面材质；
   - 公园/农田：近处叠加 CC0 草地/土壤贴图与细节法线，远处保留程序图案；评估 PCG 或 Landscape Grass 生成近景草叶（受 G5 预算约束）；
   - 端盖悬崖城：窗户亮灯用自发光并参与 Bloom；远处平均亮度不变亮（保留网页版"远处不发亮"的设计）。
4. 产出：`docs/verification/unreal_visual_overhaul_p2.md`，逐表面对比 web/UE 截图。

### 阶段 3：通用材质与近景几何（G4）

1. 重做 `M_SceneLit`：默认单面；需要双面的材质由导出的 `side` 字段决定（`side: 2` 才开双面）。法线强度改为每个材质实例的参数，删除序号特例。
2. KitBash3D Neo City 材质（`KB3D_NEC_*`）：核对 roughness/metalness 贴图通道和 sRGB 设置，确认 `roughness=1, metalness=1` 乘贴图的 glTF 约定正确；玻璃类（`GlassTinted/GlassBlack/GlassLamps`）改为合适的玻璃/反射材质，而不是不透明金属。
3. 立面覆盖层（`projection: facade`）：评估改为 Masked 或 Decal，或直接烘进楼体材质，避免与楼体重叠的第二层几何和排序开销。
4. 室内近景：用 CC0 模型（Poly Haven 等）替换低模家具，或至少给现有家具加倒角/法线贴图；墙地面使用正确世界尺度的贴图。替换后的资产在编辑器中直接维护，`SceneData` 不再是这些对象的权威来源。
5. 楼体：静态不透明网格启用 Nanite（导入器已对部分启用），检查 LOD/Nanite 回退网格；近景楼体加倒角和窗框几何。
6. 产出：`docs/verification/unreal_visual_overhaul_p3.md`。

### 阶段 4：性能（G5，与阶段 1–3 并行把关）

依据阶段 0 的 GPU 分项进行，不做无数据的优化。优先检查：
- 全局双面材质和立面覆盖层带来的过度绘制；
- 半透明（`M_SceneGlass`，例如 opacity 0.015 的大面积双面体积，材质 7）和 `LocalFogVolume` 的开销；
- 27.6 万个实例的 HISM 剔除与阴影投射设置，Nanite 化后的阴影（VSM 缓存）开销；
- Lumen 软件/硬件光追选择（2080 Ti 支持 HWRT，需实测对比）；
- TSR 内部分辨率与 Scalability 预设（至少提供 Medium/High/Epic 三档并记录各档数据）。

每次采样都要记录 GPU 是否空闲、实际视口尺寸、帧数范围，沿用 `scripts/unreal/summarize-profile.py`。

### 阶段 5：天空与轨道视角（居所外景）

- 太阳：HDR 光盘材质加符合观感的镜头光晕；在居住环内能看到时，与 Bloom 协同避免过曝成白块。
- 地球：已有云图和大气，补夜面城市灯光、晨昏线和云影（如果贴图可用）。
- 月球、星空背景：星空背景使用 HDR 星表贴图或点精灵，亮度按 EV 标定，在曝光下不能消失或过亮。

### 阶段 6：战略视图（G6）

保持数据驱动和 DSG1 协议不变，只换绘制方式：
- **银河：** 恒星点改为 Niagara GPU 粒子或带 HDR 自发光的实例化精灵，按光谱型着色，参与 Bloom；星云/旋臂用体积或分层 billboard。
- **恒星系：** 恒星材质（临边昏暗、日冕、光晕），行星用受恒星点光照亮的 Lit 材质加大气边缘（复用 `M_Earth` 思路），轨道线做抗锯齿屏幕空间线宽。
- **星球地表：** 地形材质加三平面映射、高度/坡度混合、细节法线，配合 SkyAtmosphere 和体积云（如果尺度合适）。
- 拾取、相机、海陆判断仍由网页逻辑负责，不改变权威数据。

## 5. 每阶段交付清单

1. 代码与脚本改动（含幂等性：连续运行两次 `unreal:prepare` 和新 commandlet 结果不变）。
2. `npm test`、`npm run build`、`npm run unreal:build`、`npm run unreal:test`、`npm run unreal:verify-assets` 全部通过。
3. 固定机位前后截图（`unreal/Saved/Review/`），阶段 2 起附 web 对照。
4. GPU 分项与帧时间数据，注明采样条件。
5. `docs/verification/unreal_visual_overhaul_pN.md`：做了什么、数值依据、截图链接、数据、已知问题、未完成项。
6. 若更改了导入流程或资产结构，同步更新 `unreal/README.md`。

## 6. 优先级

阶段 0 → 1 → 2 是主线，预计带来大部分观感提升；阶段 4 贯穿始终；阶段 3、5、6 在前三阶段验收后排期。任何阶段若需引入付费资产、改变协议/存档、或改为 World Partition，先停止并说明理由。

## 7. 实施记录（2026-10-05）

阶段 0–6 的代码与原生资产制作流程已实现，逐项证据见下表；截图和资产保留在 Git 外。以下是实现范围，不把“启用 UE 功能”等同于整体美术目标已获验收。

| 阶段 | 已实现与验证记录 |
| --- | --- |
| 0 | [固定六机位、web 对照、原始 GPU 采样](../verification/unreal_visual_overhaul_p0.md) |
| 1 | [物理量级太阳、灯具、曝光、Lumen、天空与后期](../verification/unreal_visual_overhaul_p1.md) |
| 2 | [六个独立程序键、42 个网格属性、CC0 地面、水面、31 个反向地块修复](../verification/unreal_visual_overhaul_p2.md) |
| 3 | [语义材质、家具倒角、四栋近景楼共 552 根实体窗框](../verification/unreal_visual_overhaul_p3.md) |
| 4 | [Medium/High/Epic、软件/硬件 Lumen、最终 G5 采样](../verification/unreal_visual_overhaul_p4.md) |
| 5 | [太阳临边昏暗、夜面灯光、近似云影与镜头光晕](../verification/unreal_visual_overhaul_p5.md) |
| 6 | [HDR 恒星、Lit 行星、轨道线、三平面地形及最终检查](../verification/unreal_visual_overhaul_p6.md) |

实施中确认的范围差异：原程序是 7 处使用、6 个独立 shader，不存在第七份图案；湖面采用 Lit 波法线与反射，没有水下折射；暂未铺设 PCG 草叶。缩尺战略星球采用薄边缘散射，未套用真实尺度大气/体积云。固定截图与静态 GPU 窗口不代替动态漫游、全天候视觉或 CPU/模拟压力验收。
