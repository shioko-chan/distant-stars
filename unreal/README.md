# Unreal 客户端

此分支把三维绘制迁入 Unreal Engine 5.8。React 面板、确定性模拟 Worker、地理数据和存档版本继续使用现有实现。`web` 分支仍为独立浏览器游戏。

资源文件不使用 Git 或 Git LFS 管理。`Content/`、模型、纹理、音频和地形数据由本地资源目录提供；来源说明和许可证继续跟踪。首次检出需先按 [资源管理说明](../docs/assets.md) 恢复相应目录。

## Linux 开发运行

需要 Unreal Engine **5.8.3**、Node.js 和 npm。脚本默认复用本机已有的 `/media/Unreal/UE_5.8`，无需在项目中复制或解压引擎。其他安装位置可通过 `UNREAL_ENGINE=/绝对路径/UnrealEngine` 覆盖。

```sh
npm ci
npm run build
npm run unreal:build
npm run unreal:prepare
npm run unreal:run
```

可直接在 Unreal Editor 打开 `DistantStars.uproject`。`/Game/Maps/DistantStars` 是运行入口；编辑居所请打开 `/Game/Maps/Residence`。生成的浏览器资源在 `Content/Web/`。编辑界面后重新执行 `npm run build` 并重启客户端。

NixOS 启动脚本通过已有的 `steam-run` FHS 环境运行引擎，并从本机 Nix store 中解析 NSS/NSPR 动态库。其他 Linux 发行版直接启动引擎。首次运行会编译材质着色器。

`npm run unreal:prepare` 只补齐缺失的纹理、材质和初始关卡，保留已编辑资产。第一次迁移居所时，它调用编辑器模块的 `ImportResidence` commandlet，将旧 `SceneData` 转成原生静态网格、材质实例、曲线、交通 DataAsset 和关卡。也可执行 `npm run unreal:import-residence` 补齐缺失关卡；已有居所关卡不会重建。猫咪骨骼资源位于 `Content/Cat/`，可用 `node scripts/unreal/tool.mjs import-cat` 从迁移 GLB 导入后再准备材质。

已有居所应用阶段 1 光照方案：先 `npm run unreal:build`，再执行 `npm run unreal:lighting`。该命令按 `DistantStars.Lighting.*` 标签更新 Lighting 文件夹中的太阳、天空捕获、室内灯、曝光、后期和局部雾；同时为自发光实例设置 `EmissiveNits` 与语义角色元数据。首次导入使用同一套灯光配置并自动完成亮度标定。重复应用相同方案不重存资产；普通 `unreal:prepare` 不重置这些调校。显式执行 `unreal:lighting` 会重新应用方案所列参数，覆盖这些参数的手工调整，其他关卡内容保留。数值、截图和限制见 [阶段 1 验证记录](../docs/verification/unreal_visual_overhaul_p1.md)。

程序表面制作执行 `npm run unreal:surfaces`：离线恢复原导出提交的六类 pattern 语义，按几何/PBR 指纹定位原生网格，补入 UV1 边缘属性、全精度 UV 和 HLSL 母材质，并修复不规则公园/湖泊原网格朝外的绕序与法线。先恢复 `asset-sources/surfaces/manifest.json` 列出的 CC0 纹理。`three` 仅为离线导出开发依赖。现有 `residence` v1 文件与运行协议不变。

通用材质和家具制作执行 `npm run unreal:materials`：按源 `side`、恢复的材质名字/法线强度修正实例，补立面窗格遮罩、玻璃反射和 Nanite 用途标记，用 UE Geometry Scripting 给符合条件的小型木/石家具倒角。Geometry Scripting 仅对 Editor 启用。两项命令用制作元数据防止重复覆盖，后续在编辑器维护原生资产；普通 `unreal:prepare` 不重新应用这些制作操作。

已有资产升级按以下顺序执行。先按来源清单恢复 CC0 草/土纹理和 NASA 夜光图；首次创建居所时 prepare 自动执行同样的制作流程。

```sh
npm run unreal:lighting
npm run unreal:surfaces
npm run unreal:materials
npm run unreal:facades
npm run unreal:sky
npm run unreal:strategic
```

`facades` 为居所最近的四栋楼添加带倒角的实体窗框，按 Actor 标签防止重复；其余楼体使用材质窗格。`sky` 制作地球夜灯、近似云影、太阳临边昏暗和星空亮度参数。`strategic` 制作银河 HDR 实例精灵、恒星系 Lit 行星、屏幕空间轨道线和三平面地形材质。三个命令只进行缺失或明确版本的一次升级，后续手工编辑保留；不重建 Residence 关卡。

`DS_QUALITY=Medium|High|Epic|Cinematic` 可用于 `unreal:run`、`unreal:play`、`unreal:review`。Medium/High 使用 TSR 67%，Epic 使用 100%；Cinematic 使用引擎电影级 scalability（level 4）和 100% 输入分辨率，优先画质。预设在 `scripts/unreal/quality-presets.json`。实际 GPU 数据、共享 GPU 条件和 HWRT 对照见 [性能记录](../docs/verification/unreal_visual_overhaul_p4.md)。`DS_REVIEW_HWRT=1` 仅对本次 review 开启硬件光追，不修改引擎或项目默认。

### 居住筒电影画面制作

在既有 P0–P6 资源上运行 `npm run unreal:cinematic`，制作有边界的居住筒空气透视、端盖城区层次与立面灯光组团。此命令以制作元数据防止重复覆盖；普通 `unreal:prepare` 保留现有艺术调整，首次创建居所则自动应用。修改原生代码后先运行 `npm run unreal:build`。

```sh
npm run unreal:build
npm run unreal:cinematic
DS_QUALITY=Cinematic npm run unreal:run
DS_QUALITY=Cinematic npm run unreal:review -- my-cinematic-review scripts/unreal/review-cinematic-cameras.json
```

宽银幕机位用于检验房间的人物尺度、窗框前景和整个居住筒的纵深。标准六机位仍然保留，便于对照已有记录。画面、验证与限制见 [电影画面增量记录](../docs/verification/cinematic_habitat_20261015.md)。

第二轮实体结构执行 `npm run unreal:architecture`：在 `/Game/Cinematic/Structures` 和 `/Game/Cinematic/Skyline` 创建独立资产，为端盖添加有厚度的港体/层台，为七个已核验的既有屋顶添加不同轮廓。原城市 HISM、室内、碰撞和过场路径保留；默认重跑保留已经制作的结构。需要明确重新应用本轮结构方案时，使用 `DS_CINEMATIC_REBUILD=1 npm run unreal:architecture`，它会覆盖本轮专用资产和 Actor 上的后续编辑；可加 `DS_ARCHITECTURE_PART=structures` 或 `skyline` 只重建其中一部分。

制作命令最后同步预热本轮网格的派生数据缓存，避免第一次切走居所时取消尚未完成的距离场任务。清空 DDC 或更换机器后，可运行 `node scripts/unreal/tool.mjs architecture-warmup` 单独预热；它不保存任何资产或关卡。首次导入也包含此步骤。

两组图像对照可用 `python scripts/unreal/compose-cinematic-comparison.py <v3评审目录> <第二轮评审目录> <输出目录>` 生成原分辨率 SVG 和可拖动对照的独立 HTML；SVG 可用 `rsvg-convert` 导出 PNG。脚本检查机位、时间、分辨率、画质和完成标记一致，直接嵌入原截图。实际对照文件、资产审计和边界见 [第二轮实体结构记录](../docs/verification/cinematic_architecture_20261015.md)。

第三轮道路与景观执行 `npm run unreal:urbanism`，在 `/Game/Cinematic/Urbanism` 和 `/Game/Cinematic/Landscape` 制作连续道路、沿街街区、起伏绿地、树林和湖岸。既有楼群只在已核验的局部道路走廊内按完整建筑隐藏；HISM 索引、实例数量和自定义数据保留。源数据位于 `Saved/Urbanism/`，原实例恢复记录为 `Saved/Review/cinematic-urbanism-recovery.json`，共享道路规划为 `Content/SceneData/cinematic-urbanism-plan.json`，三者应随本地资源备份。缺失规划时需要可验证的历史城市源码快照，不能仅凭当前简化的 `residence-authoring.ts` 重建整座城。

默认重跑保留已完成制作；`DS_CINEMATIC_REBUILD=1 npm run unreal:urbanism` 明确重新应用本轮方案，会覆盖这两个专用资产目录及其 Actor 的后续调整。可加 `DS_URBANISM_PART=urbanism` 或 `landscape` 只重建其中一部分。制作后自动等待距离场缓存完成，不关闭全局距离场。近、中、远景评审使用 `scripts/unreal/review-urbanism-cameras.json`，街道路口补充机位为 `review-street-cameras.json`。诊断、实拍对照、保存范围和剩余局限见 [第三轮城市与景观记录](../docs/verification/cinematic_urbanism_20261015.md)。

`npm run unreal:review -- <新标签> [机位JSON]` 支持辅助机位，默认原六机位不变。表面近景使用 `scripts/unreal/review-surface-cameras.json`；web 对照对应 `npm run unreal:review-web -- web <新标签> <机位JSON>`。诊断可通过 `DS_REVIEW_CVARS` 设置本次进程的控制台变量，覆盖值会写入 `run.json`，不得把诊断采样混入默认基线。

### 居住筒日光

已有电影画面资产的日光制作仍使用 `npm run unreal:lighting`，修改 C++ 后先构建。该命令依次进行光度标定、日光材质制作、按标签更新灯光；新增 `HabitatSun` 和 `/Game/Materials/MPC_HabitatDaylight`，没有重建关卡。轨道太阳照亮外景，镜面导光照亮筒内，太阳方向集合由 `OrbitalSky` 随时间更新。显式运行 lighting 会重新应用本方案的曝光、窗光和空气参数；后续普通 prepare 保留已制作资产。

```sh
npm run unreal:build
npm run unreal:lighting
DS_QUALITY=Cinematic npm run unreal:review -- daylight-new-label scripts/unreal/review-daylight-cameras.json
```

`review-daylight-cameras.json` 保留上一轮最终五机位并增加端盖逆光机位；原 `review-cinematic-cameras.json` 中朝地球的室内镜头可另外检查家具受光。诊断命令 `node scripts/unreal/tool.mjs daylight-probe <新标签> [机位JSON] [模式]` 默认采集有雾/无雾×自动/EV12 四组。单组模式为 `fog-auto`、`clear-auto`、`fog-fixed`、`clear-fixed`；日光角度对比可选 `angle-28`、`angle-38`、`angle-52`。每组完成或报错后恢复地图和空气实例的原始二进制并核验哈希，恢复包在 `<标签>-recovery/`。意外终止后，先检查其中的原始哈希与 `*-restored.json`，确认恢复后再制作。不要在另一编辑器正在保存这些资产时运行探针。

EV12 通过临时设置曝光上下限实现；UE 5.8 没有任务书示例中的 `r.EyeAdaptation.ExposureOffset`。诊断不改变 Local Exposure、GI 或正式资产的最终状态。实拍结果、参数依据与尚未通过的验收项见 [日光验证记录](../docs/verification/unreal_habitat_daylight.md)。

## 结构

居所由 UE 原生 Pawn、PlayerController 和 FloatingPawnMovement 接管：移动鼠标直接环顾，WASD 或方向键在地面行走。Esc 释放鼠标以操作面板，点击场景重新捕获；不再使用网页拖动或点击地面寻路。银河与星球仍使用轨道相机交互。

太阳使用 HDR 自发光材质与 Bloom 显示光盘。居所的定向光跟随同一份太阳位置与角直径数据，参与场景照明和大气散射；恒星系示意图使用位于恒星中心的点光源照亮行星。光盘材质首次由 `npm run unreal:prepare` 创建，后续可在编辑器调整。源代码或资产变化后需重新编译、打包，旧独立包不会自动更新。

- `Source/DistantStars/`：运行时场景目录、原生场景行为、输入与程序网格。
- `Source/DistantStarsEditor/`：编辑器居所导入与灯光调校 commandlet，不进入游戏包。
- `Content/Maps/`：Residence、Galaxy、System、Planet 四个关卡和启动关卡。
- `Content/Scenes/Catalog`：场景标识到关卡的软引用表。总控按表流送关卡，无场景名称分支。
- `Content/Residence/`：原生静态网格、材质实例、入场曲线、交通数据。静态部分使用 HISM，动态交通使用 ISM。
- `Content/Cinematic/`：端盖实体、屋顶轮廓、道路街区和景观资产，地图通过静态网格引用使用。
- `Content/SceneData/`：仅供首次离线迁移使用的原始交换文件；运行时不读取，也不打包。
- `Content/Textures/`、`Content/Cat/`：原生纹理和猫咪骨骼动画。
- `src/presentation/native/`：轻量居所事件桥，以及模拟驱动的星图/地表相机、拾取和几何生成。
- `Content/Web/`：React 面板与模拟 Worker；透明浏览器只合成界面，三维画面由 UE 渲染。

## 编辑场景与归属

居所使用原生静态网格资产；复杂不透明网格在导入时启用 Nanite，另生成简化 LOD。项目启用网格距离场、Lumen GI/反射和 Vulkan SM6。实际帧率及画面效果仍需运行测量，不能仅凭启用配置认定改善。

在 Residence 关卡的 Lighting 文件夹中直接修改灯光和 PostProcessVolume；Geometry 是网格实例，Collision 是可编辑碰撞盒。Residence scene 引用玩家 Pawn、Companion、Orbital sky、交通 DataAsset 和入场曲线。相机、移动、动画、碰撞和入场时间轴全由 UE 更新；网页不发送居所坐标或逐帧动画状态。太阳光盘用 HDR 材质，照明由关卡中的真实光源负责。

新增静态场景：在编辑器创建关卡，放置 NativeScene 或其派生场景控制器，将关卡加入 `/Game/Scenes/Catalog`。模型通过 UE 导入器导入，灯光直接摆放；不需要添加总控字符串分支或几何导出脚本。蓝图交互可调用场景的 `ReportPlayerAction(Action, Target)`，沿用统一的 player-action 事件。关卡通过标准 Level Streaming 加载卸载；本次没有将居所改造成 World Partition。

银河、恒星系、星球地表维持模拟数据驱动。其相机与球面拾取保留网页逻辑，顶点改用二进制；模拟权威状态、海陆判断、建设成本和存档坐标不变。

## 通信协议

控制协议版本为 **2**：`window.ue.distantstars.submit(JSON)` 仅传小消息；原生通过 `distant-stars-native` 事件响应。旧版界面会收到版本不匹配错误。

- `enter-scene {scene}` 请求进入场景；`scene-ready {scene,generation}` 表示流送完毕。
- 居所接收 `scene-action {scene,action}`（resume/depart/skip）与 `game-state {scene,reducedMotion}`。
- 原生返回 `player-action {scene,action,...}`，包括 mouse-capture、arrival-phase、entered-console。
- 程序场景接收带 generation 的 camera 状态及二进制几何包。

几何通过同源 `POST /native/geometry`、`application/octet-stream` 传输。DSG1 包头为 4 个小端 uint32：魔数 0x31475344、格式版本 1、UTF-8 元数据字节数、数据区字节数。元数据紧随 16 字节包头，末尾补齐至 4 字节；之后是连续二进制数据区。positions/normals/uv/points 用 Float32，indices 用 Uint32；JSON 中只保留 `{offset,count}` 描述符，offset 相对于数据区，count 为标量数量。元数据含 type（objects/replace-objects）、generation、objects、remove，球体位置/半径仍用小量 JSON 参数。

网页按顺序发送几何请求；服务端校验长度、数值、索引和场景 generation。切换场景后过期请求返回 409，避免旧地形写入新场景。单包上限 64 MiB，元数据上限 1 MiB。

## 存档

仍使用 `distant-stars-save-v3` 的原格式，存储在 Unreal 内嵌浏览器的本地缓存中。系统浏览器和 Unreal 的浏览器配置目录不同，不会自动读取 `web` 分支在系统浏览器中的存档。客户端端口保持固定，以维持本地存储来源。

## 打包与验证

```sh
npm test
npm run build
npm run unreal:build
npm run unreal:prepare
npm run unreal:test
npm run unreal:verify-assets
npm run unreal:package
npm run unreal:play
```

打包脚本调用 Unreal Automation Tool，输出到被 Git 忽略的 `Packaged/`。原生关卡、静态网格、材质、猫咪与 Web 文件在打包配置中登记，旧 SceneData 不再随包发布。运行时不依赖 Three.js、Vite 开发服务器或外部渲染服务。

Linux 打包目录为 `Packaged/Linux/`，入口为 `DistantStars.sh`。`npm run unreal:play` 可直接运行独立包，并在 NixOS 上配置 `steam-run` 和 NSS/NSPR 动态库环境；无需启动编辑器。

开发构建可加 `-cefdebug=9223` 检查内嵌界面。仅测试构建支持 `submit({type:'capture'})`（实际发送 JSON 字符串），截图保存在 `Saved/Screenshots/Native.png`，包含 Unreal 游戏画面与界面。

资产来源与既有许可保持不变，见 `../public/models/credits.html`、各模型目录和 `../public/textures/solar/sources.html`。居所迁移来源为提交 `2291179fbecb1ea0d13bffe74497741ac3ab7e67`；原 WebGL 渲染和素材制作工具可在 `main`/`web` 查看。

迁移后的视觉差异、测试范围与操作验收见 [验证记录](../docs/verification/unreal_migration.md)。Windows 和 macOS 尚未构建验证。

居所视觉与性能样板的实现、固定采样窗口和实测结果见 [样板验证记录](../docs/verification/unreal_visual_sample.md)。

## 固定机位画面评审

```sh
npm run unreal:build
npm run unreal:prepare
npm run unreal:review -- p0
npm run unreal:review-web -- web web
```

`unreal:review` 先运行 `prepare-review.py`，只按标签添加或更新 Residence 关卡 `Review` 文件夹中的六个 CameraActor。位置、目标点、垂直 FOV 和采样窗口统一定义在 `scripts/unreal/review-cameras.json`；源坐标为 Y 向上的米，脚本转换为 UE 厘米和水平 FOV。重复运行不改变关卡文件；可单独执行 `npm run unreal:review-cameras`。

评审以开发模式直接打开 Residence，跳过浏览器界面和入场动画，冻结轨道、交通、猫咪动画与材质游戏时间。每机位预热 300 帧，保存无 UI 的 1920×1080 PNG 和一帧 ProfileGPU，再采集 900 帧 CSV，统计第 300–899 个有效帧。使用 TSR 67%，关闭动态分辨率、VSync 和帧率限制；`-ForceRes` 防止离屏窗口被桌面大小限幅。运行时再次核验视口尺寸，元数据记录实际引擎、RHI、画质变量。正常游戏启动不进入这条路径。

输出为 `Saved/Review/<label>/`：六张 PNG、对应 CSV/JSON、`summary.json`、`engine.log`、GPU 条件记录与完成标记。已有标签禁止覆盖，请为下一阶段使用新标签。CSV 分项与 ProfileGPU 的异步 Compute 分项分开存储；后者为单帧 inclusive 时间，不能与 CSV 均值混算或直接相加。

`engine.log` 使用 UE 独立日志文件，`launcher.log` 单独保存子进程输出，避免 TraceServer 插入文字破坏机位标记。补充机位包括 `review-orbit-cameras.json`、`review-detail-cameras.json`。战略采样先执行 `node scripts/unreal/export-strategic-review.mjs`，再把生成的 `Saved/Review/StrategicFixtures/{galaxy,system,planet}.json` 传给 review；其数据来自原 React/地形生成器和 DSG1 编码器。对应 web 对照为 `node scripts/unreal/review-strategic-web.mjs`。

Web 对照脚本读取指定 Git 引用的源码快照到被忽略的 `Saved/Review/WebHarness/`，只注入相同机位、固定时间和采集状态钩子，保留原材质、灯光与后期。无需切换分支。需先恢复 `public/` 中的原始模型、天空、家具和太阳系贴图；生成目录首次安装对应版本的 Three.js 和 Playwright，项目运行依赖不变。使用本机 Chromium（默认查找 `chromium`，可设置 `CHROMIUM_PATH`），拒绝 SwiftShader/软件渲染。也可设置 `REVIEW_THREE_PATH`、`PLAYWRIGHT_MODULE` 复用本机已安装的包目录。记录 Git 提交、浏览器版本、WebGL GPU、画布尺寸及加载错误；默认截图保存在 `Saved/Review/web/`。

阶段 0 的完整对照、性能分项和已知问题见 [画面重建基线](../docs/verification/unreal_visual_overhaul_p0.md)。截图、采样、资源与生成快照均不进 Git。

后续结果：[程序表面](../docs/verification/unreal_visual_overhaul_p2.md)、[近景资产](../docs/verification/unreal_visual_overhaul_p3.md)、[轨道天空](../docs/verification/unreal_visual_overhaul_p5.md)、[战略视图与最终验证](../docs/verification/unreal_visual_overhaul_p6.md)。

## 日光与城市织理增量

`HabitatSun` 是筒内镜面导光的独立定向光，沿轨道方位和筒体自转移动，设计仰角 38°、78000 lux、5778 K；外景仍使用真实轨道太阳。`npm run unreal:lighting` 按标签更新既有灯光，`prepare-daylight.py` 管理空气、端盖和昼间窗光。此轮不改存档、控制协议和 DSG1，也不重新导入 Residence。

```sh
# 已存在的本机原生资产上应用城市增量；默认重复执行早退。
node scripts/unreal/tool.mjs urbanism
# 用户提供 Minerva 后，先登记并校验原始包，再派生有限依赖集。
python scripts/assets/register-minerva.py
python scripts/assets/source-assets.py verify asset-sources/city/kitbash3d/minerva/manifest.json
node scripts/unreal/tool.mjs minerva
# 固定 1920×816 / Cinematic / 100% / 时间 0 的六机位。
DS_QUALITY=Cinematic node scripts/unreal/tool.mjs review unique-label scripts/unreal/review-daylight-cameras.json
# 只读原生审计，包括每个原始实例槽的预期变换。
DS_CITY_FABRIC_VERIFY=1 \
  DS_URBANISM_AUDIT_BASELINE="$PWD/unreal/Saved/Review/daylight-recovery-20261023/fabric-before-audit.json" \
  node scripts/unreal/tool.mjs urbanism-audit
```

城市修改保留原始 HISM 槽位与 custom data，以缩放隐藏远景楼体，并通过原子恢复记录保存原变换。远景壳只在 8 km 外的城市土地显示；公园、水体和农田保留。六类街区沿用原 156 个 footprint，旧 Actor 就地更新。默认 `urbanism` 依次检查街区、景观、远壳、实例材质、轨道材料以及已登记的 Minerva，并等待网格派生数据编译完成。

`Content/Cinematic/Fabric/` 和 `Content/Cinematic/Minerva/` 是本轮所有的派生资产；原始 KitBash 包保持在 `asset-sources/city/kitbash3d/minerva/original/`，选定依赖使用 `Content/kb3d_missiontominerva/` 保持包内引用路径。此处纹理设置是运行时派生值，不覆盖原件。Minerva 属于 KitBash3D 自有许可，不应把原始素材包作为公开项目资源再分发。

任务前恢复点在 `Saved/Review/daylight-recovery-20261023/`；远景实例恢复表为 `Saved/Review/city-fabric-recovery.json`，旧街区表为 `Saved/Review/cinematic-urbanism-recovery.json`。`DS_CITY_FABRIC_REBUILD=1` / `DS_URBANISM_REBUILD=1` 仅用于审阅后重建各自拥有的增量，不能替代恢复点。源身份数据与原始场景 SHA 不匹配时工具拒绝修改。详细参数、已知近似和验收证据见 [日光验证](../docs/verification/unreal_habitat_daylight.md) 与 [城市织理验证](../docs/verification/unreal_city_fabric.md)。
