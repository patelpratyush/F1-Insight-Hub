// Makes the light car for scenes that show a whole field: node grid.mjs car-low.glb car-grid.glb
// Drops what can't be seen from outside, then simplifies. Same dependencies as optimise.mjs.
import { statSync } from "node:fs";
import { NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import { dequantize, meshopt, prune, simplifyPrimitive, weld } from "@gltf-transform/functions";
import { MeshoptDecoder, MeshoptEncoder, MeshoptSimplifier } from "meshoptimizer";

const [source, target] = process.argv.slice(2);
await Promise.all([MeshoptDecoder.ready, MeshoptEncoder.ready, MeshoptSimplifier.ready]);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  "meshopt.decoder": MeshoptDecoder,
  "meshopt.encoder": MeshoptEncoder,
});
const doc = await io.read(source);
const UNSEEN = /^(pu_|steering_wheel|upright_)|__(screen|upholstery|glove)$/;
await doc.transform(dequantize());
let before = 0;
let after = 0;
for (const node of doc.getRoot().listNodes()) {
  const mesh = node.getMesh();
  if (!mesh) continue;
  if (UNSEEN.test(node.getName())) {
    node.setMesh(null);
    continue;
  }
  for (const prim of mesh.listPrimitives()) {
    const count = prim.getIndices().getCount() / 3;
    // Bodywork carries the shape and the paint; wheels and arms can lose far more.
    const body = node.getName().endsWith("__paint");
    simplifyPrimitive(prim, { simplifier: MeshoptSimplifier, ratio: body ? 0.4 : 0.18, error: body ? 0.004 : 0.02 });
    before += count;
    after += prim.getIndices().getCount() / 3;
  }
}
await doc.transform(weld(), prune({ keepAttributes: true }), meshopt({ encoder: MeshoptEncoder, level: "high", quantizePosition: 14, quantizeNormal: 10 }));
await io.write(target, doc);
console.log(target, statSync(target).size, "bytes,", before, "to", after, "triangles");
