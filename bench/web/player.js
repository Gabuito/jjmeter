// Trecho jogável. Recebe os assets de qualquer entrega e os coloca no mesmo lugar, com as mesmas regras.
// Passo fixo de 1/60 s: no modo automático, duas entregas mostram a mesma sequência de ações.
'use strict';

const STEP = 1 / 60;
const GRAVITY = 900, JUMP = 318, DASH_SPEED = 260, DASH_TIME = 0.26, CHARGE_TIME = 0.6;

class Animation {
  constructor(sheet) { this.s = sheet; this.total = sheet.durations.reduce((a, b) => a + b, 0) / 1000; this.restart(); }
  restart() { this.t = 0; }
  step() { this.t += STEP; }
  get done() { return !this.s.loop && this.t >= this.total; }
  get frame() {
    let ms = (this.s.loop ? this.t % this.total : Math.min(this.t, this.total - 1e-6)) * 1000;
    for (let i = 0; i < this.s.durations.length; i++) { if (ms < this.s.durations[i]) return i; ms -= this.s.durations[i]; }
    return this.s.durations.length - 1;
  }
}

// Quem joga no modo automático: segue o roteiro do GDD e decide pela posição, não pelo relógio.
function autoplay(g) {
  const n = g.nara, c = g.craca, k = {};
  // Espera parada e dá um tiro comum, para que todas as peças apareçam.
  if (g.time < 2.4) { k.fire = g.time > 1.4 && g.time < 1.47; return k; }
  if ((!g.hits && n.x < c.x - 95) || c.state === 'broken') {
    if (n.x < g.stage.door_x) k.right = true;
    const [low, high] = g.stage.platforms;
    if (n.ground && ((n.x > low.x - 38 && n.x < low.x - 6) || (n.x > low.x + low.width - 14 && n.x < high.x))) k.jump = true;
    if (n.ground && n.x > g.stage.mast.x - 30 && n.x < g.stage.mast.x) k.dash = true;
    return k;
  }
  // Leva um tiro antes de reagir, como no roteiro.
  if (g.hits > 0 && n.state !== 'hurt' && !g.shots.some(s => s.big)) k.fire = !(n.charge > CHARGE_TIME + 0.15 && c.state === 'open');
  return k;
}

class Stage {
  constructor(canvas, data) {
    this.canvas = canvas; this.data = data; this.stage = data.stage;
    canvas.width = 320; canvas.height = 240;
    this.g = canvas.getContext('2d');
    this.keys = {}; this.auto = false; this.running = false; this.audio = null; this.onend = null;
    this.reset();
  }

  async load() {
    if (this.images) return;
    const wanted = {}, d = this.data;
    for (const [k, s] of Object.entries(d.sheets)) wanted[k] = s.src;
    for (const [k, s] of Object.entries(d.layers)) wanted['layer_' + k] = s;
    for (const [k, s] of Object.entries(d.ui)) wanted[k] = s;
    const images = {};
    await Promise.all(Object.entries(wanted).map(async ([k, src]) => {
      const im = new Image(); im.src = src; await im.decode(); images[k] = im;
    }));
    this.images = images;
    this.draw();
  }

  // Precisa ser chamado a partir de um clique, porque o navegador só libera o som assim.
  async loadSound() {
    if (this.audio) return this.audio.resume();
    this.audio = new AudioContext({ sampleRate: 44100 });
    this.sounds = {};
    const decode = async uri => {
      const bin = atob(uri.split(',')[1]), b = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
      return this.audio.decodeAudioData(b.buffer);
    };
    for (const [k, list] of Object.entries(this.data.sounds)) this.sounds[k] = await Promise.all(list.map(decode));
  }

  sound(id) {
    if (!this.audio || !this.sounds?.[id]) return;
    const list = this.sounds[id], src = this.audio.createBufferSource();
    this.turn[id] = (this.turn[id] ?? -1) + 1;
    src.buffer = list[this.turn[id] % list.length];
    src.connect(this.audio.destination); src.start();
  }

  music(on) {
    this.bgm?.stop(); this.bgm = null;
    if (!on || !this.audio || !this.sounds?.bgm) return;
    const gain = this.audio.createGain(); gain.gain.value = 0.6;
    this.bgm = this.audio.createBufferSource();
    this.bgm.buffer = this.sounds.bgm[0]; this.bgm.loop = true;
    this.bgm.connect(gain).connect(this.audio.destination); this.bgm.start();
  }

  reset() {
    const s = this.stage;
    this.time = 0; this.hits = 0; this.turn = {}; this.shots = []; this.effects = []; this.finished = false;
    this.anims = Object.fromEntries(Object.entries(this.data.sheets).map(([k, v]) => [k, new Animation(v)]));
    this.nara = { x: s.start_x, y: s.ground_y, vx: 0, vy: 0, face: 1, ground: true, state: 'idle', timer: 0, charge: 0, oil: 1, foot: null };
    this.craca = { x: s.craca.x, state: 'closed', timer: 0 };
    this.before = {};
  }

  start(auto) { this.stop(); this.reset(); this.auto = auto; this.running = true; this.music(true); this.last = 0; this.left = 0; this.raf = requestAnimationFrame(t => this.tick(t)); }
  stop() { this.running = false; cancelAnimationFrame(this.raf); this.music(false); }

  tick(t) {
    if (!this.running) return;
    this.left += Math.min((t - (this.last || t)) / 1000, 0.1); this.last = t;
    while (this.left >= STEP) { this.step(this.auto ? autoplay(this) : this.keys); this.left -= STEP; }
    this.draw();
    if (this.finished) { this.stop(); this.onend?.(); return; }
    this.raf = requestAnimationFrame(x => this.tick(x));
  }

  set(state) {
    const n = this.nara;
    if (n.state !== state) { n.state = state; this.anims['nara_' + state].restart(); }
  }

  blocked(x, height) {
    const m = this.stage.mast, half = 8;
    return x + half > m.x && x - half < m.x + m.width && this.nara.y - height < m.bottom_y;
  }

  step(k) {
    const n = this.nara, s = this.stage, pressed = id => k[id] && !this.before[id];
    this.time += STEP;
    const speed = Math.min(Math.max(this.data.sheets.nara_run.speed || 120, 60), 200);
    const under = this.blocked(n.x, 48);
    let move = (k.right ? 1 : 0) - (k.left ? 1 : 0);
    n.timer -= STEP;

    if (n.state === 'hurt') {
      n.vx = n.timer > 0.15 ? -110 : 0;
      if (n.timer <= 0) this.set('idle');
    } else if (n.state === 'dash') {
      n.vx = DASH_SPEED * n.face;
      if (n.timer <= 0 && !under) this.set('idle');
    } else {
      if (pressed('dash') && n.ground) { this.set('dash'); n.timer = DASH_TIME; if (move) n.face = move; n.charge = 0; this.sound('sfx_dash'); }
      else {
        if (k.fire) n.charge += STEP;
        else if (n.charge > 0) { this.fire(n.charge >= CHARGE_TIME); n.charge = 0; }
        const aiming = n.charge > 0.12 || n.timer > 0;
        if (aiming && n.ground) move = 0;
        n.vx = move * speed; if (move) n.face = move;
        if (pressed('jump') && n.ground) { n.vy = -JUMP; n.ground = false; this.anims.nara_jump.restart(); this.sound('sfx_jump'); }
        this.set(!n.ground ? 'jump' : aiming ? 'shoot' : move ? 'run' : 'idle');
      }
    }

    const nextX = Math.min(Math.max(n.x + n.vx * STEP, 12), s.door_x);
    if (!this.blocked(nextX, n.state === 'dash' ? s.dash_height : 48) || under) n.x = nextX;
    const from = n.y;
    n.vy += GRAVITY * STEP; n.y += n.vy * STEP; n.ground = false;
    const floors = [s.ground_y, ...s.platforms.filter(p => n.x + 5 > p.x && n.x - 5 < p.x + p.width).map(p => p.y)];
    const floor = Math.min(...floors.filter(f => from <= f + 0.01));
    if (n.vy >= 0 && n.y >= floor) { n.y = floor; n.vy = 0; n.ground = true; }

    const anim = this.anims['nara_' + n.state];
    anim.step();
    if (n.state === 'run' && n.ground) this.footstep(anim); else n.foot = null;
    if (n.charge > 0.12) this.anims.fx_charge.step(); else this.anims.fx_charge.restart();
    this.stepCraca(); this.stepShots();
    this.effects = this.effects.filter(e => (e.anim.step(), !e.anim.done && e.anim.t < e.anim.total));
    if (n.x >= s.door_x && !this.doorAt) this.doorAt = this.time;
    if (n.x < s.door_x) this.doorAt = 0;
    if (this.auto && this.doorAt && this.time > this.doorAt + 1.5) this.finished = true;
    this.before = { ...k };
  }

  footstep(anim) {
    // O som toca no quadro em que a entrega diz que um pé passou a apoiar.
    const s = anim.s, foot = s.support?.[anim.frame] ?? (s.support ? null : anim.frame < s.durations.length / 2 ? 'near' : 'far');
    if (foot && foot !== this.nara.foot) { this.sound('sfx_step'); this.nara.foot = foot; }
  }

  muzzle() {
    const s = this.data.sheets.nara_shoot, m = s.muzzle || [s.anchor[0] + 20, s.anchor[1] - 26];
    return [this.nara.x + (m[0] - s.anchor[0]) * this.nara.face, this.nara.y + m[1] - s.anchor[1]];
  }

  fire(big) {
    const [x, y] = this.muzzle(), id = big ? 'fx_charged_shot' : 'fx_shot';
    this.anims.nara_shoot.restart(); this.nara.timer = 0.25;
    this.shots.push({ x, y, vx: (big ? 240 : 300) * this.nara.face, big, anim: new Animation({ ...this.data.sheets[id], loop: true }), id });
    this.sound(big ? 'sfx_charged_shot' : 'sfx_shot');
  }

  stepCraca() {
    const c = this.craca, n = this.nara, near = Math.abs(n.x - c.x) < this.stage.craca.wake_distance;
    c.timer -= STEP;
    if (c.state === 'closed' && near && c.timer <= 0) { c.state = 'opening'; this.anims.craca_open.restart(); }
    else if (c.state === 'opening') { this.anims.craca_open.step(); if (this.anims.craca_open.done) { c.state = 'open'; c.timer = 0.9; } }
    else if (c.state === 'open' && c.timer <= 0) { c.state = 'spitting'; c.spat = false; this.anims.craca_shoot.restart(); }
    else if (c.state === 'spitting') {
      const a = this.anims.craca_shoot; a.step();
      if (!c.spat && a.t > a.total / 2) { c.spat = true; this.shots.push({ x: c.x - 14, y: this.stage.ground_y - 18, vx: -150, salt: true }); }
      if (a.t >= a.total) { c.state = 'open'; c.timer = 1.6; }
    } else if (c.state === 'broken') this.anims.craca_break.step();
  }

  stepShots() {
    const n = this.nara, c = this.craca;
    this.shots = this.shots.filter(s => {
      s.x += s.vx * STEP; s.anim?.step();
      if (s.salt) {
        const tall = n.state === 'dash' ? this.stage.dash_height : 44;
        if (Math.abs(s.x - n.x) < 9 && s.y < n.y && s.y > n.y - tall && n.state !== 'hurt') {
          this.set('hurt'); n.timer = 0.45; n.charge = 0; n.face = 1; n.oil = Math.max(n.oil - 0.25, 0.25); this.hits++;
          return false;
        }
      } else if (c.state !== 'broken' && Math.abs(s.x - c.x) < 14 && s.y > this.stage.ground_y - 44) {
        if (s.big && ['open', 'spitting'].includes(c.state)) {
          c.state = 'broken'; this.anims.craca_break.restart(); this.sound('sfx_craca_break');
          this.effects.push({ id: 'fx_explosion', x: c.x, y: this.stage.ground_y - 16, anim: new Animation({ ...this.data.sheets.fx_explosion, loop: false }) });
        }
        return false;
      }
      return Math.abs(s.x - n.x) < 340;
    }).filter(s => !s.salt || c.state !== 'broken');
  }

  sprite(id, frame, x, y, face = 1) {
    const s = this.data.sheets[id], w = s.width / s.durations.length, g = this.g;
    g.save(); g.translate(Math.round(x), Math.round(y)); g.scale(face, 1);
    g.drawImage(this.images[id], frame * w, 0, w, s.height, -Math.round(s.anchor[0]), -Math.round(s.anchor[1]), w, s.height);
    g.restore();
  }

  draw() {
    if (!this.images) return;
    const g = this.g, n = this.nara, c = this.craca, s = this.stage;
    const cam = Math.round(Math.min(Math.max(n.x - 130, 0), s.width - 320));
    g.imageSmoothingEnabled = false; g.fillStyle = '#000'; g.fillRect(0, 0, 320, 240);
    for (const k of ['far', 'mid', 'game']) g.drawImage(this.images['layer_' + k], -Math.round(cam * s.parallax[k]), 0);
    const cy = s.ground_y;
    if (c.state === 'closed') this.sprite('craca_open', 0, c.x - cam, cy);
    else if (c.state === 'opening') this.sprite('craca_open', this.anims.craca_open.frame, c.x - cam, cy);
    else if (c.state === 'open') this.sprite('craca_open', this.data.sheets.craca_open.durations.length - 1, c.x - cam, cy);
    else if (c.state === 'spitting') this.sprite('craca_shoot', this.anims.craca_shoot.frame, c.x - cam, cy);
    else if (!this.anims.craca_break.done) this.sprite('craca_break', this.anims.craca_break.frame, c.x - cam, cy);
    this.sprite('nara_' + n.state, this.anims['nara_' + n.state].frame, n.x - cam, n.y, n.face);
    if (n.charge > 0.12) { const [x, y] = this.muzzle(); this.sprite('fx_charge', this.anims.fx_charge.frame, x - cam, y, n.face); }
    for (const p of this.shots) {
      if (p.salt) { g.fillStyle = '#f4f1ea'; g.fillRect(Math.round(p.x - cam) - 2, Math.round(p.y) - 2, 5, 4); }
      else this.sprite(p.id, p.anim.frame, p.x - cam, p.y, Math.sign(p.vx));
    }
    for (const e of this.effects) this.sprite(e.id, e.anim.frame, e.x - cam, e.y);
    this.hud();
  }

  hud() {
    const g = this.g, full = this.images.oil_full, empty = this.images.oil_empty, up = this.data.fill === 'up';
    g.drawImage(empty, 8, 8);
    const w = up ? full.width : Math.round(full.width * this.nara.oil), h = up ? Math.round(full.height * this.nara.oil) : full.height;
    const y = up ? full.height - h : 0;
    if (w && h) g.drawImage(full, 0, y, w, h, 8, 8 + y, w, h);
    ['ui_icon_light', 'ui_icon_dash', 'ui_icon_lens', 'ui_icon_key'].forEach((k, i) => g.drawImage(this.images[k], 320 - 8 - (4 - i) * (this.images[k].width + 3), 8));
  }
}
