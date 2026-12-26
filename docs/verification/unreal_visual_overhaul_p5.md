# 阶段 5：轨道天空、地球夜面与太阳

2026-10-05，UE 5.8.3 / Vulkan SM6。通过 `npm run unreal:sky` 对原生材质做一次制作升级；元数据标记后再次执行不覆盖编辑器修改。未复制或修改 `/media/Unreal/UE_5.8`。

## 原生效果与数值

- 太阳光盘使用 HDR 自发光，亮度由 100000 lux 和 0.533° 视直径推得约 1.47×10⁹ nits，临边昏暗系数 0.6。真正照亮居所的仍是同方向的 100000 lux 定向光，光盘与照明分工明确。
- 关卡 PostProcessVolume 保持阶段 1 物理曝光，补 Lens Flare intensity=0.08、threshold=8。太阳在常规摄影曝光下仍是明亮光源；不能用压低真实太阳亮度换取表面可见。
- 地球新增 NASA 2012 夜光合成图；夜面遮罩使用原生大气太阳方向与表面法线，沿晨昏线连续过渡。夜灯 `NightLightsNits=40` 是艺术标定，并非卫星辐射定标结果。
- 白天保留原生受光云壳，地面按同一地理 UV 的云图衰减最多 40%；夜灯按云厚度衰减。这个云影是贴图近似，不是体积云光线步进。
- 海洋 roughness=0.22、陆地=0.86，地球 Specular=0.32。天空背景参数 `StarsNits=1.5`，与 SkyAtmosphere 的实际天空亮度合成；月球保持原生 Lit 材质。

NASA 原图 5760×2880，导入为可流送的 4096×2048 纹理。来源、许可、SHA256 见 [资源说明](../../asset-sources/sky/README.md)；图像和 `.uasset` 不进 Git。来源为 [NASA SVS Earth at Night](https://svs.gsfc.nasa.gov/30028/)，使用约定见 [NASA SVS help](https://svs.gsfc.nasa.gov/help/)。

## 证据

辅助机位在 `scripts/unreal/review-orbit-cameras.json`，不改原六机位。`Orbit_SunFiltered` 单独设置 EV100=31.5 且关闭局部对比增强，模拟强中性密度滤镜，用于确认光盘中心亮、边缘暗；游戏曝光不使用这一设置。

| 内容 | 截图 |
| --- | --- |
| 地球夜面、城市灯光与晨昏边缘 | [最终截图](../../unreal/Saved/Review/p5-orbit-final/Orbit_EarthNight.png) |
| 太阳和镜头光晕 | [正常曝光](../../unreal/Saved/Review/p5-orbit-final/Orbit_Sun.png) |
| 临边昏暗 | [滤镜诊断曝光](../../unreal/Saved/Review/p5-orbit-final/Orbit_SunFiltered.png) |
| 原六机位室内 | [最终 High](../../unreal/Saved/Review/release-high/Review_Interior.png) |

`p5-orbit` 的 1080p / TSR 67% 静态采样窗口未记录到其他进程 GPU 活动：EarthNight 平均/P95=6.383/6.887 ms、Sun=6.171/6.688 ms、SunFiltered=5.706/6.208 ms。后者当时使用 EV30，随后只修正诊断曝光和局部对比，重拍在 `p5-orbit-final`。两次原始 CSV 与运行条件均保留，不混用曝光或采样结果。

夜灯不是随模拟年份更新的地理数据；同样不能由固定截图宣称云动画和所有昼夜相位均已完整验收。运行时方向由原有 OrbitalSky 驱动，材质不依赖网页每帧传输。
