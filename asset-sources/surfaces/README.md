# Native ground detail

Author: Rob Tuytel / Poly Haven. License: [CC0](https://polyhaven.com/license).

- [Aerial Grass Rock](https://polyhaven.com/a/aerial_grass_rock): physical width 15 m.
- [Brown Mud Leaves 01](https://polyhaven.com/a/brown_mud_leaves_01): physical width 1.3 m.

`manifest.json` records the six original 2K downloads, direct official URLs, sizes and SHA256 checksums. The JPG/PNG resources stay outside Git. Restore them from the manifest URLs before running `npm run unreal:surfaces`.

`prepare-ground-detail.py` imports color as sRGB, roughness as linear, NormalGL as BC5 with the green channel flipped for UE. Native texture and material assets live under ignored `unreal/Content/`. The material exposes tile size, color/normal strength and distance fade.
