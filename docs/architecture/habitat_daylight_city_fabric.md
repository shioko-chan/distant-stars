# 曙光城居住筒 · 日光重建与城市织理任务书

2026-10-15。适用于 `unreal` 分支。目标读者：接手实现的代理/开发者（本轮由 Codex 执行）。

前置阅读：[Unreal 画面重建方案](unreal_visual_overhaul.md)（P0–P6 的原始目标与约束）、[城市道路与景观结构修正](../verification/cinematic_urbanism_20261015.md)（上一轮做了什么、还剩什么）、[居住筒电影画面增量](../verification/cinematic_habitat_20261015.md)（空气模型与端盖层级）、[外部素材获取清单](../assets_acquisition.md)（B0 的完整素材表、许可与手动步骤）。

本轮方向由用户当场决定：**白天导光**，并优先做**光照探针**与**城市织理**。这两者不是为了"再加一点细节"，而是补上前几轮从未重建的两层底座。

---

## 1. 现状：已量化的证据

基线为 `883bf1f` + 工作区未提交改动，最终视觉证据在 `unreal/Saved/Review/cinematic-round3-final-verified-20261015/`（1920×816，Cinematic 预设，100% 分辨率，时间 0，预热 300 帧）。

### 1.1 画面统计（本轮实测，灰阶 0–255）

数字由 `scripts/unreal/review-image-stats.py` 生成，可重复：`python scripts/unreal/review-image-stats.py out.json <png>...`。

| 机位 | 平均亮度 | >0.8 高光 | 0.18–0.55 中间调 | <0.09 暗部 | p1–p99 | 拉普拉斯方差 |
| --- | --- | --- | --- | --- | --- | --- |
| `Cinema_Habitat` | 90.8 | 0.02% | **99.4%** | 0.0% | **60–133** | 743 |
| `Cinema_City` | 69.0 | 2.24% | 53.4% | **18.9%** | 8–255 | 3344 |
| `Cinema_ParkNear` | 71.3 | 0.50% | 76.3% | 7.4% | 13–183 | 2906 |
| `Cinema_UrbanMid` | 75.0 | 0.85% | 65.6% | 9.1% | 9–199 | 4410 |

`Cinema_Habitat` 有 **99.4% 的像素落在中间调，整幅画面的 99% 灰度只占 60–133 这 73 级**——既没有暗部也没有高光。这不是"不够精细"，是没有色调范围。`Cinema_City` 相反：18.9% 压死成黑、2.24% 过曝成白点，方差 3344 说明高频信息全是噪点。

### 1.2 结构性问题

1. **筒内没有可见主光。** 太阳是 100000 lux 的定向光（`unreal/Source/DistantStarsEditor/ResidenceLighting.cpp:103`），方向由轨道天体驱动（`unreal/Source/DistantStars/OrbitalSky.cpp:37`）。按当前编目数据换算，太阳方向偏离筒轴约 **23.9°**，在居所所在的内壁位置（环底）仰角约 **13°**；沿环周其它位置这一仰角在 ±23.7° 之间变化。实测画面里，城市亮度几乎全部来自窗光自发光：没有明暗面、没有投影、没有光池。**A0 必须先测清楚两件事——进入筒内的光量是多少，以及端盖背光把自动曝光带偏了多少。** 这两者的区别决定后面是改灯还是改曝光。
2. **城市主体仍是"针毯"。** 新做的 156 个沿街街区只覆盖源弧长 ±2400 m、轴向 70–6800 m（约 6.7 km）的窗前城区；其余 2755 栋旧建筑、29198 个部件保持原布局。实例缩放范围 X 0.045–434、Y 0.045–690，天际线是同一 footprint 拉出的细针，没有裙房—中层—地标层级。
3. **全城共用一套立面贴图。** `unreal/Content/SceneData/residence.json` 共 410 网格、276003 实例、72 材质。**163733 个材质槽（59.3%）使用同一材质**（`materials[19]`：`texture-14.png` 底图 + `texture-15.png` 窗光）。2755 栋楼共享一张 1254² 底图平铺，对面筒壁的"雪花"是它重复的必然结果。
4. **实例颜色会染色窗光。** 9033 种实例颜色中有 2988 个 `(2.5, 0.16, 0.08)`、2783 个 `(5, 0.35, 0.3)` 这类 HDR 值。若 `M_SceneLit` 把实例色同时乘到自发光上，楼体和窗光会一起变成粉红/绿/橙——实拍里的彩色楼块即来源于此（**待确认**：先查 `M_SceneLit` 的实例色接线，再决定改材质还是改实例色）。
5. **空气是屏幕空间近似，不产生光轴。** `unreal/Shaders/HabitatCinematic.ush` 用解析圆柱路径做单次散射（消光 0.055/km，散射 `(0.8, 1.15, 1.45)`），在 BeforeDOF 合成。它没有太阳相位项，也没有体积积分，所以白天不会有逆光光晕和光轴。

### 1.3 为什么前几轮没有解决

P0–P6 与三轮 cinematic 的产出集中在材质细节（树叶、街区、窗户采样、雾色）。这些叠在"没有主光 + 没有体量层级"之上，收益被结构问题吃掉。**光决定大部分观感，体量决定次之，材质细节只占很小一部分。** 本轮先动前两项。

---

## 2. 目标与非目标

| 编号 | 目标 | 验收标准 |
| --- | --- | --- |
| D1 | 筒内出现可读的太阳主光 | 城市画面同时存在受光面与背光面；受光面与背光面亮度比 ≥ 2:1；投影方向在所有机位一致 |
| D2 | 色调范围恢复 | 每个机位中间调占比 30–70%、高光（>0.8）0.5–6%、暗部（<0.09）5–30%；不再是 99% 中间调 |
| D3 | 逆光焦点 | 新增一个朝向端盖的机位，端盖是画面最亮区域且不完全过曝（端盖区域 >0.95 像素 < 5%） |
| D4 | 远景成"光毯"而非噪点 | `Cinema_Habitat` 远景区域拉普拉斯方差较基线**下降 ≥ 50%**，同时保留低频城区结构（大尺度明暗块不被抹平） |
| D5 | 体量层级 | 可见天际线中高宽比 > 6 的"细针"占比 < 5%（先统计基线）；近景出现裙房、中层、地标三类可辨识体量 |
| D6 | 性能不回退 | Cinematic 预设、1920×816，固定机位 GPU 平均 ≤ 33 ms（G5 的 25 ms 仍为长期目标） |

**非目标（不得改动）：** 确定性模拟、存档格式 `distant-stars-save-v3`、控制协议版本 2、DSG1 几何包格式、React 面板、拾取与相机逻辑。不回退到 web 渲染。

---

## 3. 阶段 A：日光

### A0 先测量，再动手（半天）

不改任何正式资产，先回答三个问题（诊断用的临时参数改动必须记录原值，拍完立刻恢复）：

1. **当前的筒内实际受照量。** 关掉 `MI_HabitatAtmosphere` 的 `Density`（把它临时设为 0 并记录原值，拍完恢复），再用 `DS_REVIEW_CVARS="r.DefaultFeature.AutoExposure=0,r.EyeAdaptation.ExposureOffset=<固定值>"` 关掉自动曝光各拍一张。四张诊断图 = {有雾/无雾} × {自动/固定曝光}，用来区分"城市暗是因为没有光"还是"曝光被端盖背光带偏"。
2. **太阳的真实入射角。** 在 `OrbitalSky::Update` 里临时打印 `Sun->GetActorRotation()` 与筒轴夹角，或在 Python 里按编目数据算一遍，确认 13° 仰角这个判断。
3. **实例色接线。** 读 `unreal/Source/DistantStarsEditor/ImportResidenceCommandlet.cpp` 中 `M_SceneLit` 的构建，确认实例色是否进入自发光；这决定第 1.2 节第 4 条是改材质还是 clamp 数据。

产出：`unreal/Saved/Review/daylight-probe-<label>/` 下的诊断截图 + `docs/verification/` 里的一小段结论。**A0 的结论要写进 A1 的参数依据里，不要跳过。**

### A1 光照叙事：镜面导光

现实中的 O'Neill 筒不靠"太阳直射地面"照明，而是靠端盖与侧壁的镜面阵列把阳光折进筒内。因此**筒内主光是设计量，不是轨道太阳的原始方向**。据此确定：

| 项 | 建议起点 | 依据 |
| --- | --- | --- |
| 入射仰角（相对内壁） | 38°，另做 28° / 52° 两档对比 | 现有 13° 是低太阳角：地面法向照度只剩 sin(13°)≈22%，立面几乎不受光，投影极长。35–50° 能同时照亮地面与立面，并让端盖保持逆光 |
| 导光损失 | ×0.78 | 镜面反射率与遮挡的工程假设，写入材质/灯光注释 |
| 照度 | 78000 lux 起（100000 × 0.78） | 与现有太阳同量级，避免"靠曝光补偿错误光强"（违反 G2） |
| 色温 | 5778 K | 与现有太阳一致 |
| 方位 | 沿用轨道驱动，按筒体自转周期扫过 | 保留"光带随时间扫过城区"的动态，这是筒体最有价值的光影特征 |

实现要点：

- **内外景分离。** 外景（地球、月球、星空、太阳光盘）继续用轨道太阳；筒内用独立的 `HabitatSun` 定向光，`bAtmosphereSunLight = false`，只照内壁，避免外景被二次照亮。
- **幂等。** 按 `ResidenceLighting.cpp` 现有的 `SET` 宏模式，在 `Lighting` 文件夹里按标签更新，禁止删除重建 Actor。连续跑两次 `npm run unreal:lighting`，`.uasset` 哈希必须不变。
- **端盖。** 端盖是逆光光源，不是灰墙。它已经有一套程序化城市材质（`DS_CinematicCap`），本轮要让它承载"强逆光下的半透建筑剪影"：亮部来自天空与薄雾，暗部是城区体量。**注意上一轮记录过的坑：远景端盖小块会产生亮度跳变与马赛克，微窗要用米制平面采样，不要用极坐标导数。**
- **夜间窗光。** 白天把自发光降到夜间的 0.15–0.3（材质参数或 MID），否则窗光仍会与日光抢亮度，D2 过不了。日落的切换留到后续轮次，本轮先做静态白天版本。

### A2 大气与后期

现在的屏幕空间空气模型没有太阳相位项，白天必然是"均匀灰"。两条路，按成本递增：

1. **改现有模型（先做）。** 在 `M_HabitatAtmosphere` 里加入太阳方向参数，散射亮度乘以一个近似相位项（前向散射为主，朝太阳方向亮度 3–5 倍），消光提高到 0.09–0.16/km（白天能见度更高、气透视更强）。仍然是解析近似，不引入体积成本。
2. **体积雾（可选，A1/A2 验收后再评估）。** 启用 `HabitatSun` 的 `bCastVolumetricShadow`，用 `LocalFogVolume` 限定在筒内，让桁架产生光轴。**2080 Ti 上先测成本再决定**；D6 不达标就退回方案 1，并在文档里写明放弃理由。

后期调整（都写进 `PostProcessVolume`，不要只改 CVar）：

- 曝光：白天把 EV100 收到 11–14，缩窄自动曝光的上下限，避免整幅画面被端盖背光带偏。
- Bloom：阈值从 2 提到 6–8，强度降到 0.15，防止窗光糊成白点（D2 的高光上限）。
- 保留现有 Lumen、VSM、Local Exposure 设定，不改 GI 方法。

### A3 验收

- 五个既有 Cinema 机位 + 一个新增**逆光机位**（朝端盖、太阳在画内），全部重拍。
- 用 `scripts/unreal/review-image-stats.py` 复核 D1、D2、D3（远景区域用 `--crop` 只统计筒壁那部分），数据写进验证文档的表格。
- 检查清单（人工过一遍截图）：受光面/背光面清晰、投影方向一致、端盖是焦点但不糊成白块、近景家具与窗框被同一主光照亮（不是只有灯带）、远景有气透视梯度。
- `npm run unreal:build`、`npm run unreal:test`、`npm run unreal:verify-assets` 全绿，零 Error、零 ensure。

---

## 4. 阶段 B：城市织理

A 阶段验收后开始。**不要先加几何**，先修阅读性。

### B0 素材获取（B1 并行，账号类需要用户本人操作）

目的：现有城市 98.3% 的实例是 ≤100 顶点的方盒（见第 1.2 节第 2、3 条），B2/B4 要换成模块化几何，原件与许可必须先到位。完整清单、许可正文、账号类素材的手动步骤见 [外部素材获取清单](../assets_acquisition.md)；本节只列 B 阶段的必做项。

**P0：建筑体量与立面**

| 素材 | 来源 | 许可 | 落地目录 |
| --- | --- | --- | --- |
| KitBash3D · Mission to Minerva（60 模型 / 1970 万面 / Nanite / 模块化居住舱） | <https://kitbash3d.com/products/mission-to-minerva> | KitBash3D 自有，$0 领取 | `asset-sources/city/kitbash3d/minerva/` |
| ambientCG `Facade001`–`Facade020`（含 A/B 变体） | <https://ambientcg.com/view?id=Facade001> | CC0 | `asset-sources/city/facades/` |
| Poly Haven 立面贴图：`rectangular_facade_tiles`、`concrete_tile_facade`（`modular_urban_apartments_facade` 已有 8K 原件） | <https://polyhaven.com/textures> | CC0 | `asset-sources/city/facades/` |

**P1：植被与街道道具（B4 之前）**

| 素材 | 来源 | 许可 | 落地目录 |
| --- | --- | --- | --- |
| `pine_tree_01`、`fir_tree_01`、`jacaranda_tree`、`island_tree_01`、`grass_medium_01`、`fern_02` | <https://polyhaven.com/models> | CC0 | `asset-sources/landscape/models/` |
| `street_lamp_01`、`street_lamp_02`、`modular_street_seating`、`planter_box_01`、`security_light` | <https://polyhaven.com/models> | CC0 | `asset-sources/props/` |

**协作边界。** Codex 不得代替用户登录 KitBash3D、Fab 或 Quixel，也不得索取账号凭据、订单令牌或临时签名地址。开工先把"需要用户领取"的清单交给用户；未到位的素材不得阻塞 B1——远景折叠与光毯不使用任何新素材。B2 若在原件到位前就要改体量，先用现有几何与参数化体量推进，等原件到了再替换。

**获取与登记。**

```sh
# CC0 自动获取（幂等；已存在则输出 kept）
python scripts/assets/source-assets.py fetch polyhaven \
  --id pine_tree_01 --kind models --res 2k --out asset-sources/landscape/models/pine_tree_01
python scripts/assets/source-assets.py fetch ambientcg \
  --id Facade001 --res 4K --format PNG --out asset-sources/city/facades --extract

# 每个目录都要有 README.md（来源、许可、许可页、下载日期、用途）+ manifest.json
python scripts/assets/source-assets.py verify asset-sources/landscape/models/pine_tree_01/manifest.json
```

- 账号类素材下载后，按 [外部素材获取清单](../assets_acquisition.md) 第 6 节的手动条目模板补 `bytes` + `sha256`，**不要留 0 占位就交付**。
- 0 字节、哈希不符、许可无法确认的素材一律视为未交付，不得进入 B2/B3。
- 已知：`asset-sources/city/high-quality/ambientcg/MetalPlates006/maps/MetalPlates006_8K-PNG_NormalGL.png` 本地为 0 字节，补齐前该金属材质不得用于近景。

### B1 远景"光毯"（最高收益，先做）

对面筒壁距离 20 km 以上，逐窗口的细节在那里没有任何信息量，只会变成噪点。做法：

- 以距相机或距轴线的一定阈值（建议 8 km 起，用截图定）把该范围的旧城实例**折叠隐藏**，复用 `prepare-cinematic-urbanism.py` 已验证的机制：缩小到 `COLLAPSED_SCALE`、保留 HISM 索引与 `per_instance_sm_custom_data`、恢复记录原子写入。
- 用一层远壳网格承载远景城市：材质沿用 `DS_CinematicCap` 的思路（大尺度城区块 + 低频亮度 + 窗光按覆盖率先平均再淡出），而不是贴回窗户贴图。
- 同时获得性能收益：远景实例不再逐帧绘制。**记录隐藏前后的 GPU 数据。**

验收：D4 的方差指标；远景仍能看出城区分布、河道、公园等大尺度结构；不得出现"整条筒壁一个颜色"。

### B2 体量层级

当前问题是"同一 footprint 拉高"，不是"楼不够多"。建议：

- 在 `scripts/unreal/cinematic_urbanism_layout.py` + `scripts/unreal/cityMassing.ts` 里建立 6 类体量：街墙裙房、中高层板楼、退台塔楼、院落街区、台地聚落、地标拱构。每类给出 footprint、高宽比上限、退界、屋顶附件的取值区间。
- 高度用长尾分布（如 Zipf，指数 1.4–1.8），最高不超过约 180 m；**高宽比 > 6 的细针直接淘汰或改型**。
- 近景范围先按现状（±2400 m 弧长 / 70–6800 m 轴向）做对，再评估是否扩到 12 km。扩大范围前先出性能预算。

### B3 立面与实例色

- 每种体量类型一套窗格参数（窗宽 1.8–4.2 m，层高 3.6–4.8 m），入住率随类型与楼层变化，**禁止逐窗均匀随机**（那是噪点的来源）。
- 实例色只作用于装饰件、招牌、织物；窗光色温收敛到 2700–4200 K。HDR 倍率 clamp：装饰 ≤1.6，其余 ≤1.0，删掉 2.5/5.0 这类值。
- 旧建筑（2755 栋）不重导；只按 B1 隐藏、按 B2 的规则处置可见的细针。

### B4 街道生活尺度（可选，预算允许再做）

街灯光池、车流（复用现有 `ResidenceTraffic` 路径）、店面与招牌、公共交通节点。这一层的作用是给中景提供尺度参照与人味，**没有它，前几项也能过 D1–D5**，所以排在最后。

### B5 验收

- 实例数量与索引审计（沿用上一轮的逐字段审计方法：原 Actor 零删除、实例数守恒、`custom_data` 哈希不变）。
- 两次运行 `node scripts/unreal/tool.mjs urbanism`，资产哈希不变（幂等）。
- 五个 Cinema 机位 + 街道机位 + 一个远景机位重拍。
- D4 用 `review-image-stats.py` 的 `--crop` 只统计远景区域（同时给出 `Cinema_Habitat` 全图，便于和基线对比）。
- D5 统计：先统计基线中"可见细针"的占比，再报改进后的数值。
- 性能采样，注明 GPU 空闲条件与实际视口。
- 素材门禁：本轮用到的每个素材目录 `README.md` + `manifest.json` 齐全，`source-assets.py verify` 全部 `ok`；重复执行 fetch 输出 `kept` 且 manifest 哈希不变。

---

## 5. 工程约束（硬性）

- **受保护的既有工作。** 工作区有大量未提交的原生场景改动。开工前先保存恢复点（源码 + Git 状态 + `Content/Maps`、`Materials`、`Residence`、`Cinematic`、`SceneData`），沿用 `unreal/Saved/Review/<label>/` 的既有做法。不提交、不推送、不切换分支。
- **不要重跑历史导出。** `residence.json` 的导出脚本不在仓库中，`residence-authoring.ts` 只生成房间、猫、入场和天空。城市只能通过新增 Actor + 就地隐藏/缩放旧实例来改，**不得重新导入覆盖 `Residence.umap`**。
- **幂等。** 每个新脚本连续运行两次必须早退且哈希不变。首次运行与第二次运行都要记录。
- **资产。** 仅 CC0/免费许可；引入前先记录来源和许可；**付费资源必须先询问**。`Content` 不进 Git。获取、登记与校验按 [外部素材获取清单](../assets_acquisition.md) 执行：每个素材目录有 `README.md` + `manifest.json`，`python scripts/assets/source-assets.py verify` 通过才算交付。
- **证据。** 每一项画面或性能结论必须有截图或采样数据；"启用了某功能"不算结论。截图与资产留在 Git 外，验证文档进 `docs/verification/`。
- **命名。** `npm run unreal:review` 的标签目录必须不存在，重复标签会报错并保护基线。
- **禁止按序号写特例。** 材质身份用名字或语义键。

---

## 6. 命令与产物

运行前置：Linux 桌面 + 可用 NVIDIA 驱动（`npm run unreal:review` 会调用 `nvidia-smi`，无驱动直接失败）；引擎 5.8 在 `/media/Unreal/UE_5.8`，或用 `UNREAL_ENGINE` 指定；NixOS 上脚本会自动套 `steam-run`。`unreal/Content` 与所有截图按项目约定不进 Git——**换一台机器检出仓库是无法渲染的**，本轮必须在本机执行。

```sh
# 环境（Linux + NixOS 走 steam-run；引擎 5.8）
export UNREAL_ENGINE=/media/Unreal/UE_5.8

# 基线（已存在于 cinematic-round3-final-verified-20261015）
DS_QUALITY=Cinematic npm run unreal:review -- daylight-before scripts/unreal/review-cinematic-cameras.json

# A0 诊断：临时把 MI_HabitatAtmosphere 的 Density 设为 0（拍完恢复），并关自动曝光
DS_REVIEW_CVARS="r.DefaultFeature.AutoExposure=0,r.EyeAdaptation.ExposureOffset=12" \
  DS_QUALITY=Cinematic npm run unreal:review -- daylight-probe-<n> scripts/unreal/review-cinematic-cameras.json

# 应用光照（幂等）
npm run unreal:lighting

# 城市（幂等；DS_URBANISM_REPLAN=1 才会重算规划）
node scripts/unreal/tool.mjs urbanism

# 素材（B0）：CC0 抓取 + manifest 校验
python scripts/assets/source-assets.py fetch polyhaven \
  --id pine_tree_01 --kind models --res 2k --out asset-sources/landscape/models/pine_tree_01
python scripts/assets/source-assets.py verify asset-sources/landscape/models/pine_tree_01/manifest.json

# 画面量化（D2/D4 的验收数字；远景用 --crop 限定区域）
python scripts/unreal/review-image-stats.py unreal/Saved/Review/<label>/stats.json \
  unreal/Saved/Review/<label>/Cinema_Habitat.png unreal/Saved/Review/<label>/Cinema_City.png

# 全量校验
npm run build && npm run unreal:build && npm run unreal:test && npm run unreal:verify-assets
```

产物：

1. `docs/verification/unreal_habitat_daylight.md`：光照叙事、每个光源的数值依据、前后截图、D1–D3 统计表、性能数据、已知问题。
2. `docs/verification/unreal_city_fabric.md`：体量类型表、隐藏范围与恢复记录位置、D4/D5 指标、审计结果、未完成项。
3. 截图目录 `unreal/Saved/Review/<label>/`，含 `run.json`、每机位 PNG/CSV、`complete.txt`。
4. 素材目录 `asset-sources/<类目>/<素材>/`：`README.md`（来源、许可、许可页、下载日期、用途）+ `manifest.json`（bytes + sha256）。
5. 若改了导入流程或资产结构，同步更新 `unreal/README.md`。

---

## 7. 停止条件（必须先询问用户）

- 需要引入付费资产。
- 需要改动存档格式、控制协议或 DSG1 几何包。
- 需要改为 World Partition 或重建关卡。
- 体积雾、Nanite 或新几何导致 Cinematic 预设 GPU 超过 33 ms 且没有退回路径。
- 需要在"白天"与"夜色"之间改变用户已确认的美术方向。

---

## 8. 已知的坑（来自前几轮，别重踩）

- 端盖远景小块在 LOD 过渡处会亮度跳变；微窗必须用米制平面采样，远处先平均再淡出。
- 新网格的局部原点必须靠近自身包围盒（阈值约 20.97 km），否则触发距离场矩阵精度 ensure——岸线/步道那次就是这么炸的。
- HISM 的实例数量、索引和 `per_instance_sm_custom_data` 必须守恒；隐藏用缩放而不是删除。
- 重新跑 lighting 会试图恢复"中心雾球"；已用 `DistantStars.CinematicAtmosphere` 标签区分，改光源时别把这个判断删掉。
- BeforeDOF 的空气合成对 AfterDOF 透明物没有雾深度积分；当前只支持透视镜头。
- 猫咪的 Skin Cache 断言：动态启动若冻结 morph 会触发，保留现有 Compute Skin Cache 修复。
- `npm run unreal:review` 需要 `nvidia-smi`；无 GPU 或无驱动时脚本会直接失败，不要把它算作画面结论。
- 素材"看起来下载完了"不等于完整：用 `source-assets.py verify` 查，0 字节文件和人眼看不出的截断都存在（MetalPlates006 就是例子）。

---

## 9. 建议技能（若执行方使用 DSH）

- `diagnose`：A0 的"暗是没光还是曝光判错"属于典型可复现的渲染回归，先定根因再改。
- `review`：每阶段结束时用它对改动做一次独立审查，重点看幂等性与受保护工作是否被动到。
- `handoff`：轮次交接时生成交接文档，避免下一轮重复踩第 8 节的坑。
