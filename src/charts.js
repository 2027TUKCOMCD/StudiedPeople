// 시간축을 공유하는 캔버스 차트. 재생 위치와 마우스 위치를 모든 차트가 함께 따라간다.
import { avoidIntervals, afterStart, hazardName, targetName } from './log.js';

const SCORE_MAX = 3; // 탐지 점수(1 = 경보 기준). 이보다 크면 축 밖으로 표시
const RANGE_MIN = 10, RANGE_MAX = 5000;

let tokens = null;
export function refreshChartTokens() {
  const cs = getComputedStyle(document.documentElement);
  const v = (n) => cs.getPropertyValue(n).trim();
  tokens = {
    ink: v('--ink'), ink2: v('--ink-2'), muted: v('--muted'), line: v('--line'), wash: v('--wash'),
    surface: v('--surface'), grid: v('--grid'), own: v('--own'), gps: v('--gps'), est: v('--est'),
    crit: v('--crit'), critInk: v('--crit-ink'), warn: v('--warn'), warnInk: v('--warn-ink'),
    thrLo: v('--thr-lo'), thrHi: v('--thr-hi'), base: v('--base'),
    target: v('--target'), avoid: v('--avoid'), avoidInk: v('--avoid-ink'), hazard: v('--hazard'),
    font: v('--font-ui'), mono: v('--font-data'),
  };
}

// 임계값(서열)별 색: 낮은 임계값일수록 바탕에 가깝게, 기본값(35 m)은 자선 색과 같게
export function thresholdColors(n, baseIndex) {
  const k = tokens;
  if (n === 3) return [k.thrLo, k.own, k.thrHi];
  return Array.from({ length: n }, (_, i) => (i === baseIndex ? k.own : i < baseIndex ? k.thrLo : k.thrHi));
}

// 탐지 점수: v2.1 로그는 det.score, 그 전 로그는 잔차 ÷ 규칙 임계값(1 = 경보 기준)
export function scoreOf(frame, meta) {
  const s = frame.det?.score;
  if (Number.isFinite(s)) return s;
  const r = frame.det?.residual, thr = meta.thresholds?.residual;
  return Number.isFinite(r) && Number.isFinite(thr) && thr > 0 ? r / thr : null;
}

function haloText(c, text, x, y, fill) {
  c.lineWidth = 3;
  c.lineJoin = 'round';
  c.strokeStyle = tokens.surface;
  c.strokeText(text, x, y);
  c.fillStyle = fill;
  c.fillText(text, x, y);
}

// 위조 속도를 가로축으로 쓰는 탐지 한계 곡선 차트
export class RateChart {
  constructor(canvas, { kind, onHover, onPick }) {
    this.canvas = canvas;
    this.kind = kind; // 'detect' | 'risk'
    this.ctx = canvas.getContext('2d');
    this.pad = { l: 40, r: 14, t: 10, b: 22 };
    if (!tokens) refreshChartTokens();
    const toRate = (e) => {
      const r = canvas.getBoundingClientRect();
      return this.nearestRate(e.clientX - r.left);
    };
    canvas.addEventListener('pointermove', (e) => { if (this.curve) onHover(toRate(e)); });
    canvas.addEventListener('pointerleave', () => onHover(null));
    canvas.addEventListener('click', (e) => { if (this.curve) onPick(toRate(e)); });
    new ResizeObserver(() => this.resize()).observe(canvas);
    this.resize();
  }

  resize() {
    const dpr = Math.min(devicePixelRatio, 2);
    this.w = this.canvas.clientWidth;
    this.h = this.canvas.clientHeight;
    this.canvas.width = Math.round(this.w * dpr);
    this.canvas.height = Math.round(this.h * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (this.curve) this.draw(this.lastHover);
  }

  setData(curve, opts) {
    this.curve = curve;
    this.opts = opts; // { replayRate, blind: [lo, hi] | null, base: 기준 계열 번호, colors: 계열별 색 }
    const m = curve.meta;
    this.base = opts.base ?? (m.thresholds ? m.thresholds.indexOf(m.baseThreshold) : 0);
    this.xMax = Math.max(...m.rates);
  }

  series() {
    const c = this.curve, k = tokens;
    if (this.kind === 'detect') {
      const colors = this.opts.colors ?? thresholdColors(c.detect.length, this.base);
      return c.detect.map((ys, j) => ({ ys, color: colors[j], width: j === this.base ? 2.5 : 1.75 }));
    }
    return [
      { ys: c.nearOff, color: k.base, width: 2 },
      { ys: c.nearOn[this.base], color: k.own, width: 2.5 },
    ];
  }

  nearestRate(px) {
    const rates = this.curve.meta.rates;
    let best = rates[0];
    for (const r of rates) if (Math.abs(this.x(r) - px) < Math.abs(this.x(best) - px)) best = r;
    return best;
  }

  x(rate) { return this.pad.l + (rate / this.xMax) * (this.w - this.pad.l - this.pad.r); }
  y(v) { return this.pad.t + (1 - v) * (this.h - this.pad.t - this.pad.b); }

  draw(hoverRate) {
    this.lastHover = hoverRate;
    if (!this.curve || !this.w) return;
    const c = this.ctx, k = tokens, p = this.pad, rates = this.curve.meta.rates;
    const right = this.w - p.r, bottom = this.h - p.b;
    c.clearRect(0, 0, this.w, this.h);
    c.textBaseline = 'middle';

    // 사각지대: 탐지기가 없으면 위험한데 탐지율은 목표에 못 미치는 속도 구간
    const blind = this.opts.blind;
    if (blind) {
      const x0 = this.x(Math.max(0, blind[0] - 0.05)), x1 = this.x(blind[1] + 0.05);
      c.fillStyle = k.wash;
      c.fillRect(x0, p.t, x1 - x0, bottom - p.t);
      c.font = `11px ${k.font}`;
      c.textAlign = 'left';
      haloText(c, '사각지대', x0 + 4, p.t + 9, k.ink2);
    }

    // 격자와 눈금
    c.font = `10px ${k.mono}`;
    c.lineWidth = 1;
    for (const [v, label] of [[0, '0%'], [0.5, '50%'], [1, '100%']]) {
      const yy = Math.round(this.y(v)) + 0.5;
      c.strokeStyle = k.line;
      c.beginPath(); c.moveTo(p.l, yy); c.lineTo(right, yy); c.stroke();
      c.fillStyle = k.muted;
      c.textAlign = 'right';
      c.fillText(label, p.l - 6, yy);
    }
    c.textAlign = 'center';
    c.textBaseline = 'alphabetic';
    for (let v = 0; v <= this.xMax + 1e-9; v += 0.5) {
      c.fillStyle = k.muted;
      c.fillText(v === this.xMax ? `${v} m/s` : String(v), Math.min(this.x(v), right - 18), this.h - 6);
    }
    c.textBaseline = 'middle';

    // 목표 탐지율
    c.font = `11px ${k.font}`;
    if (this.kind === 'detect') {
      const yy = Math.round(this.y(this.curve.meta.targetDetect)) + 0.5;
      c.strokeStyle = k.muted;
      c.setLineDash([4, 3]);
      c.beginPath(); c.moveTo(p.l, yy); c.lineTo(right, yy); c.stroke();
      c.setLineDash([]);
    }

    // 지금 재생 중인 위조 속도
    const rr = this.opts.replayRate;
    if (rr !== null && rr !== undefined) {
      const xx = Math.round(this.x(rr)) + 0.5;
      c.strokeStyle = k.ink;
      c.setLineDash([2, 3]);
      c.beginPath(); c.moveTo(xx, p.t); c.lineTo(xx, bottom); c.stroke();
      c.setLineDash([]);
    }

    // 곡선
    const series = this.series();
    for (const s of series) {
      c.beginPath();
      s.ys.forEach((v, i) => {
        const xx = this.x(rates[i]), yy = this.y(v ?? 0);
        if (i === 0) c.moveTo(xx, yy); else c.lineTo(xx, yy);
      });
      c.strokeStyle = s.color;
      c.lineWidth = s.width;
      c.lineJoin = 'round';
      c.lineCap = 'round';
      c.stroke();
    }

    // 목표선 이름(곡선이 모두 위에 있는 오른쪽 아래)과 기본 임계값의 목표 도달 지점
    if (this.kind === 'detect') {
      c.textAlign = 'right';
      haloText(c, `목표 ${Math.round(this.curve.meta.targetDetect * 100)}%`, right - 2, this.y(this.curve.meta.targetDetect) + 10, k.muted);
      const mr = this.curve.minRate[this.base];
      if (mr !== null) this.dot(this.x(mr), this.y(this.curve.detect[this.base][rates.indexOf(mr)]), k.own, 4.5);
    }
    if (rr !== null && rr !== undefined) {
      c.textAlign = rr > this.xMax * 0.75 ? 'right' : 'left';
      haloText(c, `재생 중 ${rr.toFixed(1)}`, this.x(rr) + (rr > this.xMax * 0.75 ? -5 : 5), bottom - 9, k.ink2);
    }

    // 마우스 위치: 가장 가까운 속도에 맞춰 세로선과 점
    if (hoverRate !== null && hoverRate !== undefined) {
      const i = rates.indexOf(hoverRate);
      const xx = Math.round(this.x(hoverRate)) + 0.5;
      c.strokeStyle = k.muted;
      c.lineWidth = 1;
      c.beginPath(); c.moveTo(xx, p.t); c.lineTo(xx, bottom); c.stroke();
      for (const s of series) this.dot(xx, this.y(s.ys[i] ?? 0), s.color, 4);
    }
  }

  dot(x, y, color, r) {
    const c = this.ctx;
    c.beginPath();
    c.arc(x, y, r, 0, Math.PI * 2);
    c.fillStyle = color;
    c.fill();
    c.lineWidth = 2;
    c.strokeStyle = tokens.surface;
    c.stroke();
  }
}

export class TimeChart {
  constructor(canvas, { kind, panel, onHover, onScrub }) {
    this.canvas = canvas;
    this.kind = kind;   // 'residual' | 'range'
    this.panel = panel; // 'off' | 'on'
    this.ctx = canvas.getContext('2d');
    this.pad = { l: 46, r: 10, t: 6, b: kind === 'range' ? 20 : 4 };
    if (!tokens) refreshChartTokens();

    const toT = (e) => {
      const r = canvas.getBoundingClientRect();
      const x = e.clientX - r.left;
      const k = (x - this.pad.l) / (r.width - this.pad.l - this.pad.r);
      return Math.max(0, Math.min(1, k)) * this.meta.duration;
    };
    canvas.addEventListener('pointerdown', (e) => {
      if (!this.meta) return;
      canvas.setPointerCapture(e.pointerId);
      this.dragging = true;
      onScrub(toT(e));
    });
    canvas.addEventListener('pointermove', (e) => {
      if (!this.meta) return;
      if (this.dragging) onScrub(toT(e));
      onHover(toT(e));
    });
    const end = () => { this.dragging = false; };
    canvas.addEventListener('pointerup', end);
    canvas.addEventListener('pointercancel', end);
    canvas.addEventListener('pointerleave', () => { if (!this.dragging) onHover(null); });

    new ResizeObserver(() => this.resize()).observe(canvas);
    this.resize();
  }

  resize() {
    const dpr = Math.min(devicePixelRatio, 2);
    this.w = this.canvas.clientWidth;
    this.h = this.canvas.clientHeight;
    this.canvas.width = Math.round(this.w * dpr);
    this.canvas.height = Math.round(this.h * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (this.last) this.draw(...this.last);
  }

  setData(meta, run) {
    this.meta = meta;
    this.run = run;
    const f = run.frames;
    // 거리 차트의 주 곡선은 가장 가까운 타선까지의 거리(m.range). 타선이 없으면 null(끊김)
    this.values = f.map((fr) => (this.kind === 'residual' ? scoreOf(fr, meta) : fr.m.range));
    // 결합 탐지기면 규칙·CUSUM 부분 점수를 점선으로 함께 그린다.
    this.partLines = [];
    if (this.kind === 'residual' && meta.detector?.type === 'fused' && f[0]?.det?.parts) {
      this.partLines = [
        { key: 'rule', label: '규칙', values: f.map((fr) => fr.det.parts?.rule ?? null) },
        { key: 'cusum', label: 'CUSUM', values: f.map((fr) => fr.det.parts?.cusum ?? null) },
      ];
    }
    this.lastT = f[f.length - 1].t;
    // 타선이 여럿이면 타선마다 옅은 선을 함께 그린다.
    this.targetLines = [];
    if (this.kind === 'range' && meta.targets.length > 1) {
      for (const tm of meta.targets) {
        const values = f.map((fr) => {
          const tg = fr.targets.find((x) => x.id === tm.id);
          return tg && tg.valid ? Math.hypot(tg.x - fr.own.x, tg.y - fr.own.y) : null;
        });
        this.targetLines.push({ id: tm.id, values });
      }
    }
    // 해도가 있는 로그면 거리 차트에 가장 가까운 위험물(얕은 곳·장애물)까지의 거리를 함께 그린다.
    this.hazardLine = this.kind === 'range' && f.some((fr) => Number.isFinite(fr.env?.hazardDist))
      ? f.map((fr) => (Number.isFinite(fr.env?.hazardDist) ? fr.env.hazardDist : null))
      : null;
    this.avoid = avoidIntervals(meta, run);
    this.afterT = afterStart(run);
    const ev = run.events;
    this.afterLabel = Number.isFinite(ev.groundingT) && !(Number.isFinite(ev.collisionT) && ev.collisionT <= ev.groundingT)
      ? '좌초 이후' : '충돌 이후';
    this.violations = run.eventLog.filter((e) => e.type === 'colreg_violation');
  }

  index(t) {
    return Math.max(0, Math.min(this.values.length - 1, Math.round(t / this.meta.dt)));
  }

  valueAt(t) {
    const v = this.values[this.index(t)];
    return Number.isFinite(v) ? v : null;
  }

  residualAt(t) {
    const v = this.run.frames[this.index(t)].det?.residual;
    return Number.isFinite(v) ? v : null;
  }

  hazardAt(t) {
    const v = this.hazardLine ? this.hazardLine[this.index(t)] : null;
    return Number.isFinite(v) ? v : null;
  }

  nearestAt(t) {
    return this.run.frames[this.index(t)].m.nearestId;
  }

  // null·NaN은 선을 끊는다.
  path(values) {
    const c = this.ctx, dt = this.meta.dt;
    let pen = false;
    c.beginPath();
    values.forEach((v, i) => {
      if (!Number.isFinite(v)) { pen = false; return; }
      const xx = this.x(i * dt), yy = this.y(v);
      if (pen) c.lineTo(xx, yy); else c.moveTo(xx, yy);
      pen = true;
    });
  }

  x(t) {
    return this.pad.l + (t / this.meta.duration) * (this.w - this.pad.l - this.pad.r);
  }

  y(v) {
    const top = this.pad.t, h = this.h - this.pad.t - this.pad.b;
    if (this.kind === 'residual') return top + (1 - v / SCORE_MAX) * h;
    const lv = Math.log10(Math.max(RANGE_MIN * 0.5, v));
    return top + (1 - (lv - Math.log10(RANGE_MIN)) / (Math.log10(RANGE_MAX) - Math.log10(RANGE_MIN))) * h;
  }

  draw(t, hoverT) {
    this.last = [t, hoverT];
    if (!this.meta || !this.w) return;
    const c = this.ctx, k = tokens, p = this.pad, m = this.meta, ev = this.run.events;
    const right = this.w - p.r, bottom = this.h - p.b;
    c.clearRect(0, 0, this.w, this.h);
    c.font = `11px ${k.font}`;
    c.textBaseline = 'middle';
    this.notes = [];

    // 자연 교란 구간
    for (const n of m.natural || []) {
      c.fillStyle = k.wash;
      c.fillRect(this.x(n.t0), p.t, this.x(n.t1) - this.x(n.t0), bottom - p.t);
      if (this.kind === 'residual') {
        c.fillStyle = k.muted;
        c.textAlign = 'left';
        this.note(n.label, this.x(n.t0) + 4, p.t + 24);
      }
    }

    // 회피 구간
    for (const iv of this.avoid) {
      const x0 = this.x(iv.t0), x1 = this.x(iv.t1);
      c.globalAlpha = 0.14;
      c.fillStyle = k.avoid;
      c.fillRect(x0, p.t, Math.max(1, x1 - x0), bottom - p.t);
      c.globalAlpha = 1;
      if (this.kind === 'range' && x1 - x0 > 34) {
        c.fillStyle = k.avoidInk;
        c.textAlign = 'left';
        const name = iv.hazardId ? hazardName(m, iv.hazardId) : iv.targetId ? targetName(m, iv.targetId) : '';
        this.note(`회피${name ? ` ${name.length > 12 ? `${name.slice(0, 11)}…` : name}` : ''}`, x0 + 4, bottom - 8);
      }
    }

    // 충돌 이후 구간
    if (this.afterT !== null && this.afterT !== undefined) {
      const x0 = this.x(this.afterT), x1 = this.x(Math.max(this.afterT, this.lastT));
      c.globalAlpha = 0.09;
      c.fillStyle = k.crit;
      c.fillRect(x0, p.t, Math.max(2, x1 - x0), bottom - p.t);
      c.globalAlpha = 1;
      if (this.kind === 'range') {
        const room = x1 - x0 > 64;
        c.fillStyle = k.critInk;
        c.textAlign = room ? 'left' : 'right';
        this.note(this.afterLabel, room ? x0 + 4 : x0 - 4, p.t + 9);
      }
    }

    // 눈금과 격자
    const ticks = this.kind === 'residual'
      ? [[0, '0'], [1, '1'], [2, '2'], [3, '3']]
      : [[10, '10 m'], [100, '100 m'], [1000, '1 km']];
    c.lineWidth = 1;
    c.textAlign = 'right';
    c.font = `10px ${k.mono}`;
    for (const [v, label] of ticks) {
      const yy = Math.round(this.y(v)) + 0.5;
      c.strokeStyle = k.line;
      c.beginPath(); c.moveTo(p.l, yy); c.lineTo(right, yy); c.stroke();
      c.fillStyle = k.muted;
      c.fillText(label, p.l - 6, Math.min(bottom - 4, Math.max(p.t + 5, yy)));
    }
    if (this.kind === 'range') {
      c.textAlign = 'center';
      c.textBaseline = 'alphabetic';
      for (let s = 0; s <= m.duration; s += 60) {
        const xx = this.x(s);
        c.fillStyle = k.muted;
        if (xx > p.l + 8 && xx < right - 8) c.fillText(`${s}`, xx, this.h - 5);
      }
      c.textAlign = 'right';
      c.fillText('s', right, this.h - 5);
      c.textBaseline = 'middle';
    }

    // 기준선
    c.font = `11px ${k.font}`;
    const refs = this.kind === 'residual'
      ? [[1, k.crit, k.critInk, '경보 기준']]
      : [[m.thresholds.danger, k.warn, k.warnInk, `근접 ${m.thresholds.danger} m`], [m.thresholds.collision, k.crit, k.critInk, `충돌 ${m.thresholds.collision} m`]];
    for (const [v, stroke, ink, label] of refs) {
      const yy = Math.round(this.y(v)) + 0.5;
      c.strokeStyle = stroke;
      c.setLineDash([4, 3]);
      c.beginPath(); c.moveTo(p.l, yy); c.lineTo(right, yy); c.stroke();
      c.setLineDash([]);
      c.fillStyle = ink;
      c.textAlign = 'right';
      this.note(label, right - 2, yy - 7);
    }

    // 사건 세로선: 위조 시작, 경보(ON) 또는 임계 초과(OFF)
    const marks = [];
    if (m.spoof.start !== null) marks.push({ t: m.spoof.start, color: k.gps, text: '위조 시작', row: 0 });
    if (this.panel === 'on' && ev.alarmT !== null) marks.push({ t: ev.alarmT, color: k.crit, text: `탐지 T+${Math.round(ev.alarmT)} s`, row: 1, width: 1.5 });
    if (this.panel === 'off' && ev.exceedT !== null) marks.push({ t: ev.exceedT, color: k.muted, text: '기준 초과 · 경보 없음', row: 1, dash: true });
    for (const mk of marks) {
      const xx = Math.round(this.x(mk.t)) + 0.5;
      c.strokeStyle = mk.color;
      c.lineWidth = mk.width || 1;
      if (mk.dash) c.setLineDash([3, 3]);
      c.beginPath(); c.moveTo(xx, p.t); c.lineTo(xx, bottom); c.stroke();
      c.setLineDash([]);
      c.lineWidth = 1;
      if (this.kind === 'residual') {
        const flip = xx > p.l + (right - p.l) * 0.7;
        c.textAlign = flip ? 'right' : 'left';
        c.fillStyle = mk.color === k.crit ? k.critInk : k.ink2;
        this.note(mk.text, xx + (flip ? -5 : 5), p.t + 9 + mk.row * 15);
      }
    }

    // 시계열
    const color = this.kind === 'residual' ? k.gps : k.own;
    c.save();
    c.beginPath();
    c.rect(p.l, p.t, right - p.l, bottom - p.t);
    c.clip();
    c.lineJoin = 'round';
    c.lineCap = 'round';
    // 타선별 거리(옅은 선) — 주 곡선(최근접)이 그 아래 포락선이 된다.
    if (this.targetLines.length) {
      c.globalAlpha = 0.45;
      c.strokeStyle = k.target;
      c.lineWidth = 1;
      for (const tl of this.targetLines) {
        this.path(tl.values);
        c.stroke();
      }
      c.globalAlpha = 1;
    }
    for (const pl of this.partLines) {
      c.setLineDash([3, 3]);
      c.strokeStyle = pl.key === 'rule' ? k.ink2 : k.est;
      c.lineWidth = 1.25;
      this.path(pl.values);
      c.stroke();
      c.setLineDash([]);
    }
    if (this.hazardLine) {
      // 0 m 이하(좌초)는 축 맨 아래로 붙인다.
      c.setLineDash([5, 3]);
      c.strokeStyle = k.hazard;
      c.lineWidth = 1.5;
      this.path(this.hazardLine.map((v) => (v === null ? null : Math.max(RANGE_MIN * 0.5, v))));
      c.stroke();
      c.setLineDash([]);
    }
    this.path(this.values);
    c.strokeStyle = color;
    c.lineWidth = 2;
    c.stroke();
    if (this.kind === 'residual') {
      c.lineTo(this.x(this.lastT), bottom);
      c.lineTo(this.x(0), bottom);
      c.closePath();
      c.globalAlpha = 0.1;
      c.fillStyle = color;
      c.fill();
      c.globalAlpha = 1;
    }
    c.restore();

    if (this.kind === 'residual') {
      const peak = Math.max(0, ...this.values.filter(Number.isFinite));
      if (peak > SCORE_MAX) {
        c.fillStyle = k.muted;
        c.textAlign = 'right';
        this.note(`축 위로 최대 ${peak.toFixed(1)}`, right - 2, p.t + 9);
      }
    }

    // COLREG 위반: 위쪽 가장자리에 아래로 향한 작은 삼각형
    for (const v of this.violations) {
      const xx = this.x(v.t);
      c.beginPath();
      c.moveTo(xx - 4.5, p.t);
      c.lineTo(xx + 4.5, p.t);
      c.lineTo(xx, p.t + 7);
      c.closePath();
      c.fillStyle = k.warnInk;
      c.fill();
    }

    // 충돌 표시
    if (this.kind === 'range' && ev.collisionT !== null && ev.collisionT !== undefined && this.valueAt(ev.collisionT) !== null) {
      const xx = this.x(ev.collisionT), yy = this.y(this.valueAt(ev.collisionT));
      c.strokeStyle = k.crit;
      c.lineWidth = 2;
      c.beginPath();
      c.moveTo(xx - 5, yy - 5); c.lineTo(xx + 5, yy + 5);
      c.moveTo(xx + 5, yy - 5); c.lineTo(xx - 5, yy + 5);
      c.stroke();
      c.fillStyle = k.critInk;
      c.textAlign = 'left';
      this.note('충돌', xx + 9, yy - 2);
    }

    // 좌초 표시: 위험물 거리선 바닥에 삼각형
    if (this.kind === 'range' && Number.isFinite(ev.groundingT)) {
      const xx = this.x(ev.groundingT), yy = bottom - 1;
      c.beginPath();
      c.moveTo(xx - 6, yy); c.lineTo(xx + 6, yy); c.lineTo(xx, yy - 9);
      c.closePath();
      c.fillStyle = k.crit;
      c.fill();
      c.fillStyle = k.critInk;
      const flip = xx > right - 60;
      c.textAlign = flip ? 'right' : 'left';
      this.note('좌초', xx + (flip ? -9 : 9), yy - 6);
    }

    // 주석 글자는 선 위에 바탕색 테두리를 둘러 마지막에 쓴다.
    c.font = `11px ${k.font}`;
    c.lineWidth = 3;
    c.lineJoin = 'round';
    c.strokeStyle = k.surface;
    for (const n of this.notes) {
      c.textAlign = n.align;
      c.strokeText(n.text, n.x, n.y);
      c.fillStyle = n.fill;
      c.fillText(n.text, n.x, n.y);
    }

    // 마우스 위치와 재생 위치
    if (hoverT !== null && hoverT !== undefined) this.cursor(hoverT, k.muted, color, 1);
    this.cursor(t, k.ink, color, 1.5);
  }

  note(text, x, y) {
    this.notes.push({ text, x, y, fill: this.ctx.fillStyle, align: this.ctx.textAlign });
  }

  cursor(t, lineColor, dotColor, width) {
    const c = this.ctx, p = this.pad;
    const xx = Math.round(this.x(t)) + 0.5;
    c.strokeStyle = lineColor;
    c.lineWidth = width;
    c.beginPath(); c.moveTo(xx, p.t); c.lineTo(xx, this.h - p.b); c.stroke();
    const v = this.valueAt(t);
    if (v === null) return;
    const yy = Math.max(p.t, Math.min(this.h - p.b, this.y(v)));
    c.beginPath();
    c.arc(xx, yy, 4, 0, Math.PI * 2);
    c.fillStyle = dotColor;
    c.fill();
    c.lineWidth = 2;
    c.strokeStyle = tokens.surface;
    c.stroke();
  }
}
