# Car model tools

These make the files in `apps/web/public/models/car` and `apps/web/public/images/car`. The app and CI never run them: use
them only to change the car. Licence and credit: `apps/web/public/models/CREDITS.md`.

## 1. Build the model

Needs Python with Blender's module (`pip install bpy`) and the source file from Sketchfab.

    python tools/car/model.py SOURCE.glb high.glb high     # also: mid, low

Every mesh is named `<part>__<material>` under an empty called `<part>`, whose origin is the pivot. The app finds parts
(`wheel_fl`, `drs_flap`, `power_unit`) by those names, so keep them.

## 2. Compress

In an empty folder outside the repository, with these scripts copied in:

    npm i @gltf-transform/core @gltf-transform/extensions @gltf-transform/functions meshoptimizer
    node optimise.mjs high.glb car-high.glb                # also: mid, low
    node grid.mjs car-low.glb car-grid.glb                 # the light car for the 22-car grid

## 3. Team stills

The home page shows pictures of the car, not the 3D scene. To redraw them:

1. Copy `stills/page.tsx` to `apps/web/src/app/still/page.tsx` and run `make web`.
2. `node tools/car/stills/stills.cjs OUT_DIR mclaren:FF8000 ferrari:E8002D generic` with Playwright installed.
3. Crop to a shared box, save as WebP 884 wide in `apps/web/public/images/car`, and again 560 wide as `<team>-560.webp` for
   phones. Then delete the page again.

A new team needs its reference added to `STILLS` in `components/home/home-sections.tsx`; until then it gets the plain car.
Its livery works without any change, from the team colour in the API.
