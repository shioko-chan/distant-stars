# 曙光城实体结构增量 · 2026-10-15

本轮以第一轮 v3 为基线，补足端盖真实体量与局部城市主次轮廓。端盖和屋顶实现、独立视觉复核继续由显式指定的 `gpt-6-astra` / `ultra` 工作代理完成。技术栈不变：UE 5.8.3、C++、Vulkan SM6、Lumen、Nanite、原生材质/HLSL，React 19 / TypeScript 5.7 / Vite 6 界面与 Worker 模拟。本轮修改制作脚本、材质及本地场景资产，没有修改运行时 C++ 或界面逻辑。

## 可直接查看的结果

以下文件均来自相同机位、相同场景时间的实际 GPU 捕获。截图为 1920×816、Cinematic / 100%；上下对照 PNG 为 1920×1804，原图以原分辨率嵌入，没有调色或生成修饰。

- [窗边城市：v3 / 第二轮上下对照 PNG](../../unreal/Saved/Review/cinematic-round2-delivery-20261015/01-city-comparison.png)
- [居住筒全景：v3 / 第二轮上下对照 PNG](../../unreal/Saved/Review/cinematic-round2-delivery-20261015/02-habitat-comparison.png)
- [可拖动分界的独立 HTML 对照页](../../unreal/Saved/Review/cinematic-round2-delivery-20261015/index.html)
- [原图路径、相机与 SHA-256](../../unreal/Saved/Review/cinematic-round2-delivery-20261015/evidence.json)

基线原图在 `unreal/Saved/Review/cinematic-wide-v3-20261015/`，最终原图在 `unreal/Saved/Review/cinematic-round2-final-20261015/`，各自保留 `cameras.json`、`run.json`、引擎日志与完成标记。第三个机位 `Cinema_Residence.png` 用于确认室内、家具、地球和视线没有被新结构遮挡。

两张 PNG 已成功上传到 ChatGPT Library，回执保存在交付目录的 `library-files.json`：

| 文件 | 已确认的 library_file_id | 下载 |
| --- | --- | --- |
| 01-city-comparison.png | `libfile_cfed91b662488191bba100bb2aa9b3ad` | [城市对照](https://chatgpt.com/api/library/files/libfile_cfed91b662488191bba100bb2aa9b3ad/download) |
| 02-habitat-comparison.png | `libfile_e877bad3dbb481918f769446b0abc74a` | [端盖对照](https://chatgpt.com/api/library/files/libfile_e877bad3dbb481918f769446b0abc74a/download) |

## 实际改变

**端盖由平面背景变为有厚度的构造。** 两端各增加六根开敞桁架，连接中央港体与外围承重区域；三个半径层级的错层环台形成前后遮挡。轴心港的口沿、暗喉部与后方原环彼此分离，最大深度约 1.5 km。内/中/外层台深度分别为 940 / 660 / 410 m。13 个独立网格资产组成 88 个静态 Actor，实例化后共 41568 个三角形；三种层台变体打破完全一致的轮廓。

几何以实际厘米尺寸烘焙，Actor 保持单位缩放；远端采用真正旋转，避免负缩放导致法线翻转。新增资产启用 Nanite、网格距离场与投影；作为远景布景不启用碰撞。端盖最低结构点位于源坐标 Y=2650.53 m，保留居所附近的开放区域。端盖原有材质、空气体积、光源和外壳保持 v3 状态。

**七组屋顶形成局部主次轮廓。** 每组从既有屋顶实例读取并验证真实变换，保留原楼体、屋顶和 HISM。主建筑为约 198.55 m 的三段退台，次建筑为约 123.85 m 的不等高双翼；另外五组是较低的横向廊楼、服务楼和冷却机房。高度均指新增屋顶部分，而不是原楼总高。83 个实体模块合并为七个可编辑静态网格 Actor，加入真实竖肋、机械层、檐口与 12 cm 倒角。它们提供中景尺度参照，窗格仍采用米制采样，不靠增加光源强化轮廓。

**按实拍修正两次。** 第一版 67 / 50 m 左右的冠部被原有针塔淹没，因此只提高两组主副建筑，其他五组几何保持不变。端盖第一版灰面层次不足，第二版只调整新增面材的辐射亮度与色值，保留暗桁架和原窗口亮度；没有增加雾密度或遮盖原城市。表面补偿是艺术化自发光底值，不是物理照明求解。最终实拍能读到桁架空隙、层台侧面与港口厚度，同时保留城市、窗框和室内构图。

## 工作区保护与复现

开工前检查了活动任务，没有其他任务同时修改本项目。本轮恢复点位于 `unreal/Saved/Review/cinematic-round2-v3-baseline-20261015/`：包含 282 个源码文件的 `source.tar.gz`、原有 Git 状态和差异、`Content/Maps`、`Materials`、`Residence` 完整副本以及 v3 截图。没有切换分支、提交、推送或购买资产。

本轮新增资产只位于 `/Game/Cinematic/Structures` 与 `/Game/Cinematic/Skyline`，Residence 地图引用它们。按项目既有惯例，二进制资产和 `Saved/Review` 不进入 Git。需要恢复 v3 时，可从上述恢复点恢复本轮改动的源码与 Residence 地图；新资产没有引用后可保留，避免直接覆盖后来产生的编辑。

```sh
npm run unreal:architecture
DS_QUALITY=Cinematic npm run unreal:review -- a-new-review scripts/unreal/review-cinematic-cameras.json
DS_QUALITY=Cinematic npm run unreal:run
```

默认制作命令保留已有结构和手动艺术调整。`DS_CINEMATIC_REBUILD=1 npm run unreal:architecture` 明确重新应用本轮方案，会覆盖本轮专用资产与 Actor 的后续编辑；`DS_ARCHITECTURE_PART=structures` 或 `skyline` 可以限定重建部分。脚本在替换前检查资产归属和标签，不删除原城市实例。首次创建 Residence 时会应用这两套结构。

对照文件通过 `scripts/unreal/compose-cinematic-comparison.py` 生成；脚本核对镜头、时间、分辨率、画质和完成标记。SVG 直接嵌入原 PNG，使用 `rsvg-convert` 导出上下对照 PNG。HTML 内嵌图片，可以离线打开。

## 验证记录

工程证据集中于 `unreal/Saved/Review/cinematic-round2-engineering-20261015/`。

- `npm test`：16 文件、108 用例通过。
- `npm run build`：64 modules 构建通过，仅既有 chunk 大小提示。
- 三个最终 GPU 机位完成，已逐张查看；两位工作代理分别独立复核端盖与屋顶效果。
- `final-scene-audit.json`：原有 448 个非评审 Actor 的记录保持一致；包括变换、标签、静态网格组件引用/变换/材质以及实例数量。原 `Content/Residence` 和 `Content/Materials` 的全部 524 个 `.uasset` SHA-256 与 v3 一致。新增 Actor 为 95 个。审计不声称覆盖未记录的所有组件属性或逐实例变换。
- 端盖纯 Python 校验通过：闭合边、正体积、绕序/法线、非退化面、圆筒边界与居所留空。屋顶验证全部支撑接触、边缘留白、有限正尺寸及最大 0.4 m 实际檐口出挑。
- Python 语法、Node 语法和 `git diff --check` 通过。
- `npm run unreal:test`：2026-10-15 06:02:55 UTC 新报告为 3 项通过、0 warnings、0 failures，进程退出码 0；报告已复制到本轮工程目录。
- 默认重复 `npm run unreal:architecture`：29 个新增资产及 Residence 地图共 30 个 SHA-256 全部不变。

真实客户端以独立 `-UserDir` 运行。最终正常过场从 `approaching` 到 `entered-console` 为 5.297 秒，之后 239.5 ms 收到银河 `scene-ready`；跳过与减少动态效果后的加载分别为 146.5 / 132.4 ms。减少动态效果偏好下没有动画阶段事件，直接进入控制台。已实际切换银河、太阳系、地球并返回居所；从居所再进入时保留上次选择的星球视图。最终截图、原生事件和通过摘要保存在 `unreal/Saved/Review/cinematic-round2-interaction-final-20261015/`，已逐张检查过场和返回画面。

诊断过程保存在 `cinematic-round2-interaction-20261015/`。脚本曾错误等待“跳过后必回银河”，以及错误要求减少动态效果路径仍有 approaching 事件；两者为测试假设错误，原日志保留，最终脚本按实际既有行为完整通过。

运行还发现新增网格距离场异步构建尚未完成时切走，会在回收阶段等待约 40 秒，且被取消的结果未写入缓存，下次再进入又构建。UE 5.8 的 `DistanceFieldAtlas.cpp` 中，正常 Finalize 路径写入 DDC；回收取消路径只等待任务结束后删除任务。为此新增 `warmup-cinematic-assets.py`，在制作末尾持有本轮 20 个网格引用，调用公开的 `Editor.AsyncAssetCompilationFinishAll` 并正常退出。实测编译屏障耗时 19.574 秒，不保存资产，全部网格文件 SHA-256 不变。

预热后的新进程三机位与真实客户端多次进出居所都没有再记录距离场重建或重现原约 40 秒等待。最终评审正常退出约 0.61 秒，实际界面回归脚本退出码为 0。DDC 的逐项命中/写入不在默认日志中，因此结论基于新进程及连续切换的实际行为。清空 DDC 或换机器后，运行 `node scripts/unreal/tool.mjs architecture-warmup` 重新预热。没有降低几何复杂度、关闭距离场或修改旧画质参数。

两轮动态客户端均未出现 Fatal、断言或 device-lost；结束时仅向本任务明确标记的隔离客户端发送 TERM，引擎记录正常资源清理和日志关闭。此人工结束使启动包装器返回 1，不当作自动退出码 0 的测试报告。独立源码差异与最终资产清单保存在工程目录，只相对于本轮 v3 恢复点计算。

## 剩余边界

本轮改善了真实构造与局部主次关系，尚非完整电影成片。原城市左半部的细针塔与密集亮窗仍高度重复；新增建筑阴面偏暗。20 km 左右距离的端盖仍偏冷灰，环台有明显的工程重复节律，原端盖背景没有变成逐栋可近看的城市。新增几何没有可通行内部空间，也没有碰撞。

返回居所初期的一张抓帧曾出现 SkyDome 覆盖调试提示与曝光过渡；随后稳定状态复拍中提示消失。两张图均保留，未掩盖或修改；本轮没有调整既有天空初始化流程。

没有以帧率、移动端或低配兼容作为目标，没有重打独立发布包。第一轮遗留的自由行走后出发连续性尚未通过真实手动输入实证；此次保持该项为未验证，不把界面驱动的过场测试等同于完整键鼠试玩。已有配乐文件缺失也未在本轮处理。
