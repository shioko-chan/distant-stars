# Unreal 画面重建：阶段 0 基线与测量工具

本文保留该阶段的原始状态与数据。后续程序表面、门口开口、阴影漏光、材质用途和轨道夜灯已继续修正；最终结果见 [阶段 6 总体验证](unreal_visual_overhaul_p6.md) 与 [性能记录](unreal_visual_overhaul_p4.md)。

2026-10-05（Australia/Sydney）。对应 [实现方案](../architecture/unreal_visual_overhaul.md) 的阶段 0。

本阶段完成可复现的固定机位截图、Web 对照、GPU 分项和已有检查。**尚未实施阶段 1–6，没有以本阶段宣称画质改善。** 按方案要求，本阶段交付后等待人工确认，再调整灯光、曝光和后期。

## 实现与范围

- `review-cameras.json` 是六个评审机位的共同配置；UE 的 `Review` 文件夹包含对应 CameraActor。`prepare-review.py` 按标签更新，只修改评审机位，不重建关卡，不修改灯光、材质或几何。
- `npm run unreal:review -- <label>` 自动切换机位、保存 PNG、运行 ProfileGPU、采集 CSV、生成统计与环境记录。已有输出目录禁止覆盖。
- 开发模式 `-DSReview=<label>` 直接运行 Residence，绕过入场动画和浏览器界面。固定轨道/交通时间为 0，猫咪保持初始姿态；材质游戏时间也固定为 0。正常游戏的相机、输入与场景协议不走评审路径。
- `npm run unreal:review-web -- web web` 从 `web` 提交生成独立源码快照，仅注入相机/固定时间/采集钩子，保留 Three.js 的原始材质、几何、灯光、雾和后期。
- 修正 `unreal:prepare` 对已有白色占位纹理和猫咪材质的重复写入/编译，使相同输入的重复执行不改资产；未重建这些材质。
- 所有截图、CSV、原生资产、原始资源和生成源码快照留在被 Git 忽略的目录。没有购买或新增第三方视觉资源，没有修改模拟、存档、控制协议 2、DSG1 或 React 面板。

## 机位与截图

配置中的位置/目标为原居所 Y 向上坐标（米），UE 转换为 `(-z, x, y) × 100` 厘米。FOV 均为垂直角，转换为 UE 水平角后保持 16:9。

| 机位 | 位置 | 目标 | 垂直 FOV | UE / Web 原图 |
| --- | --- | --- | ---: | --- |
| Interior | (0, 1.8, -4.55) | (0, 1, -8) | 65° | [UE](../../unreal/Saved/Review/p0/Review_Interior.png) / [Web](../../unreal/Saved/Review/web/Review_Interior.png) |
| InteriorClose | (-2, 1.05, -6.25) | (-2, .62, -7.2) | 50° | [UE](../../unreal/Saved/Review/p0/Review_InteriorClose.png) / [Web](../../unreal/Saved/Review/web/Review_InteriorClose.png) |
| Window | (8.2, 2.2, 7.5) | (800, 150, 1700) | 52° | [UE](../../unreal/Saved/Review/p0/Review_Window.png) / [Web](../../unreal/Saved/Review/web/Review_Window.png) |
| HabitatDepth | (0, 8, 40) | (0, 8000, 23000) | 65° | [UE](../../unreal/Saved/Review/p0/Review_HabitatDepth.png) / [Web](../../unreal/Saved/Review/web/Review_HabitatDepth.png) |
| CapCity | (400, 900, 6000) | (0, 7500, -3.5) | 58° | [UE](../../unreal/Saved/Review/p0/Review_CapCity.png) / [Web](../../unreal/Saved/Review/web/Review_CapCity.png) |
| Sky | (0, 1.6, -10.5) | (150, 30, -1000) | 60° | [UE](../../unreal/Saved/Review/p0/Review_Sky.png) / [Web](../../unreal/Saved/Review/web/Review_Sky.png) |

近景机位距沙发目标点约 1.04 m。12 张原图均核验为 1920×1080；CSV 的实际 `View/PosX/Y/Z` 在整个统计窗口内与转换后的配置相符（最大误差 < 0.000001 cm）。地球、太阳与月球保持时间 0 的角位置，未为构图移动天体。

室内对照（左 Web，右 UE；仅等比缩小排版，未调亮、调色）：

![室内对照](../../unreal/Saved/Review/p0/interior-comparison.png)

端盖对照（左 Web，右 UE）：

![端盖对照](../../unreal/Saved/Review/p0/cap-city-comparison.png)

### 可见问题

1. UE 室内明显偏暗，沙发和地毯细节被压黑，地面局部反射却很亮。曝光、主光、室内补光尚未处于一致的亮度比例；不能把“使用了 Lumen”当成问题已解决。
2. Web 端盖上密集的程序窗户、环形分区，在 UE 中成为大片平面；轴向纵深机位的远端白色大面同样丢失了表面图案。阶段 2 的程序材质移植仍是必要工作。
3. Web 太阳有明显光晕，UE 基线主要是小型高亮光盘；地球亮度、纹理朝向和晨昏表现也存在差异。这些是画面基线，不是本阶段修复结果。
4. 原入场位置 `(0, 1.6, .6)` 向 `(0, 2.2, -30)` 看，在 UE 中被实体墙遮挡，见 [初次机位诊断图](../../unreal/Saved/Review/p0-initial/Review_Interior.png)。正式 Interior 移到墙外侧的室内前半段以评审家具；**遮挡缺陷仍保留，未通过改机位掩称已修复**。后续需检查端盖开口几何与入场路径。

## 采样条件

- RTX 2080 Ti，驱动 595.71.05，NixOS；NVML 报告总显存 22528 MiB。正式采样前 GPU 利用率 5%，显存 1996 MiB，无其他计算进程；后台桌面仍在运行。UE 与 Web 截图顺序执行，不同时占用 GPU。
- 引擎 `/media/Unreal/UE_5.8`，5.8.3；Development Editor `-game -RenderOffscreen -ForceRes`，Vulkan SM6。没有复制引擎。
- 输出 1920×1080；TSR 67%，ProfileGPU 实测内部 **1287×724 → 1920×1080**。动态分辨率关闭，VSync 关闭，帧率上限为 0；Scalability 各项为 Epic（3）。
- Lumen GI/反射开启；`r.RayTracing=0`，因此此处使用软件追踪，即使 `r.Lumen.HardwareRayTracing=1` 也不能据此声称启用了硬件光追。`r.Shadow.Virtual.Enable=0`，当前仍非 VSM。
- 每机位先预热至少 300 帧，着色器编译结束后才计数；截图和单帧 ProfileGPU 后另录 900 个 CSV 帧，沿用 `summarize-profile.py --start 300 --frames 600` 的有效帧定义。六组统计窗口均无 PSO misses。
- 本基线为固定时间、无浏览器 UI 的静态场景。未计入动态交通提交、猫咪漫游、React/Worker 的完整游戏负载，不代表独立包或动态漫游性能验收。
- Web：`ed60a93c8714ef69fcb0be5d2d3683d72f960c66`，Three.js 0.173.0，Chromium 154.0.8037.92，ANGLE / NVIDIA RTX 2080 Ti / OpenGL ES 3.2，像素比 1；保留其 ACES 曝光 .9、MSAA/VSM/Bloom。每机位等待 120 帧，场景时间不推进。无页面或资源加载错误。Web 与 UE 使用各自原有抗锯齿，因此这是同姿态画面对照，不是相同渲染管线对照。

## 帧时间结果

所有时间单位为 ms，每机位 600 个有效帧；P95 使用最近秩法。

| 机位 | GPU 均值 | GPU P95 | 整帧均值 | 整帧 P95 |
| --- | ---: | ---: | ---: | ---: |
| Interior | 11.725 | 13.217 | 12.092 | 14.809 |
| InteriorClose | 9.412 | 10.539 | 9.787 | 12.314 |
| Window | 7.708 | 8.571 | 7.969 | 10.235 |
| HabitatDepth | 8.076 | 9.142 | 8.337 | 10.008 |
| CapCity | 6.269 | 7.343 | 6.542 | 8.128 |
| Sky | 8.578 | 9.770 | 8.972 | 11.374 |

六个静态机位均低于方案的 GPU 25/33 ms 阈值；G5 对最终画质、完整动态游戏和各画质档的验收仍待后续阶段，不能将这组较暗且缺少程序表面的基线当成最终达标。

### CSV 图形队列分项均值

此表使用原始计数器 `GPU/Basepass`、`GPU/ShadowDepths`、`GPU/NaniteVisBuffer`、`GPU/LumenReflections`、`GPU/Translucency`、`GPU/Postprocessing`、`GPU/TemporalSuperResolution`。**并非全部 GPU 成本，也不直接相加为总帧时间。**

| 机位 | BasePass | ShadowDepths | Nanite VisBuffer | Lumen Reflections | Translucency | Postprocess | TSR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Interior | .163 | 5.856 | .737 | .436 | .075 | .538 | 1.399 |
| InteriorClose | .125 | 4.816 | .556 | .196 | .052 | .335 | 1.286 |
| Window | .610 | 1.413 | .619 | .337 | .106 | .342 | 1.540 |
| HabitatDepth | .851 | 1.417 | .643 | .367 | .038 | .353 | 1.598 |
| CapCity | .134 | 1.445 | .589 | .261 | .006 | .359 | 1.451 |
| Sky | .089 | 4.329 | .550 | .236 | .051 | .325 | 1.308 |

### ProfileGPU 异步计算分项

UE 5.8 本次 CSV 的 `GPU/LumenScreenProbeGather` 只有图形队列部分，约 .009–.025 ms；不能用它代表 Lumen GI 全部耗时。下表取每个机位截图时 **单帧 Compute 队列的 inclusive 时间**，不计算或冒充 600 帧平均/P95。完整图形与 Compute 树均保存在 `engine.log`，摘要随 `--gpu-log` 导出。

| 机位 | Lumen Scene Lighting | Lumen Screen Probe Gather |
| --- | ---: | ---: |
| Interior | .201 | 1.992 |
| InteriorClose | .205 | 2.089 |
| Window | .195 | 2.601 |
| HabitatDepth | .328 | 2.321 |
| CapCity | .195 | 1.938 |
| Sky | .190 | 1.119 |

当前阴影是室内/天空视角最大的图形队列开销（4.3–5.9 ms）；窗外城市中 TSR、阴影、Lumen 异步 Gather 是后续需持续关注的部分。半透明基础绘制 .006–.106 ms，不支持在本组机位下把它认定为主瓶颈。以上是定位依据，并未做删除阴影或降低画质的优化。

### 原 57 ms 如何解释

[旧记录](unreal_visual_sample.md) 的 56.973 ms 来自 888×500、Vulkan SM5、运行时程序网格、动态交通/动画和共享 GPU 训练负载；当时阴影仅 4.912 ms。它与现在的原生关卡、SM6、Lumen、静态机位不同。

本轮没有复现 57 ms，也不能把 57 ms 全部归因于某个渲染 pass，或把两次数字之差当成本轮优化收益。当前六个机位的可操作瓶颈已记录；要严格分解历史 57 ms，还需历史构建、相同机位/动画/分辨率及可控共享负载的复现实验，本阶段未做该实验。

## 验证与幂等性

| 检查 | 结果 |
| --- | --- |
| `npm test` | 16 个文件、108 项通过；未新增测试用例 |
| `npm run build` | TypeScript 与 Vite 构建通过；原有大 chunk 提示仍在 |
| `npm run unreal:build` | Development Editor 编译通过 |
| `npm run unreal:test` | CookedTextures、Coordinates、MovingInstances 三项通过 |
| `npm run unreal:verify-assets` | 410 网格、276003 实例、72 材质和交通路径校验通过 |
| `unreal:prepare` 连续两次 | 均成功；全部 662 个 `.uasset/.umap` 哈希与运行前一致 |
| 机位脚本连续两次 | 第一次更新到最终机位，第二次 `unchanged, count=6`；关卡哈希不变 |
| UE/Web 截图 | 12 张 1920×1080 PNG，硬件渲染；UE 实际机位与配置一致 |
| GPU 统计 | 每机位 900 帧 CSV 中取第 300–899 帧；ProfileGPU 图形/异步树均有输出 |

最终 Residence 关卡 SHA-256：`be0e2f14fa173c3529bb4e897cdfd12567e279e027b8655bdbdde61f59cc6ca9`。

Web 对照起初缺少太阳系图片，从本机保留的原始 `web` 资源恢复到被忽略的 `public/textures/solar/`；来源/许可沿用该目录的 `sources.html`，未下载新素材。

本次未打包新的独立游戏，也未执行动态漫游性能或交互验收。工作区已有的原生关卡迁移等未提交改动保留；本报告以当前实际运行的工作区为基线，不把 HEAD 单独当作完整复现来源。

## 输出与复现

- [UE 统计及 ProfileGPU 摘要](../../unreal/Saved/Review/p0/summary.json)
- [UE 运行条件](../../unreal/Saved/Review/p0/run.json)、[GPU 利用率/显存/温度/功耗记录](../../unreal/Saved/Review/p0/gpu-conditions.csv)
- [完整 ProfileGPU 日志](../../unreal/Saved/Review/p0/engine.log)
- [Web 版本、GPU、配置与错误记录](../../unreal/Saved/Review/web/run.json)
- [原生检查结果](../../unreal/Saved/NativeTests/index.json)
- [PNG、机位及两次资产哈希核验](../../unreal/Saved/Review/p0/verification.json)

```sh
npm run unreal:build
npm run unreal:prepare
npm run unreal:review -- p0-repeat
npm run unreal:review-web -- web web-repeat
```

运行细节及本地 Chromium/依赖设置见 [Unreal README](../../unreal/README.md#固定机位画面评审)。正式 `p0/`、`web/` 已保留；排查过程的 `p0-initial/`、`web-initial/` 不用于正式性能结论。

下一步是阶段 1 的光照叙事、物理光强、曝光、天空捕获与后期，须在本阶段人工确认后开始；程序材质、近景几何、VSM/HWRT 对比、天空表现和战略视图仍按后续阶段推进。
