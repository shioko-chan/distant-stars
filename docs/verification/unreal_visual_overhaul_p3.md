# 阶段 3：通用材质与原生近景资产

2026-10-05，`unreal`，UE 5.8.3 / Vulkan SM6。资源仍在被 Git 忽略的 `unreal/Content/`，源图在 `asset-sources/`；本阶段未改模拟、存档、DSG1 或 React 面板。

## 已实现

- 通用 Lit/Unlit/Glass 母材质默认单面；72 个原生材质实例按导出 `side` 决定是否双面。移除了法线强度的材质序号判断。
- 离线导出从原始 `bridgeScene.ts` 的语义变量恢复 `wood`、`marble`、`fabric`、`rug` 等身份及 normalScale；值分别为 0.3、0.12、0.55、0.7。没有原始 normalScale 的材质保持 1。
- roughness/metalness 贴图为线性数据，采样 G/B 通道遵循原 glTF。`KB3D_NEC_Glass*` 用金属度 0、粗糙度系数 0.16、法线强度 0.12 的介质玻璃反射；它们是实心楼壳上的建筑玻璃，不是新增的透明体积。
- `M_FacadeLit` 恢复窗格、中央窗梃、层间墙及屋顶区分。近景格宽 2.7 m、高 4.2 m；远景以导数过滤到平均窗格覆盖率，减少亚像素闪烁。
- 立面源几何本身是实心五面楼壳，并非重复覆盖层。保留 opaque early-Z；改 Masked 会在楼壳开洞，Decal 会额外增加绘制，均未采用。
- 使用引擎 Geometry Scripting 给 5 个原生木质/石质家具网格加倒角。先焊接原 BoxGeometry 的分离面，再按面组倒角；每个 12 → 156 三角形，倒角 0.42–0.60 cm。表面 UV 与材质槽保留，资产成为权威来源；常规 prepare 不重建。
- 居所最近四栋楼新增 **552 根实体窗框**：6 cm 竖梃、8 cm 横框/深度，350–500 m 剔除。通过一个带倒角的 Nanite 网格实例化；位置跟随源材质的 2.7×4.2 m 窗格相位，无第二层墙壳。按 `DistantStars.FacadeDetail` Actor 标签防止重复制作。
- 不透明母材质/实例显式具备 Nanite、ISM 编译用途，避免首次显示时缺少排列。低三角形端盖保留普通网格和原始开口，避免简化 LOD 把 18 m 门口封住。
- VSM 默认末级 22 无法覆盖居住环部分远端遮挡体。`r.Shadow.Virtual.Clipmap.LastLevel=24` 消除了纵深机位的白色漏光弧带。关闭雾和只关闭远阴影剔除均不能解决；独立诊断截图保留在 `p2-diagnostic-no-fog`、`p3-diagnostic-culling`、`p3-diagnostic-range24`。

## 截图

| 机位 | 原 web | 阶段 1 | 最终 High |
| --- | --- | --- | --- |
| 家具约 1 m | [web](../../unreal/Saved/Review/web/Review_InteriorClose.png) | [p1](../../unreal/Saved/Review/p1/Review_InteriorClose.png) | [最终](../../unreal/Saved/Review/release-high/Review_InteriorClose.png) |
| 室内全景 | [web](../../unreal/Saved/Review/web/Review_Interior.png) | [p1](../../unreal/Saved/Review/p1/Review_Interior.png) | [最终](../../unreal/Saved/Review/release-high/Review_Interior.png) |
| 居住环纵深 | [web](../../unreal/Saved/Review/web/Review_HabitatDepth.png) | [p1](../../unreal/Saved/Review/p1/Review_HabitatDepth.png) | [最终](../../unreal/Saved/Review/release-high/Review_HabitatDepth.png) |
| 门口 | [web](../../unreal/Saved/Review/web-surfaces-final/Surface_Doorway.png) | — | [最终](../../unreal/Saved/Review/inward-surfaces/Surface_Doorway.png) |

布料纹理、座垫接缝、家具边缘已可读。窗外城市仍然密集，不能把恢复窗格当作整座城市的美术重做。近处四栋楼的 [窗框约 1.4 m 截图](../../unreal/Saved/Review/p3-facade-detail/Review_FacadeFrames.png) 可见实体侧边；其余楼体使用材质窗格，没有为全部实例增加几何。

## 验证与限制

`p3-checks/idempotence.json` 对 676 个资产做 SHA-256：prepare、surfaces、materials 各连续执行两次，均成功且 0 资产变动。家具实际资产清单和三角形数在 `Saved/Review/furniture-authoring.json`。

`p3`、`p3-surfaces` 原始截图与 CSV 完整保留。该轮外部 Python 任务多次占满 GPU，原始平均帧时间 10–66 ms，不能据此判定引擎性能。空闲 GPU 三档采样见阶段 4；最后的全项目检查见阶段 6 文档。

公园/农田近景亮斑最终定位为 Epic 定向 VSM 的精度设置，-0.5 LOD bias 后消失。地面细节还补入原生程序表面的自照明项，解决阴影处近景土壤细节丢失；见阶段 2 最终更新。随后修正 31 个不规则公园/湖泊源网格的反面绕序。修正前的六机位在 `final-high-verified`、`final-epic`；修正后的 High/Medium 在 `release-high`、`release-medium`，表面机位在 `inward-surfaces`。

最终公园/湖泊朝向修复后，全部 685 个资产的 14 次制作命令也保持字节不变，见[阶段 6 检查记录](unreal_visual_overhaul_p6.md)。
