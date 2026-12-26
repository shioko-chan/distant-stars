# 阶段 4：GPU 性能与三档画质

2026-10-05。RTX 2080 Ti / 595.71，UE 5.8.3 Vulkan SM6。固定 1920×1080 输出；每机位先预热 300 帧，再记录 900 帧，统计原始 CSV 第 300–899 帧。所有数值为 GPU 毫秒，不是 CPU 帧率推算。

最终 `release-high` 六机位均无外部 GPU 活动：平均 **5.356–8.107 ms**、P95 **5.862–8.595 ms**，达到 G5。最终 Medium 为 4.308–6.706 ms。下文保留三档/HWRT 过程对照，最终修复后的逐机位数据在文末；没有把共享 GPU 的旧样本作为验收结果。

三档在 `scripts/unreal/quality-presets.json`：Medium=引擎档 1 / TSR 67%，High=档 2 / 67%，Epic=档 3 / 100%。启动例：`DS_QUALITY=High npm run unreal:run`；测量例：`DS_QUALITY=High npm run unreal:review -- label`。

## 固定六机位

表中为平均 / P95。

| 机位 | Medium 67% | High 67% | Epic 100% | High HWRT 67% |
| --- | --- | --- | --- | --- |
| Interior | 8.349 / 13.263 | 7.098 / 7.600 | 14.910 / 15.420 | 7.429 / 7.934 |
| InteriorClose | 6.466 / 6.961 | 8.078 / 8.620 | 17.928 / 19.185 | 8.064 / 8.564 |
| Window | 6.271 / 6.769 | 7.680 / 8.183 | 15.836 / 16.399 | 8.133 / 8.637 |
| HabitatDepth | 6.623 / 7.126 | 7.946 / 8.427 | 15.636 / 16.183 | 8.334 / 8.823 |
| CapCity | 4.309 / 4.817 | 5.342 / 5.853 | 12.094 / 12.583 | 5.523 / 6.027 |
| Sky | 4.770 / 5.277 | 5.694 / 6.196 | 9.648 / 10.250 | 6.078 / 6.568 |

High 软件 Lumen 与 High HWRT 的全部有效采样窗口均未记录到其他进程的 GPU 活动，达到 G5（平均 ≤25 ms，P95 ≤33 ms）。窗口对齐方法：CSV starttimestamp + 原始 FrameTime 累和，并在 pmon 本地时间转换 UTC 后前后扩展 1 秒；没有删帧或改变统计窗口。`sample-gpu-conditions.json` 保留逐机位结果。桌面合成器仍在运行。

Medium 室内机位与原 web 对照截图进程短暂重叠；Epic 天空窗口附近记录到一次外部 Python 活动。二者原始值保留，不能当作无争用性能证据。`p3` 和 `p3-surfaces` 更严重的外部 GPU 占用也保留在原目录，未混入上表。

## 硬件光追

`DS_REVIEW_HWRT=1` 只对该次采样打开 r.RayTracing、SkinCache 编译与 Lumen HWRT，不修改 `/media/Unreal/UE_5.8`。日志与元数据确认 r.RayTracing=1、Vulkan 光追着色器启用，GPU 出现 RayTracingScene / DynamicGeometry 分项。

最初两次因命令行 ini 覆盖语法未对每个键带配置节，SkinCache 没有生效，在场景启动前退出。已按本机 ConfigCacheIni 解析器修正；完整有效结果在 `p4-hwrt-final`。这两次失败不是完成的性能采样。

HWRT High 比软件 High 增加约 0–0.45 ms GPU，未观察到值得以默认开启换取的固定机位收益，因此保持软件 Lumen。大型实例场景的光追更新成本仍应单独检查；本轮 Review 固定了交通、猫和时间，不能代替动态游戏压力测试。

## 按分项作出的选择

没有删除 Lumen、关闭全局阴影或降低到 67% 以下。单面材质、原生实例和不透明立面保留；无新增大面积透明窗壳。VSM 末级 24 修复 30 km 场景远端漏光。随后近景诊断发现 Epic 定向光 -1.5 LOD bias 造成农田局部亮斑；-0.5 消除，已写入 DefaultScalability 的 Epic 档，High/Medium 保留各自默认。最终复查另存，不能把旧 Epic 表当作该修正后的精确成本。

- [完整原始 High 数据](../../unreal/Saved/Review/p4-high/summary.json)
- [完整原始 HWRT 数据](../../unreal/Saved/Review/p4-hwrt-final/summary.json)
- [GPU 活动对应窗口](../../unreal/Saved/Review/p4-high/sample-gpu-conditions.json)
- [Epic 阴影亮斑修复对照](../../unreal/Saved/Review/ground-vsm-resolution/Surface_Farm.png)

引擎依据：[Lumen 性能指南](https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-performance-guide-for-unreal-engine)、[硬件光追](https://dev.epicgames.com/documentation/unreal-engine/hardware-ray-tracing-in-unreal-engine)，以及本机 UE 5.8.3 的 BaseScalability.ini / ConfigCacheIni.cpp。

## 最终材质/窗框复查（朝向修复前）

已确认 Epic 的实际 `ResolutionLodBiasDirectional=-0.5`、VSM LastLevel=24 生效。下表来自 `final-high-verified` / `final-epic`，包括新的 552 根窗框。统计方法不变，原始 CSV 不删帧。

| 机位 | High 平均/P95 ms | Epic 平均/P95 ms | 有外部 GPU 活动 |
| --- | --- | --- | --- |
| Interior | 7.618 / 7.632 | 18.417 / 16.221 | Epic |
| InteriorClose | 8.670 / 8.558 | 22.729 / 20.161 | High、Epic |
| Window | 9.300 / 8.412 | 19.130 / 17.041 | High、Epic |
| HabitatDepth | 9.343 / 8.573 | 19.824 / 22.645 | Epic |
| CapCity | 6.114 / 5.854 | 12.888 / 12.605 | 无 |
| Sky | 6.609 / 6.279 | 11.080 / 10.968 | Epic |

High 纵深 CSV 分项均值：Nanite VisBuffer 1.299、Nanite BasePass 0.267、ShadowDepths 1.416、LumenSceneUpdate 0.402、LumenReflections 0.391、TSR 0.712、Translucency 0.033 ms。分项有异步重叠，不能相加作为总 GPU 时间。

此次捕获最初因 TraceServer 子进程打断 `REVIEW_CAMERA` 行而汇总失败；原始数据在 `final-high`。工具已改用 UE 的独立 `-abslog`，并将子进程 stdout 保存在 `launcher.log`；重新采集完整通过，无需修改帧统计方法。

## 最终朝向修复后的 High（G5）

`release-high` 包含最终 31 个公园/湖泊朝向修复和所有本轮材质、窗框。六个有效采样窗口均无外部进程 GPU 活动（桌面合成器除外），1920×1080 / TSR 67%，每机位 600 个有效帧。结果达到平均 ≤25 ms、P95 ≤33 ms。

| 机位 | GPU 平均 ms | P95 ms |
| --- | ---: | ---: |
| Interior | 7.134 | 7.624 |
| InteriorClose | 7.859 | 8.492 |
| Window | 7.877 | 8.380 |
| HabitatDepth | 8.107 | 8.595 |
| CapCity | 5.356 | 5.862 |
| Sky | 5.784 | 6.279 |

[原始 CSV 汇总](../../unreal/Saved/Review/release-high/summary.json)；[逐机位 GPU 活动](../../unreal/Saved/Review/release-high/sample-gpu-conditions.json)。这是无 UI 的静态居所 GPU 时间，不据此宣称完整游戏达到对应 FPS。

最终 `release-medium` 六个有效窗口也均无外部 GPU 活动：

| 机位 | GPU 平均 ms | P95 ms |
| --- | ---: | ---: |
| Interior | 5.841 | 6.340 |
| InteriorClose | 6.487 | 6.989 |
| Window | 6.339 | 6.834 |
| HabitatDepth | 6.706 | 7.201 |
| CapCity | 4.308 | 4.815 |
| Sky | 4.781 | 5.284 |

[最终 Medium 数据](../../unreal/Saved/Review/release-medium/summary.json)及[条件](../../unreal/Saved/Review/release-medium/sample-gpu-conditions.json)。

最终 High 纵深分项均值（`release-high`）：Nanite VisBuffer 0.841、Nanite BasePass 0.265、ShadowDepths 1.410、LumenSceneUpdate 0.345、LumenReflections 0.383、TSR 0.686、Translucency 0.034 ms。
