const fs = require('fs'); const { WASI } = require('node:wasi');
(async () => {
  const wasi = new WASI({ version: 'preview1', args: ['prog'], env: {}, preopens: {} });
  const mod = await WebAssembly.compile(fs.readFileSync(process.argv[2]));
  const inst = await WebAssembly.instantiate(mod, wasi.getImportObject());
  wasi.start(inst);
})();
