# Mission to Minerva source

Source: [KitBash3D Mission to Minerva](https://kitbash3d.com/products/mission-to-minerva).
License: [KitBash3D EULA](https://kitbash3d.com/pages/licenses), a $0 kit, not CC0.
The official product and licensing pages were checked on 2026-10-23 (Australia/Sydney).
The user supplied this archive that day. Exact download time and account receipt were not supplied.
No account login or additional purchase was performed.

Intended use: selected habitat building modules; no standalone asset redistribution or AI training.
Archive metadata reports kit version 6.1.0 and Unreal Engine association 5.2.
The filename's `6.x` denotes the kit version, not Unreal Engine 6.

`archives/` preserves the supplied ZIP; `original/` is its CRC-validated extraction.
Empty demo-project INI defaults are excluded and listed in the manifest. They are
not delivered runtime assets; empty meshes, textures or materials cause failure.
Every file has a measured byte count and SHA-256 in `manifest.json`.
The demo project and map are source references, not replacements for Residence.
Any runtime derivatives must record selected meshes, scale, materials, LOD and culling policy here.

Reproduce: `python scripts/assets/register-minerva.py`, then
`python scripts/assets/source-assets.py verify asset-sources/city/kitbash3d/minerva/manifest.json`.
