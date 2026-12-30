// Compresses the exported car: node optimise.mjs IN.glb OUT.glb
// Needs @gltf-transform/core, /extensions, /functions and meshoptimizer (see README.md).
import { statSync } from "node:fs";
import { NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import { dedup, meshopt, prune, weld } from "@gltf-transform/functions";
import { MeshoptDecoder, MeshoptEncoder } from "meshoptimizer";

const [source, target] = process.argv.slice(2);
await Promise.all([MeshoptDecoder.ready, MeshoptEncoder.ready]);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  "meshopt.decoder": MeshoptDecoder,
  "meshopt.encoder": MeshoptEncoder,
});
const doc = await io.read(source);
await doc.transform(
  dedup({ propertyTypes: ["Accessor"] }), // meshes stay separate: each one is an animatable part
  weld(),
  prune({ keepAttributes: true }), // COLOR_0 is the baked occlusion
  meshopt({ encoder: MeshoptEncoder, level: "high", quantizePosition: 14, quantizeNormal: 10 }),
);
await io.write(target, doc);
console.log(target, statSync(target).size);
