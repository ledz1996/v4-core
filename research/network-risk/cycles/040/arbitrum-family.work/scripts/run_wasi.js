// Run a local wasip1 module under Node's WASI with a file as stdin and a file as stdout.
// usage: node run_wasi.js <module.wasm> <stdin file> <stdout file>
const { WASI } = require('node:wasi'); const fs = require('fs');
const [mod, inp, outp] = process.argv.slice(2);
const wasi = new WASI({ version: 'preview1', args: ['localrun'], env: {}, stdin: fs.openSync(inp, 'r'), stdout: fs.openSync(outp, 'w') });
WebAssembly.instantiate(fs.readFileSync(mod), wasi.getImportObject()).then(({ instance }) => wasi.start(instance));
