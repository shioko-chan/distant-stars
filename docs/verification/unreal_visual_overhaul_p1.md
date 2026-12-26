# Unreal 画面重建：阶段 1 光照、曝光与后期

本文保留该阶段的原始状态与数据。后续程序表面、门口开口、阴影漏光、材质用途和轨道夜灯已继续修正；最终结果见 [阶段 6 总体验证](unreal_visual_overhaul_p6.md) 与 [性能记录](unreal_visual_overhaul_p4.md)。

2026-10-05（Australia/Sydney）。对应 [实现方案](../architecture/unreal_visual_overhaul.md) 阶段 1；阶段 0 已获人工确认。

本阶段将灯光与自发光改为有物理单位的参数，补齐曝光、天空捕获、后期、VSM 与局部体积雾。代码和关卡调校均可重复应用。程序表面、通用材质与几何仍有缺陷，不能据此宣称整个 UE 画面已经超过 Web。

## 光照叙事与数值依据

已读取 `web` 提交 `ed60a93c8714ef69fcb0be5d2d3683d72f960c66` 的 `bridgeScene.ts`、`habitatShell.ts`、`habitatFrame.ts`：

- 居住环半径 15 km、轴向长 24 km；居所伸出近端端盖，能直接看见太空。太阳照亮外壳、伸出的居所和轨道天体。
- `habitatShell.ts` 第 31、40 行说明内壁不应受室内灯影响，原版通过暗色和自发光表达封闭城市。代码没有实现镜面导光系统。因此本阶段采用窗户、服务灯、结构光带构成的人工夜景，不虚构导光镜或第二颗太阳。
- 原版室内使用 HemisphereLight、点光与 RoomEnvironment 补光；这些数值及衰减指数不直接转换成 UE 流明。新方案采用顶棚光带加阅读灯，Lumen 承担局部反弹，不另放无出处的室内环境球。

Epic 将定向光定义为 lux，逆平方局部光支持流明，自发光亮度支持 cd/m²；本阶段按这些单位设置。[物理光照单位](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-physical-lighting-units-in-unreal-engine)

| 光源 | 阶段 0 | 阶段 1 | 依据 / 范围 |
| --- | --- | --- | --- |
| Sun | 3 lux | 100000 lux，5778 K | 采用方案要求的太阳正常入射照度量级；方向、角直径继续由 OrbitalSky 驱动 |
| LoungeCove | 原导入 RectLight | 12000 lm，3500 K，6 × .8 m | 多段顶棚灯带的合计通量；源坐标 (-1, 5.25, -6.8) m，照向下方，作用半径 15 m |
| RearCove | 原导入 RectLight | 8000 lm，3500 K，6 × .8 m | 后部灯带，源坐标 (0, 5.25, 4) m，作用半径 15 m |
| ReadingLamp | 无原生点光 | 800 lm，2700 K，发光半径 8 cm | 阅读灯量级，源坐标 (-3.5, 1.5, -7.4) m，作用半径 6 m，逆平方衰减 |
| Sky | DaylightAmbientCubemap × 1.2 | CapturedScene × 1，128² Real Time Capture | 捕获场景天空与 SkyAtmosphere，不再用白天天空模板照亮夜面 |
| Sun 光盘 | Radiance 32，无单位 | EmissiveNits ≈ 1.47 × 10⁹ cd/m² | `100000 / (π sin²(.533° / 2))`，以太阳投影立体角换算近似均匀光盘亮度；光盘与照明分别由材质和定向光承担 |

灯具尺寸、光通量和下面的发光亮度是这个虚构空间的**设计选值**，没有声称来自实际灯具测量。色温、纹理与实例颜色仍调制输出；太阳光盘忽略临边昏暗、光谱和地日距离变化，后续天空阶段细化。

| 自发光语义 | EmissiveNits 上限基准 | 选择依据 |
| --- | ---: | --- |
| window | 250 | 亮窗 / 立面灯光的白色纹理峰值 |
| city-surface | 80 | 城市道路与表面灯图，保持低于窗户 |
| warm-fixture | 600 | 室内灯罩与暖色灯带 |
| accent | 1200 | 小面积冷色装饰灯 |
| display | 800 | 标识、显示屏与交通光条 |
| beacon | 2500 | 小面积服务信标 |
| unlit-dark | .1 | 旧 Unlit 暗面，不作为照明来源 |

角色按立面投影、发光贴图、Unlit 和发光色属性确定并保存为 `DistantStars.PhotometryRole` 元数据；没有按材质数组序号分配特殊亮度。移除一次旧颜色增益后，将基准亮度乘纹理及实例颜色，参数 `EmissiveNits` 可在编辑器中调整。它是白色纹理与单位实例颜色时的亮度，不代表整栋建筑平均达到该亮度。阶段 2 的程序表面还未纳入标定。

## 曝光与后期

使用 Histogram 自动曝光，不使用手动 ISO/快门路径。EV100 范围 4–15，对应室内到日照外景；曝光补偿 0。`AutoExposureApplyPhysicalCameraExposure` 仅在 Manual 模式生效，不把这个勾选当作 Histogram 生效的依据。局部曝光压缩室内阴影与直射光的差距。[Epic 自动曝光说明](https://dev.epicgames.com/documentation/unreal-engine/auto-exposure-in-unreal-engine)

所有下列值在 Residence 的 unbound PostProcessVolume（优先级 10）上显式 override：

| 类别 | 值 |
| --- | --- |
| 测光 | Histogram，EV100 4–15，直方图范围 -4–20 EV，Low/High Percent 60/90；适应速度 Up 3、Down 2；Bias 0 |
| 局部曝光 | Bilateral；Highlight .65、Shadow .35、Detail 1、Blurred Luminance Blend .6、Kernel 50%、Middle Grey Bias 0 |
| Film | Slope .88、Toe .55、Shoulder .26、Black Clip 0、White Clip .04、Tone Curve Amount 1 |
| 调色 | 白平衡 6000 K，Tint 0；全局饱和度 .95、对比度 1 |
| Bloom / 镜头 | Standard Bloom .3，Threshold 2；Lens Flare 0、Vignette .15、Motion Blur 0、色差 0 |
| Lumen | GI 与反射显式设为 Lumen；Scene Lighting Quality 1、Scene Detail 1.5、Final Gather 2、Reflection Quality 1 |
| 距离 / AO | Lumen View Distance 与 Max Trace Distance 均 200 m；Lumen AO .8；常规 AO .5、半径 80 cm、世界单位 |
| 阴影 | 项目开启 Virtual Shadow Maps；太阳、两组灯带和阅读灯均投射阴影 |

Lumen 的 200 m 局部覆盖适合居所，不代表 24 km 城市获得完整多次反弹。常规 AO 参数也不等同于独立 SSAO pass 已运行；实际 Lumen/阴影/后期开销以下面的 GPU 输出为准。

SkyLight 实时捕获支持 SkyAtmosphere 与天空材质；Epic 明确说明它不捕获 Volumetric Fog，不能声称城市体积雾会反过来进入天空捕获。[Sky Lights](https://dev.epicgames.com/documentation/unreal-engine/sky-lights-in-unreal-engine)

## 雾与暴露出的导入问题

- ExponentialHeightFog 用于承载体积雾渲染；局部体积在源坐标 (0, 15000, 12000) m，半径 11.5 km，Radial Extinction .18、Height Extinction 0、Albedo (.65, .72, .8)。球体完全在端盖之后，避免居所前方真空充满雾。它只是中央区域的有界薄雾，不是整个圆柱大气的精确模型。
- Volumetric Fog 视距 12 km、起始 10 m、散射 .2、Albedo (220,230,240)、Emissive 0。UE 5.8 的 `AddFogIfNeeded` 在全局密度为 0 时不注册体积雾：因此保留密度 .000001、Falloff 0、MaxOpacity .0002；关闭全局大气散射色，并将 **VolumetricFogExtinctionScale 设为 0**。引擎 `VolumetricFog.usf` 先计算全局消光，随后独立添加 LocalFogVolume 消光；实际雾来自有界局部体积。
- 原导入器在 `opacity < 1` 时无条件选择 Lit 玻璃母材质，丢掉 Unlit 标记。真实太阳照度会将原淡色透明层照成灰色。新增 `M_SceneUnlitGlass` 并按源材质的 `unlit + opacity` 属性恢复选择。已有实例只在仍使用旧通用 Glass 母材质时更新，保留自定义母材质；没有按某个材质序号写渲染特例。
- 轨道云层关闭居住环的透明物体雾混合，避免公里级以外的云层顶点接受局部高度雾。地球大气仍由 SkyAtmosphere 处理。

## 幂等性与编辑器工作流

`npm run unreal:lighting` 先运行 `prepare-photometry.py`，再运行 `ApplyResidenceLighting`。关卡更新按 `DistantStars.Lighting.*` 标签定位，不删除重建关卡；只在参数变化时保存。首次导入调用同一个 `ApplyResidenceLighting` 函数，并标定材质亮度。普通 `unreal:prepare` 只补缺失资产，保留手工编辑。

显式运行 lighting 会重新应用本方案的参数，覆盖对应参数的手工调校；不会修改相机、碰撞、入场路径或其他关卡几何。旧透明材质的修复依据本地 `Content/SceneData/residence.json` 中的源属性，仅发生在编辑器 authoring 流程，运行时仍不加载 SceneData。资源、截图与采样留在 Git 忽略目录；没有引入第三方素材或付费资源。

## 固定机位对照与可见结果

正式输出为 `unreal/Saved/Review/p1/`。六机位位置、FOV、时间、输出尺寸、TSR 比例和采样窗口与阶段 0 完全一致，未通过移动机位或调节截图亮度制造改善。拼图只等比缩放、并排排版。

| 机位 | 阶段 0 | 阶段 1 |
| --- | --- | --- |
| Interior | [原图](../../unreal/Saved/Review/p0/Review_Interior.png) | [原图](../../unreal/Saved/Review/p1/Review_Interior.png) |
| InteriorClose | [原图](../../unreal/Saved/Review/p0/Review_InteriorClose.png) | [原图](../../unreal/Saved/Review/p1/Review_InteriorClose.png) |
| Window | [原图](../../unreal/Saved/Review/p0/Review_Window.png) | [原图](../../unreal/Saved/Review/p1/Review_Window.png) |
| HabitatDepth | [原图](../../unreal/Saved/Review/p0/Review_HabitatDepth.png) | [原图](../../unreal/Saved/Review/p1/Review_HabitatDepth.png) |
| CapCity | [原图](../../unreal/Saved/Review/p0/Review_CapCity.png) | [原图](../../unreal/Saved/Review/p1/Review_CapCity.png) |
| Sky | [原图](../../unreal/Saved/Review/p0/Review_Sky.png) | [原图](../../unreal/Saved/Review/p1/Review_Sky.png) |

室内全景（左阶段 0，右阶段 1）：

![室内前后](../../unreal/Saved/Review/p1/interior-comparison.png)

家具近景（左阶段 0，右阶段 1）：

![近景前后](../../unreal/Saved/Review/p1/interiorclose-comparison.png)

城市纵深（左阶段 0，右阶段 1）：

![城市纵深前后](../../unreal/Saved/Review/p1/habitatdepth-comparison.png)

- 沙发暗部、织物纹理、地毯和桌面可读性提高；窗外灰色透明遮罩已消除。沙发顶部的强光、地板反射与法线细节仍偏硬，不能声称近景材质问题全部解决。
- 城市窗灯与信标参与发光和 Bloom，但高密度远景仍显杂乱；缺失的程序表面没有恢复，端盖仍是大片暗面，纵深机位远端仍有白色过亮弧面及粗糙色块。**城市与端盖的画面目标未达成，阶段 2 是主要待办。**
- 太阳出现更清楚的光晕；移除白天天空模板补光后，当前轨道时间的地球夜面变暗，大气边缘可见。夜面城市灯、星空曝光和完整天体材质属于阶段 5，不能将地球当前效果评价为已完成改善。
- 阶段 0 记录的入场实体墙遮挡仍存在；本阶段没有改动碰撞、输入或入场路线。
- 日志仍有与阶段 0 相同的部分材质实例 Nanite usage 提示；评审等待运行时编译后截图，但没有据此验证独立包的材质用途。持久化这些用途和材质重建在阶段 3 检查，不宣称本轮完成了打包验收。

完整六组拼图：[before-after-all.png](../../unreal/Saved/Review/p1/before-after-all.png)。Web 对照保留在阶段 0 的 `web/`，本阶段没有重做或修改 Web 图像。

## GPU 采样与边界

RTX 2080 Ti，驱动 595.71.05；UE 5.8.3，Vulkan SM6，Development Editor `-game -RenderOffscreen`，无浏览器 UI，时间固定为 0。1920×1080 输出、TSR 67%，ProfileGPU 实际内部 **1287×724**；Epic 3，VSync/动态分辨率关闭。每机位预热至少 300 帧，CSV 900 帧中取第 300–899 帧，共 600 帧。

正式 `p1/` 采样前 GPU 利用率低；另一个 Python 进程保留少量显存，但 `gpu-processes.log` 的 69 次进程采样未观测到其非零 SM 使用率（报告为 `-`，不等同于测出了精确 0%）。桌面仍在运行。此前 `p1-v4/` 在另一个 GPU 计算任务开始后室内均值升到 112.160 ms，已中止并保留，**不纳入正式性能结论**。`p1-v1` 至 `p1-v3` 为调校中的中间图，也不替代最终数据。

Lumen 使用软件追踪：`r.RayTracing=0`；VSM 为 1。以下均为毫秒，P95 使用最近秩法。

| 机位 | 阶段 0 GPU 均值 / P95 | 阶段 1 GPU 均值 / P95 | 阶段 1 整帧均值 / P95 |
| --- | ---: | ---: | ---: |
| Interior | 11.725 / 13.217 | 7.902 / 8.433 | 8.211 / 10.288 |
| InteriorClose | 9.412 / 10.539 | 9.057 / 9.797 | 9.338 / 11.484 |
| Window | 7.708 / 8.571 | 9.218 / 9.732 | 9.510 / 11.875 |
| HabitatDepth | 8.076 / 9.142 | 9.401 / 9.951 | 9.681 / 11.460 |
| CapCity | 6.269 / 7.343 | 7.077 / 7.594 | 7.359 / 9.135 |
| Sky | 8.578 / 9.770 | 6.243 / 6.759 | 6.684 / 8.814 |

六机位均低于 25/33 ms 阈值，但仍为静态、无 UI 的评审，不是动态交通、猫咪、Worker 与独立包的最终 G5 验收。室内全景阴影成本下降，窗外与城市机位总成本有所增加；这是整组灯光改动的实测结果，不能把全部差值单独归功于 VSM。

### CSV 图形队列分项均值

| 机位 | BasePass | ShadowDepths | Nanite VisBuffer | Lumen Reflections | 体积雾 | 半透明 | Postprocess | TSR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Interior | 0.110 | 1.279 | 0.537 | 0.443 | 0.433 | 0.066 | 0.532 | 1.286 |
| InteriorClose | 0.117 | 1.162 | 0.543 | 0.230 | 0.406 | 0.061 | 0.542 | 1.319 |
| Window | 0.589 | 1.242 | 0.582 | 0.349 | 0.692 | 0.060 | 0.547 | 1.341 |
| HabitatDepth | 0.841 | 1.225 | 0.601 | 0.301 | 0.707 | 0.044 | 0.552 | 1.360 |
| CapCity | 0.118 | 1.038 | 0.548 | 0.227 | 0.682 | 0.008 | 0.542 | 1.381 |
| Sky | 0.089 | 1.057 | 0.538 | 0.302 | 0.483 | 0.050 | 0.518 | 1.274 |

室内全景 ShadowDepths 从 5.856 ms 降到 1.279 ms；新体积雾计数器为 .406–.707 ms。计数器不覆盖全部 GPU 成本，不能直接求和作为总帧时间，也不能把图形队列的 Lumen Gather 小数值当作完整 GI 成本。

### ProfileGPU 单帧 Compute 队列

下表为每个机位截图时的单帧 inclusive 时间，**不是 600 帧平均/P95**；可与 GPU 图形队列重叠。

| 机位 | Lumen Scene Lighting | Lumen Screen Probe Gather |
| --- | ---: | ---: |
| Interior | 0.205 | 3.198 |
| InteriorClose | 0.224 | 4.362 |
| Window | 0.205 | 3.652 |
| HabitatDepth | 0.335 | 3.349 |
| CapCity | 0.222 | 3.182 |
| Sky | 0.197 | 1.106 |

## 验证结果与复现

| 检查 | 结果 |
| --- | --- |
| `npm test` | 41 文件、254 项通过；其中当前 `src/` 为原有 16 文件、108 项，其余为阶段 0 留存 WebHarness 快照中的原有测试；本阶段未新增测试用例 |
| `npm run build` | TypeScript 与 Vite 构建通过；原有大 chunk 提示保留 |
| `npm run unreal:build` | Development Editor 编译通过 |
| `npm run unreal:test` | 原命令重试后 CookedTextures、Coordinates、MovingInstances 三项通过；首次在用例开始前出现 `VK_ERROR_DEVICE_LOST`，没有 shader assert 信息，原因未确定，失败日志保留 |
| `npm run unreal:verify-assets` | 410 网格、276003 实例、72 源材质和全部交通路径校验通过 |
| 两次 `unreal:prepare` | 均成功，663 个 `.uasset/.umap` 的 SHA-256 与运行前一致 |
| 两次 `unreal:lighting` | 均成功，663 个资产 SHA-256 不变；日志分别为 `0 changed assets`、`RESIDENCE_LIGHTING: unchanged` |
| 六机位与采样 | 六张 1920×1080 PNG；配置与 p0 完全一致；每组有效帧 600，实际相机位置最大误差 < .001 cm |
| 资产管理 | 关卡、材质、截图与日志仍被 Git 忽略；引擎继续使用 `/media/Unreal/UE_5.8` |

本阶段没有构建新的独立包，没有执行动态漫游与输入验收，也没有删除编辑过的 Residence 关卡来重跑首次迁移；首次导入路径复用同一配置函数并通过编译检查。工作区已有的原生场景迁移等未提交工作均保留。所有本轮启动的编译、UE、截图及 GPU 监测进程已退出。

可复现命令：

```sh
npm run unreal:build
npm run unreal:prepare
npm run unreal:lighting
npm run unreal:review -- p1-repeat
```

- [实际灯光与后期参数](../../unreal/Saved/Review/p1-checks/lighting.json)
- [正式 GPU 摘要](../../unreal/Saved/Review/p1/summary.json)、[完整 ProfileGPU 日志](../../unreal/Saved/Review/p1/engine.log)
- [运行条件](../../unreal/Saved/Review/p1/run.json)、[GPU 整卡数据](../../unreal/Saved/Review/p1/gpu-conditions.csv)、[逐进程采样](../../unreal/Saved/Review/p1/gpu-processes.log)
- [机位、图像尺寸与进程采样核验](../../unreal/Saved/Review/p1/verification.json)
- [两次 prepare / lighting 哈希核验](../../unreal/Saved/Review/p1-checks/idempotence.json)、[源码哈希](../../unreal/Saved/Review/p1-checks/source-hashes.json)
- [Web 检查](../../unreal/Saved/Review/p1-checks/vitest.log)、[Web 构建](../../unreal/Saved/Review/p1-checks/web-build.log)、[UE 编译](../../unreal/Saved/Review/p1-checks/unreal-build.log)、[资产校验](../../unreal/Saved/Review/p1-checks/verify-assets.log)
- [原生检查成功记录](../../unreal/Saved/Review/p1-checks/native-tests-result.json)、[重试日志](../../unreal/Saved/Review/p1-checks/native-tests-retry.log)、[首次 device lost 日志](../../unreal/Saved/Review/p1-checks/native-tests.log)

本阶段只交付光照基础与可复现证据，**没有宣称 G1–G6 全部达成或 UE 整体画质已经超过 Web**。按方案“每阶段结束停下来，提交阶段验证文档和截图，等待人工确认再进入下一阶段”，在此等待确认；下一阶段是程序表面语义导出与材质移植。
