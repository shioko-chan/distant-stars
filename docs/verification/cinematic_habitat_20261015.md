# 曙光城电影画面增量 · 2026-10-15

本轮继续 `unreal` 分支现有 P0–P6 工作，重点是居住筒的空间尺度、光照层级和入场连续性。视觉实现与独立工程核验使用工具显式指定的 `gpt-6-astra` / `ultra` 工作代理。技术栈为 Unreal Engine 5.8.3、C++、Vulkan SM6、Lumen、原生材质/HLSL；React 19 / TypeScript 5.7 / Vite 6 负责界面，Worker 保持权威模拟。

## 工作区保护

开始时 HEAD 为 `883bf1f`，有大量未提交的原生场景与视觉制作改动。没有切换分支、重置、提交或推送。检查了项目及上级目录的 AGENTS.md，未发现文件；任务列表中同目录的活动任务为本次任务。

修改前源码、状态、完整差异保存在 `unreal/Saved/Review/cinematic-20261015-source-baseline/`；源码打包为 `source.tar.gz`，避免测试工具收集副本。原 `Content/Maps`、`Materials`、`Residence` 备份在其 `assets/` 中。截图、日志、备份和 `.uasset` 按项目惯例不进入 Git；本轮没有下载或购买资产。

## 画面实现

- **有限空间的空气透视**：解析计算相机至可见表面这条线段在居住筒内部的长度。采用实际外壳内边界：源坐标 Y 向上，圆心 Y=15000 m、半径 15280 m、轴向 Z=-3.5…23996.5 m。初始房间朝地球的视线在体积外，不会被全屏染蓝。默认消光系数为 0.055/km，3/10/24 km 透射率约为 0.848/0.577/0.267。散射亮度采用艺术值 `(0.8, 1.15, 1.45)`，在 BeforeDOF 的场景线性空间合成，遵循 UE 标准 pre-exposure 转换。
- **端盖与城区层级**：端盖增加 620–1650 m 级的城区明暗与冷暖组织，保留同心层台和径向结构；原来的纯白轴心圆盘改为暗核与分节服务光环。微窗改为米制平面采样，消除极坐标导数带来的亮扇形。远处小块提前平均，宏观城区优先，避免背景变成亮马赛克。
- **立面照明**：在原有自发光结果上添加楼层组团、建筑间亮度差和克制的冷暖变化，保留原几何、纹理和窗口细节。没有增加建筑或粒子数量。
- **实际入场镜头**：点击开始时，镜头从玩家当前相机位置和朝向出发，在前 2.4 秒平滑汇入原作者路径；之后的落座、猫咪与 5.3 秒淡出时序保留。空曲线安全跳过采样。
- **画质与制作入口**：新增 `unreal:cinematic`、Cinematic scalability level 4 / 100% 分辨率预设、三组 1920×816 宽银幕评审机位。原六机位仍保留。制作脚本按元数据幂等升级，保留已存在的艺术参数和实例覆盖；之后重跑 lighting 不会恢复旧中心雾球而叠加两层雾。

## 实拍迭代

修改前重新采集了六个原机位和三个宽银幕机位。标准对照使用 Epic / 100%，宽银幕对照使用 Cinematic / 100%；相机位置、FOV、场景时间均一致。宽银幕基线 JSON 的 screenPercentage 原写 67，但 `DS_QUALITY=Cinematic` 实际覆盖为 100，机位元数据记录了实际值。后续配置已直接写为 100。

第一轮建立纵深，但轴向画面空气偏亮，并暴露端盖扇形 LOD 亮度跳变。第二轮降低散射亮度并修正采样坐标；第三轮进一步压低中距离小块反差，减少端盖马赛克感。这些判断来自真实 GPU 截图，不是材质节点数量或代码测试。

| 机位 | 修改前 | 第三轮 |
| --- | --- | --- |
| 窗边城市 | [原图](../../unreal/Saved/Review/cinematic-wide-before-20261015/Cinema_City.png) | [结果](../../unreal/Saved/Review/cinematic-wide-v3-20261015/Cinema_City.png) |
| 居住筒全景 | [原图](../../unreal/Saved/Review/cinematic-wide-before-20261015/Cinema_Habitat.png) | [结果](../../unreal/Saved/Review/cinematic-wide-v3-20261015/Cinema_Habitat.png) |
| 房间与地球边缘 | [原图](../../unreal/Saved/Review/cinematic-wide-before-20261015/Cinema_Residence.png) | [结果](../../unreal/Saved/Review/cinematic-wide-v3-20261015/Cinema_Residence.png) |
| 标准窗边机位 | [原图](../../unreal/Saved/Review/cinematic-before-20261015/Review_Window.png) | [结果](../../unreal/Saved/Review/cinematic-v3-20261015/Review_Window.png) |
| 标准轴向机位 | [原图](../../unreal/Saved/Review/cinematic-before-20261015/Review_HabitatDepth.png) | [结果](../../unreal/Saved/Review/cinematic-v3-20261015/Review_HabitatDepth.png) |

原始 `run.json`、机位 JSON、engine.log、PNG 和 CSV 均随各目录保存。CSV 只是采集流程的附带记录；本轮不以帧率作为验收目标，也不据此宣称性能达标。

## 运行问题与验证

真实动态启动触发了 UE inline GPU morph 双缓冲当前槽未初始化的断言，静态评审冻结猫咪动画，因此此前没有暴露。项目级修复启用 Compute Skin Cache，并在猫咪组件初始化后对所有 LOD 显式启用；保留骨骼和 morph 动画，不修改引擎、不启用硬件光追。日志只能证明断言发生时的缓冲状态，未证明引擎内部造成它的完整提交时序。

修复后的 Cinematic / 100% 客户端于 05:23:48–05:31:46 UTC 运行并正常退出，无 fatal、assertion 或 device-lost 日志。已观察猫咪持续行走、正常出发的推进/落座/陪伴、进入银河、太阳系、地球和返回居所。正常过场从 approaching 到 entered-console 的事件间隔为 5.286 秒；跳过按钮提前完成，系统 `prefers-reduced-motion: reduce` 偏好经真实界面传递后约 13 ms 发出完成事件。测试使用隔离存档，配乐缺失提示保留。

动态证据保存在 `unreal/Saved/Review/cinematic-interaction-20261015/`：

- [出发起点](../../unreal/Saved/Review/cinematic-interaction-20261015/depart-start.png)、[接近书桌](../../unreal/Saved/Review/cinematic-interaction-20261015/depart-approach.png)、[落座与猫咪](../../unreal/Saved/Review/cinematic-interaction-20261015/depart-seated.png)。
- `events-normal.json`、`events-skip.json`、`events-reduced-motion.json` 保存实际原生事件；最后一份因诊断监听器重复注册有重复行，不代表应用重复执行，按动作与时间去重判断。
- X11 自动键鼠注入未触发自由移动或 Esc 释放，因此**尚未实证自由行走后出发的视觉连续性**。独立核查未发现确定的轴映射或 possession 缺陷；不能把工具注入失败当作功能失效，也不宣称该部分已通过手动试玩。

测试入口新增独立 `vitest.config.ts`，只收集当前 `src/**/*.test.{ts,tsx}`，避免 `Saved/Review` 历史源码快照误入测试。修复前旧 WebStrategyHarness 因缺少自身 manifest 失败，原日志保留，没有补造资产。

- `npm test`：16 文件 / 108 用例通过。
- `npm run build`：通过，64 modules，仅既有的大 chunk 提示。
- `npm run unreal:build`：通过，含入场镜头与 Skin Cache 修改。
- `npm run unreal:test`：串行运行 3 项通过，报告时间为 2026-10-15 05:23:12 UTC；未沿用此前历史报告。一次与客户端并行的诊断出现 Vulkan device lost，未计为有效测试。
- `npm run unreal:verify-assets`：验证 410 meshes、276003 instances、72 materials 和全部交通路径；这是既有迁移资产校验器的覆盖范围。
- `python scripts/unreal/verify-cinematic-atmosphere.py`：8 个双向边界用例与 10000 组端点反转检查通过。这是解析公式的参考核验，不替代 GPU 材质和图像检查。
- `npm run unreal:cinematic` 再次执行报告 `unchanged`，端盖、立面、空气材质、空气实例及 Residence 地图五个文件 SHA-256 均不变。
- `git diff --check`：通过。本轮独立源码差异保存在工程日志目录的 `session-source.patch`，相对于开工时的工作区快照，不把用户此前未提交修改算作本轮新增。

工程日志位于 `unreal/Saved/Review/cinematic-engineering-20261015/`。真实客户端使用独立 `-UserDir`，隔离存档和浏览器缓存。

## 复现与边界

```sh
npm run build
npm run unreal:build
npm run unreal:cinematic
DS_QUALITY=Cinematic npm run unreal:run
DS_QUALITY=Cinematic npm run unreal:review -- a-new-label scripts/unreal/review-cinematic-cameras.json
```

空气是有边界的均匀介质艺术近似，不是流体、完整多重散射或体积天气；AfterDOF 透明物没有单独的雾深度积分，当前只支持透视镜头。端盖仍为材质表达的远景城市，近距离并非完整建筑几何。平滑入场没有新增绕开家具的镜头路径规划。没有重新打独立发布包，未验证 Windows/macOS；旧包需要重新构建。当前本地 `public/audio/` 缺少 README 所述 MP3 成品，配乐不在本轮验收范围内。

这是一轮已落地的空间与材质层次提升，尚不是电影级成片：建筑轮廓仍有明显重复，远景端盖缺少真实体量，中景需要更明确的视觉焦点和生活尺度参照，镜头叙事仍沿用现有入场。下一轮应优先补这些结构性差距，再评估局部体积光与天气，而非继续加密窗口或粒子。
