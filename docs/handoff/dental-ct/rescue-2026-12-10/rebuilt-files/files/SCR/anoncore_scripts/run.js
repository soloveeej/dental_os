const fs = require("fs");
const dcmjs = require(process.argv[2] + "/node_modules/dcmjs");
const core = require(process.argv[3]);
const buf = fs.readFileSync(process.argv[4]);
const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
const r = core.anonymizeFile(dcmjs, ab, "c0de", {}, []);
fs.writeFileSync(process.argv[5], Buffer.from(r.buffer));
console.log(JSON.stringify(r.stats));
