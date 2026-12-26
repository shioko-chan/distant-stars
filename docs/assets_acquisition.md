# 外部素材获取清单

2026-10-15。适用于 `unreal` 分支。配套 [日光重建与城市织理任务书](architecture/habitat_daylight_city_fabric.md) 的 B 阶段。

这份文档回答三件事：现在能免费拿到什么、拿到之后放哪、怎么证明拿到的东西没坏。执行者是 Codex 时，按第 3 节清单逐项取，按第 6 节记录和校验；第 4 节需要用户本人登录，不能代做。

---

## 1. 先看清缺的是什么

对 `unreal/Content/SceneData/residence.json` 逐实例统计：

| 事实 | 数字 |
| --- | --- |
| 实例总数 | 276,003 |
| 落在 ≤100 顶点网格上的实例 | 271,281（**98.3%**） |
| 使用 KitBash3D 材质（`KB3D_NEC_*`）的实例 | 574（0.2%） |
| 共用 `materials[19]` 一张立面贴图的材质槽 | 59.3% |

也就是说，**城市缺的是建筑几何，不是贴图**。现有 2755 栋楼是生成器画出来的方盒（`scripts/unreal/export-urbanism-source.cjs` 里的零件结构只有 `kind/position/scale/yaw/shade/tint`）。

同时，仓库里已经有一批没被充分使用的原件：

| 已有 | 位置 | 状态 |
| --- | --- | --- |
| KitBash3D Neo City：48 网格 / 64 材质 / 约 214 万三角面 | `asset-sources/city/kitbash3d/neo-city/` | 运行时只导出 8 栋楼；UE 场景里几乎没用到 |
| Poly Haven CC0：8K 公寓立面、外墙砖、空调、风管、灌木 | `asset-sources/city/high-quality/` | 4.95 GB 原件，多数未接入 |
| ambientCG CC0：16K 混凝土、8K 金属板 | 同上 | 未接入 |
| NASA 地球夜光图 | `asset-sources/sky/` | 已接入 |

**结论：本轮不是"再买一套资产"，而是把已有原件接进来，并补上真正缺的模块化建筑与植被。**

---

## 2. 规则（先读，违反会造成返工）

1. **许可**：只收 CC0 或明确允许游戏内使用的免费素材。付费素材必须先询问用户（任务书第 7 节）。每份素材在 `README.md` 里写清来源 URL、许可名称、许可页 URL、下载日期。
2. **不进 Git**：`asset-sources/` 只保留 README、manifest 与脚本；原始文件按现有 `.gitignore` 规则不提交。
3. **不改原件**：`asset-sources/` 存放下载原样；转换、压缩、LOD 一律另存到 `unreal/Content` 或上游派生目录，并在 README 注明派生关系（Neo City 的 `public/models/neo-city/` 就是范例）。
4. **可校验**：每个文件记录 `bytes` + `sha256`，polyhaven/ambientCG 额外记录官方校验值。没有 manifest 的素材视为没交付。
5. **幂等**：重复下载不得改变已有文件的哈希；重复导入不得重复创建资产。
6. **账号代持禁止**：KitBash3D / Fab / Quixel 需要用户本人登录领取，执行者不得索取或保存账号凭据、订单令牌、临时签名地址。

---

## 3. 获取清单（按优先级）

### 3.1 P0：建筑体量与立面（直接决定城市是否还像盒子）

| 素材 | 来源 | 许可 | 内容 / 规格 | 解决什么 |
| --- | --- | --- | --- | --- |
| **KitBash3D · Mission to Minerva** | <https://kitbash3d.com/products/mission-to-minerva> | KitBash3D 自有（$0 领取） | 60 模型 / 63 PBR 材质 / 1970 万面；官方标称 Nanite、自定义碰撞、Packed Level Instancing、模块化 | 舱体、工业设施、模块化居住单元——最贴合的现成几何 |
| **ambientCG Facade 系列** | <https://ambientcg.com/view?id=Facade001>（001–020，含 A/B 变体） | CC0 | 立面 PBR，1K–16K | 把"一张贴图刷全城"换成按建筑类型分配的多套立面 |
| **Poly Haven 立面贴图** | <https://polyhaven.com/a/modular_urban_apartments_facade>、`rectangular_facade_tiles`、`concrete_tile_facade` | CC0 | 8K | 近景立面细节与法线 |

### 3.2 P1：植被与地表（替换 4 种程序树）

| 素材 | 来源 | 许可 | 说明 |
| --- | --- | --- | --- |
| `pine_tree_01`、`fir_tree_01`、`jacaranda_tree`、`island_tree_01`、`pine_sapling_small` | <https://polyhaven.com/models> | CC0 | 已验证存在；glTF 含贴图依赖，单棵 1K 约 20–40 MB |
| `grass_medium_01`、`grass_bermuda_01`、`fern_02` | 同上 | CC0 | 草与地被，配 PCG 散布 |
| Quixel **Megaplants** / 免费 Megascans 子集 | <https://quixel.com/news> | Fab 页面条款 | 需要账号；树木与岩石的扫描资产 |

### 3.3 P2：街道生活与道具（中景尺度参照）

| 素材 | 来源 | 许可 |
| --- | --- | --- |
| `street_lamp_01`、`street_lamp_02`、`modular_street_seating`、`planter_box_01`、`security_light`、`modular_chainlink_fence`、`modular_electricity_poles`、`modular_fire_escape` | <https://polyhaven.com/models> | CC0 |

### 3.4 P3：天空、反射与工业细节

| 素材 | 来源 | 许可 | 说明 |
| --- | --- | --- | --- |
| HDRI（997 个可选） | <https://polyhaven.com/hdris> | CC0 | 只用于玻璃/金属反射；筒内天空由 `SkyAtmosphere` 与端盖承担 |
| `modular_factory_facade`、`modular_airduct_circular_01` | <https://polyhaven.com/models> | CC0 | 近景工业细节 |

### 3.5 Fab 限时免费（每周轮换，值得定期看）

Fab 的限时免费是"当周可领、领取后永久保留"，适合捡漏模块化城市场景。近期实例（用于判断是否值得盯）：

- [Science Fiction Desert City Kit](https://digitalproduction.com/2026/07/06/free-sci-fi-desert-city-kit-on-fab/)：120 个网格，含室内、植被、岩石，2026-07 限免。
- [Modular SciFi Station](https://digitalproduction.com/2026/06/11/free-sci-fi-station-lands-on-fab/)：147 个模块化资产、4K 贴图、LOD，2026-06 限免。

入口：<https://www.fab.com/> 价格筛选 `Free`，或查看 [Epic 免费内容说明](https://dev.epicgames.com/documentation/en-us/unreal-engine/free-epic-games-content-for-unreal-engine)。Fab 页面需要登录，执行者打不开，由用户领取后把包放进 `asset-sources/`。

### 3.6 引擎自带（无需下载）

Water 插件、PCG、Landscape、Sky Atmosphere、Niagara、MetaHuman。湖面、植被散布、大气优先用这些，不要为此另找素材。

---

## 4. 需要账号的素材：手动步骤

### KitBash3D Mission to Minerva

1. 用户在 <https://kitbash3d.com/products/mission-to-minerva> 登录，确认价格为 **$0**，点 Download。
2. 优先选 **Game-Ready / Unreal** 版本；没有时选 Blender Native 包。
3. 把压缩包原样放到 `asset-sources/city/kitbash3d/minerva/archives/`，解压到同级目录，**不改动文件名**。
4. 记录：产品页 URL、套件版本、两个包的字节数、全部成员的 SHA-256、EULA 链接与下载日期。格式照抄 `asset-sources/city/kitbash3d/neo-city/README.md`。
5. 若版本与网页不一致，以实际领取到的为准，并在 README 写明差异。

### Fab / Epic 限免

1. 用户登录 Fab，领取后通过 Fab 插件或 Epic Launcher 下载到本地。
2. 把下载到的内容整体放入 `asset-sources/<类目>/<套件名>/`，保留原始目录层级。
3. 记录领取日期、当时的免费条款链接、套件大小；**限时免费不等于永久授权**，把当时的页面保存为 PDF 或截图放进同目录。

### Quixel

1. 在 UE 内用 Quixel Bridge 插件取用；免费子集与 Megaplants 可直接导入。
2. 导入后的资产属于 `unreal/Content` 派生数据；同时把来源与许可记入 `asset-sources/` 对应 README。

---

## 5. CC0 自动获取

工具：`scripts/assets/source-assets.py`。只用标准库，需要网络。

```sh
# 树：glTF + 全部贴图依赖，校验官方 md5，写 manifest
python scripts/assets/source-assets.py fetch polyhaven \
  --id pine_tree_01 --kind models --res 2k --out asset-sources/landscape/models/pine_tree_01

# HDRI
python scripts/assets/source-assets.py fetch polyhaven \
  --id studio_small_09 --kind hdris --res 2k --format exr --out asset-sources/sky/hdri/studio_small_09

# 立面材质：下载 ZIP 并解压
python scripts/assets/source-assets.py fetch ambientcg \
  --id Facade001 --res 4K --format PNG --out asset-sources/city/facades --extract
```

行为约定：

- 文件已存在且字节数一致时输出 `kept`，不重下、不改 manifest（幂等）。
- 下载走 `.part` 临时文件，校验通过才改名；官方 md5 不符直接失败。
- 目录下自动维护 `manifest.json`，形状见第 6 节。
- 单棵树的 1K glTF 约 20 MB；4K 材质 ZIP 通常 30–100 MB。批量前先估算磁盘。

---

## 6. manifest 模板与校验

### 自动生成的形状

```json
{
  "schema": 1,
  "provider": "Poly Haven",
  "license": "CC0-1.0",
  "license_url": "https://polyhaven.com/license",
  "assets": [
    {
      "id": "pine_tree_01",
      "source": "https://polyhaven.com/a/pine_tree_01",
      "kind": "models",
      "resolution": "2k",
      "format": "glTF",
      "files": [
        {
          "path": "pine_tree_01_2k.gltf",
          "url": "https://dl.polyhaven.org/file/ph-assets/Models/gltf/2k/pine_tree_01/pine_tree_01_2k.gltf",
          "bytes": 30596,
          "sha256": "<本地计算>",
          "publisher_md5": "<官方 md5>"
        }
      ]
    }
  ]
}
```

`path` 相对 manifest 所在目录；若 manifest 用 `path_base` 指定基准（例如 `asset-sources/city`），则相对仓库根解析。

### 手动素材的条目

账号类素材无法自动取哈希，按下面的最小条目手写，然后用校验脚本确认：

```json
{
  "id": "mission-to-minerva",
  "provider": "KitBash3D",
  "license": "KitBash3D EULA (free claim, 2026-10-15)",
  "license_source": "https://kitbash3d.com/pages/licenses",
  "archives": [
    { "path": "archives/minerva-unreal.zip", "bytes": 0, "sha256": "<下载后填写>" }
  ]
}
```

`bytes` 与 `sha256` 必须来自实际文件；不要填 0 占位就交付。

### 校验

```sh
# 全量校验（含 SHA-256）
python scripts/assets/source-assets.py verify asset-sources/surfaces/manifest.json

# 多 GB 素材库先只查大小，确认完整后再查哈希
python scripts/assets/source-assets.py verify --skip-hash asset-sources/city/high-quality/manifest.json
```

输出 `ok` / `FAILED`，并逐条列出 `MISSING`（文件不存在）、`SIZE`（字节数不符）、`HASH`（内容漂移）。任一条失败退出码为 1，可以直接接进 CI 或阶段验收。

---

## 7. 进入 Unreal 之前

1. **不要直接把原始包丢进 `unreal/Content`**。先放 `asset-sources/`，再由转换脚本生成运行时资产，保持"原件 / 派生"两层（Neo City 的 `public/models/neo-city/` 是现成范例）。
2. **Nanite**：静态不透明网格启用；植被用 Nanite + `PRESERVE_AREA`，或 LOD + 风动。
3. **贴图**：立面按世界尺度定分辨率，远景走 mip 与低分辨率变体；避免再出现"全城一张 1.25K 贴图"。
4. **预算**：新增几何必须配 LOD 或远景剔除。当前 276k 实例已接近预算上限，D6 要求 Cinematic 预设 ≤33 ms。
5. **尺度**：只收真实米制的模块化资产；单栋 hero 建筑、扫描雕塑类不适合 15 km 筒体。
6. **记录派生关系**：转换脚本、压缩参数、LOD 策略写进对应 README，方便下一轮重建。

---

## 8. 不要做的事

- 不要把 KitBash3D 原件单独打包分发（EULA 禁止），也不要用于任何模型训练。
- 不要为了"看起来多"而堆资产：任务书 B 阶段要的是体量层级，不是资产数量。
- 不要在未记录许可的情况下把素材混进 `unreal/Content`——事后无法追溯授权。
- 不要在没有截图或采样的情况下宣称"接入后画面变好"。

---

## 9. 已知问题

- `asset-sources/city/high-quality/ambientcg/MetalPlates006/maps/MetalPlates006_8K-PNG_NormalGL.png` **本地为 0 字节**（manifest 记录应为 163,257,940 字节）。同目录的 `NormalDX` 完整。重新获取 MetalPlates006 8K 包或单独补这张法线图，然后按第 6 节重算 `sha256`；在补齐前不要把该材质用于近景。

---

## 10. 验收清单

- [ ] 每个新增目录都有 `README.md`（来源、许可、许可页、下载日期、用途）和 `manifest.json`。
- [ ] `python scripts/assets/source-assets.py verify <manifest>...` 全部 `ok`。
- [ ] 重复执行同一条 fetch 命令，输出 `kept` 且 manifest 哈希不变。
- [ ] 原件未修改：与下载时字节数一致，派生文件另存。
- [ ] 付费素材为零；KitBash3D / Fab 领取记录与当时条款已归档。
- [ ] 第 9 节的 0 字节文件已修复或已在 README 标注为不可用。
