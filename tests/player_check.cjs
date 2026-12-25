// Roda o trecho no modo automático, sem navegador, e imprime o que aconteceu.
const fs = require('fs'), vm = require('vm');
const [, , playerPath, dataPath] = process.argv;
const nothing = new Proxy(function () {}, { get: () => nothing, apply: () => nothing, set: () => true });
const box = { requestAnimationFrame: () => 0, cancelAnimationFrame() {}, console };
vm.createContext(box);
vm.runInContext(fs.readFileSync(playerPath, 'utf8') + '\nthis.Stage = Stage; this.autoplay = autoplay;', box);
const s = new box.Stage({ getContext: () => nothing }, JSON.parse(fs.readFileSync(dataPath, 'utf8')));
const states = new Set(), craca = new Set(), sounds = {};
s.sound = id => { sounds[id] = (sounds[id] || 0) + 1; };
s.auto = true;
for (let i = 0; i < 60 * 60 && !s.finished; i++) { s.step(box.autoplay(s)); states.add(s.nara.state); craca.add(s.craca.state); }
console.log(JSON.stringify({ finished: s.finished, time: s.time, hits: s.hits, states: [...states], craca: [...craca], sounds }));
