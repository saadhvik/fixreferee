/** The dots. Each one stands for a fixed number of real trips. Missed trips fall and pile up on the floor. */
const HOME = 0, FALLING = 1, RESTING = 2, RISING = 3;
export type Box = { x: number; y: number; w: number; h: number };

export class Field {
  private ctx: CanvasRenderingContext2D;
  private masks: Uint8Array = new Uint8Array();
  private off = 0;
  private x = new Float32Array(); private y = new Float32Array();
  private vx = new Float32Array(); private vy = new Float32Array();
  private hx = new Float32Array(); private hy = new Float32Array();
  private px = new Float32Array(); private py = new Float32Array();
  private wait = new Float32Array(); private state = new Uint8Array(); private col = new Int16Array();
  private r = 3; private gap = 6.5; private w = 0; private h = 0; private floor = 0; private room = 0; private box: Box = { x: 0, y: 0, w: 1, h: 1 };
  private raf = 0; private last = 0; private pointer: { x: number; y: number } | null = null;
  color = "#ffffff";
  still = false; // prefers-reduced-motion

  constructor(private canvas: HTMLCanvasElement) {
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("No canvas");
    this.ctx = ctx;
  }

  get radius() { return this.r; }

  setDots(masks: Uint8Array, off: number, intro: boolean) {
    const same = masks.length === this.masks.length;
    const n = masks.length;
    this.masks = masks; this.off = off;
    if (!same) {
      const keep = Math.min(n, this.x.length);
      const grow = (a: Float32Array) => { const b = new Float32Array(n); b.set(a.subarray(0, keep)); return b; };
      this.x = grow(this.x); this.y = grow(this.y); this.vx = grow(this.vx); this.vy = grow(this.vy);
      this.hx = new Float32Array(n); this.hy = new Float32Array(n); this.px = grow(this.px); this.py = grow(this.py);
      this.wait = new Float32Array(n);
      const s = new Uint8Array(n); s.set(this.state.subarray(0, keep)); this.state = s;
      const c = new Int16Array(n).fill(-1); c.set(this.col.subarray(0, keep)); this.col = c;
      for (let i = keep; i < n; i++) { this.x[i] = Math.random() * this.w; this.y[i] = this.floor; this.state[i] = RISING; }
    }
    this.homes();
    if (intro && !this.still) {
      for (let i = 0; i < n; i++) {
        this.x[i] = this.hx[i]! + (Math.random() - 0.5) * 60; this.y[i] = this.floor + Math.random() * 40;
        this.vx[i] = 0; this.vy[i] = 0; this.state[i] = RISING;
        this.wait[i] = 0.1 + (this.hx[i]! / Math.max(1, this.w)) * 0.45 + Math.random() * 0.25;
      }
    }
    this.sort();
  }

  setOff(off: number) { if (off !== this.off) { this.off = off; this.sort(); } }

  /** `room` is the clear height above the floor. A taller pile sinks below the edge, so it never covers the words. */
  resize(w: number, h: number, box: Box, floor: number, room: number) {
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    this.w = w; this.h = h; this.box = box; this.floor = floor; this.room = room;
    this.canvas.width = Math.round(w * dpr); this.canvas.height = Math.round(h * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.homes(); this.pile(true);
    for (let i = 0; i < this.x.length; i++) {
      if (this.state[i] === HOME) { this.x[i] = this.hx[i]!; this.y[i] = this.hy[i]!; }
      if (this.state[i] === RESTING) { this.x[i] = this.px[i]!; this.y[i] = this.py[i]!; }
    }
    this.wake();
  }

  touch(p: { x: number; y: number } | null) { this.pointer = p; if (!this.still) this.wake(); }
  stop() { cancelAnimationFrame(this.raf); this.raf = 0; }

  private homes() {
    const n = this.masks.length; if (!n) return;
    const { x, y, w, h } = this.box;
    let cols = Math.max(1, Math.round(Math.sqrt((n * w) / Math.max(1, h))));
    while (Math.ceil(n / cols) * (w / cols) > h && cols < n) cols++;
    const s = w / cols;
    this.r = Math.max(1.1, Math.min(6, s * 0.36)); this.gap = this.r * 2.02;
    for (let i = 0; i < n; i++) { this.hx[i] = x + (i % cols) * s + s / 2; this.hy[i] = y + Math.floor(i / cols) * s + s / 2; }
  }

  private sort() {
    let slot = 0;
    for (let i = 0; i < this.masks.length; i++) {
      const missed = (this.masks[i]! & this.off) !== 0;
      const down = this.state[i] === FALLING || this.state[i] === RESTING;
      if (missed && !down) {
        this.state[i] = FALLING; this.col[i] = -1; this.wait[i] = Math.random() * 0.55 + (this.hy[i]! - this.box.y) / Math.max(1, this.box.h) * -0.2 + 0.2;
        this.vx[i] = (Math.random() - 0.5) * 60; this.vy[i] = 0;
      } else if (!missed && down) { this.state[i] = RISING; this.col[i] = -1; this.wait[i] = (slot++ % 400) / 1100 + Math.random() * 0.15; this.vx[i] = 0; this.vy[i] = 0; }
    }
    this.pile(false);
    if (this.still) this.settle();
    this.wake();
  }

  /** Where each fallen dot comes to rest: the lowest of a few spots near where it fell. */
  private pile(fresh: boolean) {
    const cols = Math.max(1, Math.floor(this.w / this.gap)); const height = new Uint16Array(cols);
    const put = (i: number, c: number) => { this.col[i] = c; this.px[i] = (c + 0.5) * (this.w / cols); this.py[i] = this.floor - this.r - height[c]!++ * this.gap * 0.94; };
    const down = (i: number) => this.state[i] === FALLING || this.state[i] === RESTING;
    if (!fresh) for (let i = 0; i < this.x.length; i++) if (down(i) && this.col[i]! >= 0 && this.col[i]! < cols) put(i, this.col[i]!);
    for (let i = 0; i < this.x.length; i++) {
      if (!down(i) || (!fresh && this.col[i]! >= 0)) continue;
      const near = Math.floor(((this.hx[i]! - this.box.x) / Math.max(1, this.box.w)) * cols); // The pile uses the whole floor.
      let best = Math.min(cols - 1, Math.max(0, near));
      for (let k = 0; k < 5; k++) { const c = Math.min(cols - 1, Math.max(0, near + Math.round((Math.random() - 0.5) * 34))); if (height[c]! < height[best]!) best = c; }
      put(i, best);
    }
    let tall = 0; for (const n of height) tall = Math.max(tall, n);
    const sink = Math.max(0, tall * this.gap * 0.94 + this.r - this.room);
    if (sink) for (let i = 0; i < this.x.length; i++) if (down(i)) this.py[i] = this.py[i]! + sink;
  }

  private settle() {
    for (let i = 0; i < this.x.length; i++) {
      const down = this.state[i] === FALLING || this.state[i] === RESTING;
      this.x[i] = down ? this.px[i]! : this.hx[i]!; this.y[i] = down ? this.py[i]! : this.hy[i]!;
      this.vx[i] = 0; this.vy[i] = 0; this.state[i] = down ? RESTING : HOME;
    }
  }

  private wake() { if (!this.raf) { this.last = performance.now(); this.raf = requestAnimationFrame(this.tick); } }

  private tick = (now: number) => {
    const dt = Math.min(0.032, Math.max(0.001, (now - this.last) / 1000)); this.last = now;
    const moving = this.still ? false : this.step(dt);
    this.draw();
    this.raf = moving ? requestAnimationFrame(this.tick) : 0;
  };

  private step(dt: number): boolean {
    let busy = false; const p = this.pointer; const reach = 70;
    for (let i = 0; i < this.x.length; i++) {
      const s = this.state[i]!;
      if (this.wait[i]! > 0) { this.wait[i] = this.wait[i]! - dt; busy = true; continue; }
      if (s === FALLING) {
        busy = true;
        this.vy[i] = this.vy[i]! + 2300 * dt;
        this.vx[i] = this.vx[i]! + ((this.px[i]! - this.x[i]!) * 26 - this.vx[i]! * 6) * dt;
        this.x[i] = this.x[i]! + this.vx[i]! * dt; this.y[i] = this.y[i]! + this.vy[i]! * dt;
        if (this.y[i]! >= this.py[i]!) {
          this.y[i] = this.py[i]!;
          if (this.vy[i]! > 170) this.vy[i] = -this.vy[i]! * 0.24;
          else { this.x[i] = this.px[i]!; this.vx[i] = 0; this.vy[i] = 0; this.state[i] = RESTING; }
        }
        continue;
      }
      const tx = s === RESTING ? this.px[i]! : this.hx[i]!; const ty = s === RESTING ? this.py[i]! : this.hy[i]!;
      let ax = 0, ay = 0;
      if (p && s === HOME) {
        const dx = this.x[i]! - p.x, dy = this.y[i]! - p.y, d2 = dx * dx + dy * dy;
        if (d2 < reach * reach) { const d = Math.sqrt(d2) || 1; const f = (1 - d / reach) * 2600; ax = (dx / d) * f; ay = (dy / d) * f; }
      }
      const gx = tx - this.x[i]!, gy = ty - this.y[i]!;
      if (!ax && !ay && Math.abs(gx) < 0.05 && Math.abs(gy) < 0.05 && Math.abs(this.vx[i]!) < 2 && Math.abs(this.vy[i]!) < 2) {
        if (gx || gy) { this.x[i] = tx; this.y[i] = ty; } this.vx[i] = 0; this.vy[i] = 0; if (s === RISING) this.state[i] = HOME; continue;
      }
      busy = true;
      const k = s === RISING ? 95 : 190, c = s === RISING ? 17 : 22;
      this.vx[i] = this.vx[i]! + (gx * k - this.vx[i]! * c + ax) * dt; this.vy[i] = this.vy[i]! + (gy * k - this.vy[i]! * c + ay) * dt;
      this.x[i] = this.x[i]! + this.vx[i]! * dt; this.y[i] = this.y[i]! + this.vy[i]! * dt;
    }
    return busy;
  }

  /** Each dot is the round end of a line with no length. Measured on a slowed-down phone, that takes a quarter of the time of 4,000 circles. */
  private draw() {
    const { ctx } = this;
    ctx.clearRect(0, 0, this.w, this.h);
    ctx.strokeStyle = this.color; ctx.lineCap = "round";
    // The place each missing dot left stays faintly visible, so you can see what the report lost.
    ctx.globalAlpha = 0.34; ctx.lineWidth = this.r * 1.1; ctx.beginPath();
    for (let i = 0; i < this.x.length; i++) if (this.state[i] === FALLING || this.state[i] === RESTING) { ctx.moveTo(this.hx[i]!, this.hy[i]!); ctx.lineTo(this.hx[i]!, this.hy[i]! + 0.01); }
    ctx.stroke();
    ctx.globalAlpha = 1; ctx.lineWidth = this.r * 2; ctx.beginPath();
    for (let i = 0; i < this.x.length; i++) { const x = this.x[i]!, y = this.y[i]!; ctx.moveTo(x, y); ctx.lineTo(x, y + 0.01); }
    ctx.stroke();
  }
}
