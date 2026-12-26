# 城市织理验证 · 2026-10-23

执行依据：[任务书](../architecture/habitat_daylight_city_fabric.md)。日光与城市织理实现已完成：最终六机位 D1–D4 实拍达标，D5 几何可见性估算为 0.0466%（方法限制见下文）；原生逐字段审计及两次默认作者命令的 934 份资产哈希验证通过。Minerva 已校验并接入 12 个模块。**2026-12-01 UTC，六机位原样和优化后均通过 D6。最终平均 18.837 ms，最慢 22.986 ms。** 十月画面目录为 `unreal/Saved/Review/fabric-b3-20261023/`，以下保留诊断和未通过迭代的证据。

## 恢复与边界

恢复点沿用 `unreal/Saved/Review/daylight-recovery-20261023/`，包含修改前源码、785 份内容文件及上一轮实例恢复记录。未重新导入 Residence，不改变存档、控制协议、DSG1 或模拟。

现有城市源身份记录为 `unreal/Saved/Urbanism/source.json`：全环 62060 栋元数据，局部 2755 栋具备 29198 个原始部件绑定。既有街区移除集合在 `Content/SceneData/cinematic-urbanism-plan.json`，不能仅凭源 JSON 把已折叠实例当作可见建筑。

CPU 初查：排除既有街区移除集合后，距离居所原点 8 km 内有 7546 栋原始建筑候选，其中 1581 栋高宽比大于 6；具备原生部件绑定的局部集合为 1702 栋，其中 655 栋大于 6，8 栋属于既有保护集合。这些是范围候选统计，尚未做视锥/遮挡剔除，**不作为 D5 可见细针占比**。

任务书提到的 `scripts/unreal/cityMassing.ts` 实际不存在；既有源身份重建依赖 `src/presentation/cityMassing.ts` 的固定哈希。不能修改它再把旧场景与新生成结果混作同一基线。六类新体量将在原生 Python 作者工具中定义，沿用已有街区范围。

## B0 素材准备

已从官方公开端点下载 ambientCG Facade001–020 的 26 个现存变体，以及 Poly Haven 的 `rectangular_facade_tiles`、`concrete_tile_facade`。来源许可分别为 [ambientCG CC0](https://docs.ambientcg.com/license/) 和 [Poly Haven CC0](https://polyhaven.com/license)，下载文件、实际字节数及 SHA-256 记在各素材目录的 `manifest.json`，目录有 `README.md`。

落地路径：`asset-sources/city/facades/ambientcg/<ID>/` 和 `asset-sources/city/facades/polyhaven/<ID>/`。P1 模型按任务书目录获取。完整批次日志为 `daylight-recovery-20261023/assets-fetch.log`；草丛模型第一次 API 请求遇到网络错误，单独补试记录在 `assets-grass-retry.log`。39 项素材均已通过实际文件字节数与 SHA-256 校验；重复 fetch 全部输出 kept，清单哈希不变。`assets-idempotency.json` 记录首批 38 项，`assets-repeat-retry.json` 补齐草丛和一次 API 暂时失败的立面。合计约 6.35 GB（含 ambientCG 压缩包与解包文件），此统计仅包括 CC0 素材，Minerva 单独登记于下文。

下载器新增 Poly Haven 贴图类型；已有文件现在核对发布者 MD5 或已有清单 SHA-256；ambientCG 解包后的单个贴图也进入清单；拒绝空文件、缺失哈希与空清单。4 项离线回归检查通过，覆盖同尺寸损坏、解包文件损坏、重复清单一致性和压缩包越界路径。

用户已于 2026-10-23 提供 Minerva ZIP，实际 3,922,912,038 字节，SHA-256 `d7f89b1c3c41c86c9eb147d9d87338e91b4f8d35b781d87007397e1c01936ea9`。`register-minerva.py` 校验全部 ZIP CRC，解包到独立 `original/`，登记 1458 项文件（含归档的公开产品与许可页面），`source-assets.py verify` 全部通过；重复登记输出 kept，manifest SHA 不变（`minerva-idempotency.json`）。包内空白 INI 是示例项目默认配置，逐项列入排除清单，不作为运行时资产；没有空模型或贴图。包元数据版本 6.1.0，Unreal 关联 5.2；文件名的 6.x 不是引擎版本。许可为 [KitBash3D 自有许可](https://kitbash3d.com/pages/licenses)，[产品页](https://kitbash3d.com/products/mission-to-minerva) 确认价格为 $0。未代登录；用户账号领取凭据与准确下载时间未提供，文档没有虚构。已知零字节的 MetalPlates006 NormalGL 没有引入本轮材料。

## D4 固定统计区域

在改造前固定 Habitat 远景 ROI `[40,40,520,260]`。画面为 1920×816，ROI 排除端盖，覆盖筒壁城区和一条保留的绿地/交通廊带。

| 参考 | 平均灰度 | 拉普拉斯方差 |
| --- | ---: | ---: |
| 原始基线 `daylight-before-20261023` | 85.26 | 855.1 |
| 日光第二轮 `daylight-a2-38-20261023` | 39.30 | 6183.0 |

验收要求对原始基线下降至少 50%，也将报告相对日光参考的变化以及 Habitat 全图统计。低频城区结构须另行核对，不能只靠把整片画面压暗来通过方差指标。

## 阶段 B 启动时清单（历史）

- B1 远景折叠、远壳与原子恢复记录（已完成，见后文）。
- B2 六类体量与 D5 可见天际线统计（已完成几何估计与原生人工核对，限制见后文）。
- B3 按类型窗格和实例装饰色约束（已完成）。
- B5 逐组件、实例数量/索引/custom data 审计和连续运行哈希一致性（已通过，见最终工程验证）。
- B4 是可选项，先以 D1–D5 达标为目标。
- D6 按用户要求留待 GPU 空闲时测量；共享 GPU 的样本保留但不用于性能验收。

## B1 / B2 初次原生应用

全环源身份重建保存于 `Saved/Urbanism/fabric-source.json`，62060 栋元数据、236374 个原始建筑部件和 2572 组连廊。它与历史 `source.json` 分开，仍核对冻结的三份源 SHA。

`fabric-plan.json` 按整栋建筑的地面锚点距居所 8 km 划分，避免在半栋楼中间裁切；覆盖 53537 栋远景元数据。保留保护集合，近景 2309 栋按 180 m / 5.5 高宽比上限缩短；与其相连的 1698 组连廊及灯条一同折叠。范围候选中细针从 1569 降至 2，但尚不是经过遮挡检查的 D5 结果。

第一次预检在远端广告片的四元数→欧拉角→四元数转换中发现 0.04° 级误差，写入前停止，资产未变。修复为直接赋值原始四元数，保留严格容差；第三次原生运行成功，无 Error/ensure。共更新 201900 个既有实例槽，数量与 custom data SHA 不变；添加 16 块远景蒙版壳，总计 98304 三角形。原生前置审计记录 580 个非评审 Actor、281406 实例。

远壳采样同一张全环道路图，另有 2048×1024 非重复土地用途蒙版；公园、湖泊和农田处镂空，原土地、水面、轨道均保留。遮罩网格无投影，窗口只使用面积平均光能，不再逐窗采样。实际 D4 尚待截图，不以启用远壳代替验收。

六类新街区已应用于原 156 个街区 footprint：街墙 23、板楼 26、退台塔楼 26、院落 23、台地 29、地标拱构 29。Zipf 指数 1.6，实际最高 163.94 m，单个实体高宽比最高 4.82；20 份原有网格和 Actor 就地更新，没有删除重建 Actor。几何检查确认 69108 三角形、闭合实体与正体积。

窗宽按类型取 1.8–4.2 m，层高 3.6–4.8 m；灯光按四窗公寓、三层楼组相关变化，移除了独立逐窗随机。新街区使用黑体色温 2700–4200 K。旧立面的米制采样改为实际世界位置，避免保持 custom data 不变时缩短楼体会把层高一起压扁；旧窗光也用亮度归一的黑体颜色，入住率仅改变强度。

旧材质中的自定义实例 RGB 在图中限制：结构和窗光不使用它，装饰/招牌上限 1.6。存储的六个 custom floats 原样保留；任务书“删掉 HDR 值”按材质输入执行，以同时满足原始数据哈希不变的硬性要求。

`fabric-massing-1.log` 的作者工具与材质修改无 Error；36 份网格的编译屏障完成，warmup 没有修改资产文件。实拍与最终逐字段审计仍在进行。

第一轮城市实拍 `fabric-b1-20261023`：Habitat 固定 ROI 方差 707.0，较原基线 855.1 下降 17.32%，**尚未达到 D4 的 50%**。全图 1097.6，远景城区、湖泊和绿地的位置保留，但代理壳过于像空地，轨道亚像素亮边仍有明显噪点。UrbanMid 高光 0.46%、StreetJunction 0.13%，D2 也需后续复核。

据此第二轮改为真实建筑 footprint 面积的 128×64 邻里密度，写入土地用途图 alpha；屋顶保留普通受光和大型结构阴影，未解析的四向立面用相同 78000 lux 导光方向的面积平均项近似。轨道只替换组件材料，在距居所 8–12 km 之间淡出亚像素反射和灯条，轨道实例、位置、索引与轮廓均未删除。该近似及其效果仍需以复拍确认。

## Minerva 运行时接入

在已校验原始包中选择两个家庭住宅模块和一个社区中心模块；`stage-minerva.py` 根据包内 `/Game/…` 引用递归取得 115 个依赖包（约 1176 MB），逐项核对登记 SHA 后写入独立 `Content/kb3d_missiontominerva/`。没有导入示例地图。运行时副本与原件分离，纹理最大尺寸设为 2048，三个派生静态网格开启 Nanite；实际在现有院落/台地中放置 12 个适合尺寸的住宅模块，统一缩放 1，剔除距离 1800 m，未扩大街区范围。社区模块已备妥但本轮没有找到需要它的合适落位，未强行塞入。

首次运行遇到命令行模式没有 StaticMeshEditorSubsystem 的问题，在改用 StaticMesh 的公开查询 API 后通过；失败日志保留在 `minerva-native-1.log`，成功日志为 `minerva-native-2.log`。三个网格的包围盒与运行时派生信息见 `Saved/Review/minerva.json`。阶段日志独立保存，不把重试后的成功覆盖到第一次失败上。

## D5 几何可见性核对

`export-fabric-visibility.py` 从任务前恢复点和当前作者代码分别生成相同 156 个街区的实体；`measure-city-silhouette.mjs` 在 1920×816、固定六机位下，对原始场景不透明三角形与街区实体做透视深度光栅化。可见面积至少 8 像素才计入，按完整建筑身份去重，细针定义为高度 / min(宽,深) > 6。受保护 Neo 建筑使用实际模型包围盒与统一缩放，不能使用占位模板尺寸。

这是**几何可见性估计**，不是原生渲染器的材质 ID 分割：透明表面不遮挡，未模拟 alpha、额外 cinematic 景观/端盖/地标/Minerva、材质剔除与 Nanite。计数需与原生截图交叉核对。原始部件与街区的遮挡已计算；改变受光和曝光不影响计数。源文件 SHA、逐建筑可见面积和红色细针标记图均在 `Saved/Review/fabric-visibility-final/`。

| 机位 | 原可见 / 细针 | 改后可见 / 细针 | 改后比例 |
| --- | ---: | ---: | ---: |
| ParkNear | 3134 / 320 | 1236 / 0 | 0% |
| UrbanMid | 9112 / 888 | 3045 / 0 | 0% |
| City | 5262 / 654 | 1754 / 2 | 0.114% |
| Habitat | 12291 / 366 | 0 / 0 | 不适用：远景转为连续代理壳 |
| StreetJunction | 1718 / 230 | 139 / 0 | 0% |
| Backlight | 4224 / 443 | 1705 / 0 | 0% |
| 六机位去重 | 22955 / 1901 | 4288 / 2 | 0.0466%（原 8.281%） |

面积阈值 1、32、128 像素的敏感性结果也保存于报告。改后最严格的 City 128 像素口径为 0.377%，仍小于 5%；其余机位为零。透视深度、画序无关遮挡、相机后方剔除和近裁面跨越四项自检通过。新六类体量最高 163.94 m，单体最大高宽比 4.82；新增 Minerva 模块也不属于细针。最终原生图仍需逐张核对。

D5 初步导出的新街区使用最细实体的比例，旧街区使用整栋 footprint，口径不完全相同。最终版统一按两版真实作者代码的完整实体包络计算建筑高宽比，单个实体最大比例单列；重新导出和光栅化后所有可见计数与细针计数不变。初步结果保留在 `fabric-visibility-1/`，最终报告使用 schema 2。

## B 阶段画面接受版本

最终六机位为 `Saved/Review/fabric-b3-20261023/`，1920×816、Cinematic、100%、时间 0、预热 300 帧、采样 60 帧。`complete.txt` 完整，`validation.json` 为 valid=true，无 Error/ensure/材质编译失败。验收数字统一由 `measure-daylight-acceptance.py` 写入 `acceptance.json`；相机、ROI 和历史灰阶算法保持不变。

| 机位 | 平均灰度 | >0.8 高光 | 中间调 | 暗部 | D2 |
| --- | ---: | ---: | ---: | ---: | --- |
| Cinema_ParkNear | 115.27 | 0.93% | 45.45% | 11.13% | 通过 |
| Cinema_UrbanMid | 110.60 | 0.95% | 46.58% | 12.38% | 通过 |
| Cinema_City | 100.17 | 2.17% | 39.35% | 21.29% | 通过 |
| Cinema_Habitat | 105.66 | 1.31% | 66.20% | 6.72% | 通过 |
| Cinema_StreetJunction | 104.20 | 1.48% | 41.92% | 14.57% | 通过 |
| Cinema_Backlight | 105.02 | 4.69% | 46.84% | 20.57% | 通过 |

D1：继续使用同一受保护楼体的两块固定 ROI，显示灰阶比 172.51:1。背光面接近黑，不能当作物理照度比。D3：同一端盖宽矩形内 >0.95 像素为 0.0135%，太阳光盘在画内，端盖保持最亮的视觉焦点。

D4：固定远景 ROI 的拉普拉斯方差由 855.1 降至 224.7，下降 73.72%；Habitat 全图方差为 855.1，全图与 ROI 分开报告。32 像素分块均值标准差从 3.277 增至 22.684，远景平均灰度从 85.26 增至 96.37，并非靠压暗或抹平整片城区通过。

逐张人工核对：近景能区分街墙、板楼、院落、退台、台地与拱构；City 的窗框和城市受同一导光照明；ParkNear 保留湖面与树林，UrbanMid 保留道路、湖岸和体量层次。远壁不再是逐窗白点，保留公里尺度明暗块、绿地和交通廊带。其外观仍是低频代理材质，不表示远景具有真实楼体轮廓。

第二轮 `fabric-b2-20261023` 的 D4 为 440.0（下降 48.54%），街道高光为 0.17%，作为未通过候选保留。第三轮将地标拱构改为浅色陶瓷覆层（线性反射色 .68/.68/.61），没有提高窗光或全局曝光；远景轨道使用与城市代理相同的平均受光近似，减少亚像素黑线。

十月验收时，B4 街道生活细节和可选体积光轴均未启用；D6 当时按用户指示延期，在 GPU 空闲后沿用同一六机位再采样。共享 GPU 样本只作执行记录，不宣称满足 33 ms。

## 原生逐字段审计

最终只读快照为 `daylight-recovery-20261023/fabric-final-audit-4.json`，校验结论为 `fabric-audit-validation.json`。580 个原非评审 Actor 全部保留，新增 16 个远壳和 12 个 Minerva，共 608 个；421 个原实例组件总计 281406 实例，1656018 个原 custom floats 的完整 SHA 均一致。

275978 个仍引用原始网格的实例，按导入器原有静态 HISM / 移动 ISM 的独立索引顺序逐槽核对源变换及本轮目标变换，差异为零；另 25 个上一轮已替换为景观网格的源槽，按任务前原生快照核对全部组件字段与实例哈希，完全一致。空间容差保持 1.2 cm、四元数绝对点积 >0.9999999、scale 容差 max(1e-9, 2e-6×预期值)。最初审计误把交通分组和既有景观替换当作源网格，失败日志 1–3 保留；修正核对方法，没有修改场景、放宽容差或跳过这些实例。

526 个原 Actor 的全部记录字段完全相同；其余变化只包括计划中的 28 类城市 HISM 变换、6 个轨道/移动交通组件的材质覆写，以及 20 个既有街区 Actor 的材质槽和其中 10 个网格的局部原点调整。其余 Actor/组件身份、位置、渲染标志、光照通道和原资产引用未发生未授权差异。

与 A 阶段接受资产比较，786 个既有文件中 37 个按计划变化，新增 148 个文件；原 Residence 网格、SceneData、既有 Skyline/Structures/Landscape 资产的文件哈希不变。变化清单为城市父材质、装饰 MI、既有街区自产网格/材质/道路图、Residence 关卡；新增项来自六类立面、远壳、轨道材质和 Minerva 依赖/派生资产。

源码恢复点的 304 个原文件无缺失，本轮仅修改其中 16 个光照/城市工具、着色器、原生日光实现与文档文件；React、模拟、协议源文件、package.json 和 package-lock.json 均与任务前 SHA 相同。逐项清单为 `daylight-recovery-20261023/final-source-preservation.json`。

补充严格暗部阈值：历史指标仍保留灰阶 0–23；另按任务书严格 `<0.09×255`（0–22）重算，六机位也全部通过。严格暗部比例依次为 ParkNear 10.89%、UrbanMid 12.01%、City 20.91%、Habitat 6.43%、StreetJunction 14.35%、Backlight 20.38%。`acceptance.json` 同时记录两种口径，没有重写原始基线定义。

## 最终工程验证

- 两次直接执行 `node scripts/unreal/tool.mjs urbanism`，退出码均为 0，无 Error/ensure；各工具报告 unchanged，90 个城市/景观/远壳/Minerva 网格的编译屏障完成。
- `Maps`、`Materials`、`Residence`、`Cinematic`、`SceneData`、`kb3d_missiontominerva` 共 934 份资产，在第一次、第二次运行以及原生回归测试后 SHA-256 全部相同。证据：`fabric-idempotency-{before,1,2}.json`、`final-content.json` 与 `final-verification.json`。
- CPU `city_fabric_layout.py` 连续两次执行，计划和蒙版的 SHA 与 mtime 均不变，见 `fabric-cpu-idempotency.json`。Minerva staging 再执行输出 kept，115 个包未重新覆盖；原始注册器、下载器的重复运行记录见 B0。
- `npm test`：16 文件 / 108 测试通过；`npm run build` 成功，仅有既有大 chunk 提示。
- `npm run unreal:build` 成功；`npm run unreal:test` 四项全通过（CookedTextures、Coordinates、HabitatDaylight、MovingInstances），真实 RHI，无 Error/ensure。
- `npm run unreal:verify-assets`：410 meshes / 276003 source instances / 72 materials 与全部交通路径通过。
- 40 份本轮来源清单及其 README 齐全，所有字节数与 SHA-256 校验通过；素材下载器 4 项离线回归、自定义深度光栅 4 项数学自检通过。Python 语法、Node 语法与 `git diff --check` 无错误。

日志与哈希统一位于 `Saved/Review/daylight-recovery-20261023/`。没有提交、推送、切换分支，未停止用户的 GPU 计算任务。截至 10 月 23 日，唯一延期的必需验收为 D6；GPU 空闲时复用同一 `review-daylight-cameras.json`、Cinematic、1920×816、100% 和采样窗口重测，不与共享资源样本混算。

## D6 空闲 GPU 复测（2026-12-01 UTC）

十月接受的场景原样通过 D6。RTX 2080 Ti 上，六机位各 60 帧的 GPU 平均为 19.112–25.427 ms，360 帧总平均 21.612 ms。最慢机位 ParkNear 距 33 ms 上限还有 7.573 ms。采样使用原六机位、Cinematic、1920×816、100%、300 帧预热，排除了十月共享 GPU 样本。934 份场景资产在本次采样前后与十月最终清单逐项一致。[逐机位数据与监控条件](unreal_habitat_daylight.md#d6-空闲-gpu-复测2026-12-01-utc) · [原始 CSV 与截图](../../unreal/Saved/Review/fabric-d6-20261201/)

随后在解析空气模式下关闭了闲置的居住筒体积雾网格。优化后的正式采样继续采用原配置，清除了控制台诊断覆盖。六机位平均 **18.837 ms**，最慢 ParkNear **22.986 ms**（P95 23.171 ms），StreetJunction **19.995 ms**。最终宽银幕样本距 25 ms 的最小余量为 2.014 ms。本轮优先完成此项经实测的优化，B4 街道生活细节留待独立预算和画面对照。[正式采样](../../unreal/Saved/Review/fabric-d6-final-20261201/d6.json) · [画面对照](../../unreal/Saved/Review/d6-recovery-20261201/visual-check.png)

关卡重新保存后的城市审计 JSON 与十月最终审计逐字节一致，覆盖 608 个非评审 Actor、281406 个实例以及源槽位和自定义数据检查。因此沿用 D5 的既有几何可见性估算 0.0466%。最终 D4 固定区域方差为 209.6，较原基线下降 75.49%。原样与优化后分别归档。[城市审计](../../unreal/Saved/Review/d6-recovery-20261201/fabric-audit-validation.json) · [最终画面指标](../../unreal/Saved/Review/fabric-d6-final-20261201/acceptance.json)
