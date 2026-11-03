// Golden STL weld of labeler 1.1 (K-12, IN-01): runs the labeler's own code path with three.js r160 -
// STLLoader.parse, drop the normal/colour attributes, mergeVertices(g, 1e-6) (tools/labeler.html,
// loadMeshBuffer) - and writes the welded positions (float32) and triangle indices (uint32).
//
//   npm install three@0.160.0          (in any folder; run node from there or set NODE_PATH)
//   node tools/weld_golden.mjs IN.stl OUT_PREFIX     -> OUT_PREFIX.pos.f32, OUT_PREFIX.idx.u32
import { readFileSync, writeFileSync } from 'node:fs';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js';
import { mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

const [, , input, prefix] = process.argv;
const data = readFileSync(input);
const buf = data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength);
let g = new STLLoader().parse(buf);
for (const a of ['normal', 'color']) if (g.getAttribute(a)) g.deleteAttribute(a);
g = mergeVertices(g, 1e-6);
const pos = Float32Array.from(g.getAttribute('position').array);
const idx = Uint32Array.from(g.index.array);
writeFileSync(`${prefix}.pos.f32`, Buffer.from(pos.buffer));
writeFileSync(`${prefix}.idx.u32`, Buffer.from(idx.buffer));
console.log(`${input}: ${pos.length / 3} vertices, ${idx.length / 3} faces`);
