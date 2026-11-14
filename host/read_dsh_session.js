// Read a DSH session log (session.v4.jsonl.zstd).
//
// The file is a concatenation of independent zstd frames, one per append, so
// Node's streaming decoder stops at the first frame boundary ("Unknown frame
// descriptor"). This splits on the zstd magic (28 B5 2F FD), decodes each frame
// on its own and joins the JSONL text.
const fs = require('fs');
const zlib = require('zlib');

const file = process.argv[2];
const mode = process.argv[3] || 'stats'; // stats | dump | tail
const buf = fs.readFileSync(file);

const magic = Buffer.from([0x28, 0xb5, 0x2f, 0xfd]);
const offsets = [];
let at = 0;
while (true) {
  const i = buf.indexOf(magic, at);
  if (i < 0) break;
  offsets.push(i);
  at = i + 4;
}

let text = '';
let frames = 0;
for (let i = 0; i < offsets.length; i++) {
  const slice = buf.subarray(offsets[i], offsets[i + 1] ?? buf.length);
  try {
    text += zlib.zstdDecompressSync(slice).toString('utf8');
    frames += 1;
  } catch (e) {
    // A frame cut by a later append marker is skipped, not fatal.
  }
}

const lines = text.split('\n').filter(Boolean);
if (mode === 'dump') {
  process.stdout.write(text);
} else {
  console.log('frames:', offsets.length, 'decoded:', frames, 'events:', lines.length);
  const header = JSON.parse(lines[0]);
  console.log('session:', header.id);
  console.log('cwd:', header.cwd);
  console.log('created:', new Date(header.createdAt).toISOString());
  const kinds = new Map();
  let users = 0, assistants = 0, tools = 0;
  for (const line of lines) {
    let ev;
    try { ev = JSON.parse(line); } catch { continue; }
    kinds.set(ev.type, (kinds.get(ev.type) || 0) + 1);
    const role = ev.role || (ev.message && ev.message.role);
    if (role === 'user') users += 1;
    if (role === 'assistant') assistants += 1;
    if (ev.type === 'tool' || ev.tool || ev.toolName) tools += 1;
  }
  console.log('event types:', [...kinds.entries()].map(([k, v]) => `${k}=${v}`).join(' '));
  console.log('user:', users, 'assistant:', assistants, 'tool-ish:', tools);
  if (mode === 'tail') {
    for (const line of lines.slice(-3)) console.log('---\n' + line.slice(0, 300));
  }
}
