# 视觉重建阶段 2：原生程序表面

2026-10-05。阶段 2 的六类图案、属性导入、湖面法线和地表细节已接通。下文保留该阶段原始采样和发现的问题；后续修复结果见文末及阶段 3、4。用户已授权连续推进，无逐阶段确认门槛。

## 导出与原生制作

- `export-surfaces.mjs` 从 `residence.json.sourceCommit=2291179fbecb1ea0d13bffe74497741ac3ab7e67` 提取源代码，用 Three.js 0.173.0 **仅离线**构造几何。开发依赖不进入 React 运行包。
- 按位置、法线、索引的 SHA256 与 PBR 参数匹配；UV 逐元素验证在 0.05 m 浮点容差内。匹配失败即停止，不按材质序号猜身份。
- 得到 **6 个独立程序键、42 个网格、213936 字节 patternEdge**。方案中“7 种/处”与源码不符：两个端盖共用 `habitat-cap-inner-v9`；内壁街区仍使用原有城市纹理，不存在第七份 GLSL。
- 新增独立 `surfaces.json/bin` 制作元数据，不改 `residence` v1、DSG1、控制协议 2 或存档 v3。导入器按 pattern 选择母材质。
- 在已导入的原生网格上只补 UV1 边缘值、全精度 UV，光照 UV 移至 UV2；预检几何是否仍匹配。没有重建关卡或重新导入家具。
- 大端盖只有约 520 个三角形，关闭它的 Nanite/自动减面，保留 18 m 宽舱门的精确轮廓。旧的自动简化封住了开口；新的舱门机位已能看入房间。
- 编辑器内的网格/材质仍是运行时权威资产。普通 `unreal:prepare` 只创建缺失母材质；显式 `unreal:surfaces` 首次按元数据标记补入属性，重复不覆盖制作结果。

## 材质

共享 HLSL 在 `unreal/Shaders/HabitatSurfaces.ush`，由 UE 自动映射 `/Project`。原始 `surfaceHash/Noise/Detail`、DDX/DDY 足迹过滤、远处窗格平均覆盖都已保留。

| 源语义 | 原生母材质 | 新增或恢复 |
| --- | --- | --- |
| habitat-cap-inner-v9 | M_HabitatCapInner | 窗格、片区亮灯、平台、结构肋、轮缘板缝；亮灯率/颜色/尺度/nits 可编辑 |
| habitat-hull-v1 | M_HabitatHull | 外壳板缝、肋骨、时间驱动红色航标 |
| city-park-v1 | M_Park | 草木区域、步道；近景 CC0 色图、法线、粗糙度 |
| city-farm-v2 | M_Farm | 田块、垄线、灌溉边界、少量生长灯；近景 CC0 土壤细节 |
| city-lake-v1 | M_Lake | UV1 岸线、交叉波法线；真实照明/反射代替假自发光水面亮斑 |
| vertical-farm-v1 | M_VerticalFarm | 22 层玻璃农场、生长灯；楼层也按像素足迹抗锯齿 |

湖面使用 Lit 不透明水面，F0≈0.0204（Specular=0.255，IOR 1.333），波法线强度 0.12；岸线照明 80 nits 比例。它没有水下折射，不冒充 Single Layer Water。公园/农田细节在 20–80 m 间淡出，原米制程序图案继续覆盖远景。

CC0 资源来自 Rob Tuytel / Poly Haven：[Aerial Grass Rock](https://polyhaven.com/a/aerial_grass_rock)（15 m）、[Brown Mud Leaves 01](https://polyhaven.com/a/brown_mud_leaves_01)（1.3 m）。各 2K 色图/NormalGL/粗糙度；来源、SHA256、大小见 `asset-sources/surfaces/manifest.json`。二进制仍被 Git 忽略。暂不铺 PCG 草叶：固定居所相机距公园很远，先解决基础表面与当前光照问题，避免为不可见细节增加实例。

## 截图与测量

沿用原六机位、1920×1080、TSR 67%、固定时间 0、暖机 300 帧、采样 CSV 第 300–899 帧。输出为编辑器 `-game`，不含浏览器 UI，并非打包性能承诺。

| 机位 | GPU mean ms | P95 ms |
| --- | ---: | ---: |
| Review_Interior | 8.130 | 8.758 |
| Review_InteriorClose | 134.686 | 164.821 |
| Review_Window | 17.880 | 112.215 |
| Review_HabitatDepth | 9.787 | 10.390 |
| Review_CapCity | 7.345 | 7.895 |
| Review_Sky | 6.437 | 6.985 |

**共享 GPU 污染：** InteriorClose 和 Window 期间另一个 Python GPU 任务活跃，帧时间达到百毫秒。保留原数据和 `gpu-processes.log`，不能据此评价自身 GPU 性能，也不能宣称 G5 通过。其余机位的数据亦只代表各自采样时段。

| 机位 | 阶段 1 | 阶段 2 | web 原版 |
| --- | --- | --- | --- |
| Interior | [PNG](../../unreal/Saved/Review/p1/Review_Interior.png) | [PNG](../../unreal/Saved/Review/p2/Review_Interior.png) | [PNG](../../unreal/Saved/Review/web/Review_Interior.png) |
| InteriorClose | [PNG](../../unreal/Saved/Review/p1/Review_InteriorClose.png) | [PNG](../../unreal/Saved/Review/p2/Review_InteriorClose.png) | [PNG](../../unreal/Saved/Review/web/Review_InteriorClose.png) |
| Window | [PNG](../../unreal/Saved/Review/p1/Review_Window.png) | [PNG](../../unreal/Saved/Review/p2/Review_Window.png) | [PNG](../../unreal/Saved/Review/web/Review_Window.png) |
| HabitatDepth | [PNG](../../unreal/Saved/Review/p1/Review_HabitatDepth.png) | [PNG](../../unreal/Saved/Review/p2/Review_HabitatDepth.png) | [PNG](../../unreal/Saved/Review/web/Review_HabitatDepth.png) |
| CapCity | [PNG](../../unreal/Saved/Review/p1/Review_CapCity.png) | [PNG](../../unreal/Saved/Review/p2/Review_CapCity.png) | [PNG](../../unreal/Saved/Review/web/Review_CapCity.png) |
| Sky | [PNG](../../unreal/Saved/Review/p1/Review_Sky.png) | [PNG](../../unreal/Saved/Review/p2/Review_Sky.png) | [PNG](../../unreal/Saved/Review/web/Review_Sky.png) |

补充表面机位见 `review-surface-cameras.json`；首轮输出 `p2-surfaces/` 与 `web-surfaces/`。两端均保持同一姿态。这些是辅助机位，不替换原六机位基线。

| 表面 | UE | web |
| --- | --- | --- |
| Cap | [PNG](../../unreal/Saved/Review/p2-surfaces/Surface_Cap.png) | [PNG](../../unreal/Saved/Review/web-surfaces/Surface_Cap.png) |
| Hull | [PNG](../../unreal/Saved/Review/p2-surfaces/Surface_Hull.png) | [PNG](../../unreal/Saved/Review/web-surfaces/Surface_Hull.png) |
| Park | [PNG](../../unreal/Saved/Review/p2-surfaces/Surface_Park.png) | [PNG](../../unreal/Saved/Review/web-surfaces/Surface_Park.png) |
| Lake | [PNG](../../unreal/Saved/Review/p2-surfaces/Surface_Lake.png) | [PNG](../../unreal/Saved/Review/web-surfaces/Surface_Lake.png) |
| Farm | [PNG](../../unreal/Saved/Review/p2-surfaces/Surface_Farm.png) | [PNG](../../unreal/Saved/Review/web-surfaces/Surface_Farm.png) |
| VerticalFarm | [PNG](../../unreal/Saved/Review/p2-surfaces/Surface_VerticalFarm.png) | [PNG](../../unreal/Saved/Review/web-surfaces/Surface_VerticalFarm.png) |
| Doorway | [PNG](../../unreal/Saved/Review/p2-surfaces/Surface_Doorway.png) | [PNG](../../unreal/Saved/Review/web-surfaces/Surface_Doorway.png) |

## 验证及剩余问题

- 现有 `npm test`：41 文件 / 254 用例通过（含被保存在 Saved 中的 web 基线测试；没有新增测试）。`npm run build` 与 `unreal:verify-assets` 通过。
- 原生编译通过；`DistantStars.Native.CookedTextures/Coordinates/MovingInstances` 三项通过。日志在 `p2-checks/`，编译日志在 `p2-build.log`。
- 首次旧导出与源指纹比较发现圆筒 UV 极小浮点差异；位置/法线/索引精确一致，UV 显式加容差后才导出。没有放宽几何匹配。
- `p2-initial` 捕获完成后汇总因 UE 多线程日志中被切开的 UTF-8 字符失败；汇总器只对日志使用字符替换，CSV 数值未改变，已重新汇总。
- **未完成验收：** 城市的太阳漏光白弧带、窗户亮度、近景可读性仍需修正。关闭雾/大气白弧带仍在；关闭直接光照白弧带消失，已将问题缩小到直接光照/阴影。诊断截图在 `p2-diagnostic-no-fog/` 和 `p2-diagnostic-no-direct/`。
- 辅助 Farm 机位首轮实际拍到覆盖在农田上的公园斑块（CPU 射线最近命中 park，第二个才是 farm），不把该截图当作土壤细节验收。机位已移到真正的农田位置，后续与 web 一起重拍。
- 字节幂等验证在阶段 3 材质制作完成后一并记录；当前不声称本阶段完整验收通过。

## 阶段 3 更新

`p3-checks/idempotence.json` 已完成：prepare、surfaces、materials 各两次、676 资产、0 变化。白色弧带已定位为 VSM 远端遮挡覆盖范围，并以 LastLevel=24 修复，见阶段 3 文档。修正后的农田机位已同时采集 `p3-surfaces` 与 `web-surfaces-final`；近景光照问题仍在处理，不能仅凭程序图案恢复就宣称 G1 验收完成。

## 最终更新

农田近景亮斑来自 Epic 定向 VSM 的 -1.5 LOD bias；将 Epic 配置改为 -0.5 后消除，High 和 Medium 不改。公园/农田原程序表面含模拟天幕/生长灯的自照明项；近景贴图现在同时调制这一项，阴影中也保留草和土的细节。该项是保留原场景设计的近似，不代表草地自身发光的物理模型。

最终七个表面/门口机位位于 [inward-surfaces](../../unreal/Saved/Review/inward-surfaces/)，对应 web 在 [web-surfaces-final](../../unreal/Saved/Review/web-surfaces-final/)。没有增加 PCG 草叶；当前近景改善来自表面细节，不宣称已有植被几何。固定截图证实图案、门口和亮斑修复，不能证明所有运动场景完全无闪烁。

最终近景还定位并修复了源模型的极坐标网格绕序错误：31 个 `park-blob` / `lake-blob` 原网格朝向居住环外侧，原 web 同样会背面剔除，看到的是下方底板。`ApplyResidenceSurfaces` 按网格语义名称一次反转绕序与法线，仍保留单面材质、原顶点位置/UV；以 `DistantStars.InwardSurface=1` 标记避免再次反转。不改模拟碰撞或地理格式。此前 `final-surfaces/Surface_Park.png` 不能用来证明草地细节，最终证据使用 `inward-surfaces`。
