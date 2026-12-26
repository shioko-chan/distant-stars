# Orbital night lights

`earthatnight2012.png` is the 2012 global Suomi NPP VIIRS composite published by [NASA Scientific Visualization Studio](https://svs.gsfc.nasa.gov/30028/). Credit: NASA Earth Observatory / NOAA NGDC / Suomi NPP VIIRS. SVS [usage terms](https://svs.gsfc.nasa.gov/help/) place its content in the public domain unless otherwise noted; this image carries no additional restriction. No endorsement is implied.

`nightlights-manifest.json` records the exact download URL and SHA-256. Download that URL to this directory before running `npm run unreal:sky`; the PNG and imported Unreal texture are ignored by Git. Unreal resizes it to a mipmapped 4096×2048 texture during texture building. The original remains unchanged.

The composite includes a dark MODIS background. `M_Earth` isolates bright warm pixels, fades emission across the night terminator, and attenuates lights beneath clouds. Its 40 nits setting is an artistic display calibration, not a radiometric interpretation of VIIRS data. Cloud-ground attenuation is a texture approximation, not volumetric cloud ray tracing.
