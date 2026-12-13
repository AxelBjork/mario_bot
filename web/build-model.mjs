// Run after "scripts/kart 3d". The CAD export is in metres, +Y up, +Z forward.
import { NodeIO } from '@gltf-transform/core';
import { EXTMeshoptCompression, KHRMeshQuantization } from '@gltf-transform/extensions';
import { compactPrimitive, joinPrimitives, meshopt, prune, transformPrimitive } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptSimplifier } from 'meshoptimizer';

await Promise.all([MeshoptEncoder.ready, MeshoptSimplifier.ready]);
const io = new NodeIO().registerExtensions([EXTMeshoptCompression, KHRMeshQuantization])
  .registerDependencies({ 'meshopt.encoder': MeshoptEncoder });
const doc = await io.read('../build/kart/3d-models/kart.glb');
const root = doc.getRoot();
const wheel = name => root.listNodes().find(n => n.getName() === name).getWorldTranslation();
const left = wheel('drive-left tyre');
const right = wheel('drive-right tyre');
const x = (left[0] + right[0]) / 2;
const z = (left[2] + right[2]) / 2;
if (left[0] <= right[0] || wheel('left original tyre')[2] <= z) throw Error('Unexpected CAD axes');

// Bake each placement into the ground frame at the rear axle, then batch by colour.
// This static, flat-shaded model is only intended for the fixed overhead camera.
const batches = new Map();
for (const node of root.listNodes()) {
  const matrix = node.getWorldMatrix();
  matrix[12] -= x;
  matrix[14] -= z;
  for (const source of node.getMesh()?.listPrimitives() ?? []) {
    const primitive = source.clone().setAttribute('NORMAL', null);
    compactPrimitive(primitive);
    transformPrimitive(primitive, matrix);
    const material = primitive.getMaterial();
    if (!batches.has(material)) batches.set(material, []);
    batches.get(material).push(primitive);
  }
}
const scene = root.listScenes()[0];
for (const node of root.listNodes()) node.dispose();
const mesh = doc.createMesh('V5');
let triangles = 0;
for (const batch of batches.values()) {
  const primitive = joinPrimitives(batch);
  const indices = Uint32Array.from(primitive.getIndices().getArray());
  const positions = primitive.getAttribute('POSITION').getArray();
  const [reduced] = MeshoptSimplifier.simplifySloppy(indices, positions, 3, null,
    Math.min(indices.length, Math.max(900, 3 * Math.floor(indices.length / 90))), 0.02);
  if (!reduced.length) continue;
  primitive.setIndices(doc.createAccessor().setArray(reduced));
  mesh.addPrimitive(compactPrimitive(primitive));
  triangles += reduced.length / 3;
}
scene.addChild(doc.createNode('Rear axle').setMesh(mesh));
await doc.transform(prune(), meshopt({ encoder: MeshoptEncoder, quantizePosition: 12 }));
await io.write('kart-v5.glb', doc);
console.log({ triangles, materials: mesh.listPrimitives().length, rearAxle: [x, 0, z] });
