# 阶段 6：战略视图与最终验证

2026-10-05。银河、恒星系和星球继续消费原来的模拟数据及 DSG1 顶点；没有改存档 v3、控制协议 2、地理坐标、海陆判断、拾取或 React 面板。

## 绘制改动

- 银河恒星由各自的程序球体改为单个原生 ISM 批次的 HDR 精灵。保留每颗星的原位置和光谱颜色，新增亮核、光晕和 Bloom。背景星为另一个实例批次；18 个低亮度分层 billboard 表达星云。
- 恒星系保留实体太阳光盘与中心点光源，添加临边昏暗、日冕精灵。行星改为纹理 Lit 材质，受中心恒星照亮；空气稀薄/无大气的月球和水星不加大气边缘。
- 轨道和航线改为相机朝向的四顶点带状网格，在材质中按视口高度、视角和深度保持 0.8–4 像素线宽并做边缘抗锯齿。缩放时只更新线材质相机参数，不重建轨道顶点。
- 地形使用原始地理底色与三平面 CC0 草/土细节，以高度和坡度混合，加近景法线；远处淡出回原始地表颜色。没有移动顶点或改变权威地理数据。
- 星球显示半径只有约 1.8 km，属于缩尺战略示意。为此使用原生受光薄边缘散射，没有把真实尺度 SkyAtmosphere/体积云硬套到模型上。完整天气、体积云和植被不是本轮结果。
- 精灵基础面保存为 `/Game/Geometry/SM_StarQuad` 并纳入 cook，避免编辑器能加载引擎平面而独立包缺失。新增材质由 `npm run unreal:strategic` 幂等制作，后续可直接在编辑器维护。

战略太阳 `800 nits` / 日冕 `25 nits` 为图示曝光标定；不能与居所物理太阳的 1.47×10⁹ nits 混为一套天文摄影数值。恒星作为发光体仍用 Unlit；行星和地形使用 Lit，G6 的目标不是强行让发光恒星受其他灯光照亮。

## 可复现对照

`node scripts/unreal/export-strategic-review.mjs` 使用 seed=71039，从当前 React 组件的原始 `useViewport` 参数和 `NativeTerrain.update()` 取得场景，再用原始 DSG1 编码器生成采样包。只在 Vite SSR 内存中截取输出，不修改运行时代码。

```sh
npm run unreal:review -- galaxy unreal/Saved/Review/StrategicFixtures/galaxy.json
npm run unreal:review -- system unreal/Saved/Review/StrategicFixtures/system.json
npm run unreal:review -- planet unreal/Saved/Review/StrategicFixtures/planet.json
node scripts/unreal/review-strategic-web.mjs
```

原 web 快照提交为 `ed60a93c8714ef69fcb0be5d2d3683d72f960c66`。银河和星球使用同初始视角、seed、1080p 输出。旧恒星系是 SVG 平面图，因此只作设计参考，不称为同机位 3D 对照。原 web 截图由硬件 Chromium 完成，加载错误列表为空，记录在 `web-strategic/run.json`。

| 视图 | 原 web | UE |
| --- | --- | --- |
| 银河 | [原版](../../unreal/Saved/Review/web-strategic/GalaxyMap.png) | [HDR 恒星与星云](../../unreal/Saved/Review/p6-galaxy/Review_GalaxyMap.png) |
| 恒星系 | [SVG 参考](../../unreal/Saved/Review/web-strategic/SystemView.png) | [Lit 行星、光晕和轨道](../../unreal/Saved/Review/p6-system/Review_SystemView.png) |
| 星球 | [原版](../../unreal/Saved/Review/web-strategic/PlanetView.png) | [Lit 地表与边缘](../../unreal/Saved/Review/p6-planet-final/Review_PlanetGlobe.png) |
| 近地表 | — | [三平面细节](../../unreal/Saved/Review/p6-planet-final/Review_PlanetGround.png) |

## 性能与验证范围

初次完成战略材质后的空闲 GPU 采样：1080p / TSR 67%，900 帧中的第 300–899 帧，银河 GPU 平均/P95=3.415/3.932 ms、恒星系=3.344/3.854 ms、星球整体=3.753/4.269 ms、近地表=4.531/5.051 ms。原数据在 `p6-galaxy`、`p6-system`、`p6-planet`；最后补地球边缘后的独立原始数据在 `p6-planet-final`，整体=2.806/3.326 ms、近地表=3.241/3.754 ms，两窗口均无外部 GPU 活动。这是不同采样时刻，不把差值归因于增加边缘材质的“优化”。

这些是静态视图绘制数据，不包括浏览器 UI、模拟压力或玩家快速连续切换场景。以下记录检查结果；没有为本轮增加测试用例。

## 最终代码和资产检查

| 检查 | 结果与原始日志 |
| --- | --- |
| 既有 npm test | 41 文件 / 254 用例通过，包括 Saved 中保留的原 web 测试；`p3-checks/final-vitest.log` |
| TypeScript / Vite | 通过；`p3-checks/final-web-build.log`，打包时再次构建。保留既有的 >500 KB chunk 提示 |
| UE Editor C++ | 通过；`final-checks/inward-build.log`（含公园/湖泊绕序修复） |
| 既有 UE Native | CookedTextures、Coordinates、MovingInstances：3 成功 / 0 失败；`p3-checks/final-native.log` |
| 资源交换契约 | `unreal:verify-assets` 通过：410 个源网格、276003 个源实例、72 个材质；`final-checks/verify-assets.log` |
| 脚本语法 / diff | 所有 Unreal Python AST、Node mjs 语法与 git diff --check 通过 |
| 制作幂等性 | 最终 **685 个 .uasset/.umap** 的 SHA256：prepare、lighting、surfaces、materials、facades、sky、strategic 各执行两次，14 次全部成功、每次 **0 文件变化** |

[最终幂等性报告及每次日志](../../unreal/Saved/Review/final-geometry-checks/idempotence.json)。该检查在公园/湖泊绕序修复后进行，包含关卡、材质、家具、窗框、天空及战略资产。资源原图、原生资产和所有截图仍被 Git 忽略，Git 仅保留制作代码、配置、来源清单与文档。

## Linux 独立包

`npm run unreal:package` 已完成 UE Development 编译、cook、stage、pak 与 archive，UAT `BUILD SUCCESSFUL / ExitCode=0`，约 190 秒。最新包在 `unreal/Packaged/Linux/`，日志为 `final-checks/package.log`。

随后直接运行已打包的 `DistantStars` 可执行文件：居所 6 机位、银河 1、恒星系 1、星球 2，共 **10 张 1920×1080 截图**，四次进程均 ExitCode=0 且写出完成标记。元数据明确为 `packaged development`。人工查看画面并检索日志，未出现材质编译失败、缺失 cooked 资源或错误行。

- [包内居所](../../unreal/Saved/Review/packaged-residence/Review_Interior.png)
- [包内银河](../../unreal/Saved/Review/packaged-galaxy/Review_GalaxyMap.png)
- [包内恒星系](../../unreal/Saved/Review/packaged-system/Review_SystemView.png)
- [包内星球](../../unreal/Saved/Review/packaged-planet/Review_PlanetGlobe.png)
- [四场景运行结果](../../unreal/Saved/Review/final-checks/packaged-review.json)

包内复查用于验证 cook 后的实际三维画面；没有浏览器 UI，也未监控该轮 GPU 争用，不把它的 CSV 作为 G5 空闲性能证据。完整游戏动态漫游、模拟满负载、所有昼夜相位、Windows/macOS 不在这次已验证范围。当前城市场景仍有原布局的密集细节和低模树冠，不能将本轮材质/光照升级表述为已完成整座城市的美术重制。

直接启动最新独立包：

```sh
DS_QUALITY=High npm run unreal:play
```
