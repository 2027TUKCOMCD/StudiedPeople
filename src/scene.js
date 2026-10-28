// Three.js 해역 장면. 패널 하나가 실행(run) 하나를 그린다.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
import { Line2 } from 'three/addons/lines/Line2.js';
import { LineSegments2 } from 'three/addons/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/addons/lines/LineSegmentsGeometry.js';
import { LineMaterial } from 'three/addons/lines/LineMaterial.js';
import { LineGeometry } from 'three/addons/lines/LineGeometry.js';
import { ENCOUNTER_LABELS, collisionEvent, groundingEvent, hazardName, targetName } from './log.js';
import { buildChart } from './chart3d.js';

const SHIP_SCALE = 3;          // 40 m급 선박을 120 m로 키워 표시
const HULL_L = 40 * SHIP_SCALE;
const HULL_B = 8 * SHIP_SCALE;
const ALARM_PULSE_S = 14;      // 경보 후 펄스를 보여 주는 시간
const DAMAGE_ROLL = 0.24;      // 충돌 후 기울어지는 각(rad, 약 14°)
const DAMAGE_RAMP_S = 8;       // 그 각까지 기우는 데 걸리는 시간
const AGROUND_ROLL = 0.14;     // 좌초 뒤 기울기(rad, 약 8°)
const AGROUND_PITCH = 0.05;    // 좌초 뒤 선수가 들리는 각(rad, 약 3°)
const AVOID_ARROW_L = 560;     // 회피 침로 화살표 길이(m)
const KN = 1.943844;
// 안개는 카메라가 보는 지점(목표점) 너머부터 짙어진다. 확대·축소해도 보는 곳은 흐려지지 않게
// 목표점까지 거리에 더해 둔다(고정 거리로 두면 멀리서 볼 때 장면 전체가 하늘색으로 묻힌다).
const FOG_NEAR = 3000, FOG_FAR = 16000;

// 시뮬레이터 좌표(x=동, y=북) → three 좌표(x=동, y=위, z=남)
const toWorld = (x, y, h = 0) => new THREE.Vector3(x, h, -y);

export function readTokens() {
  const cs = getComputedStyle(document.documentElement);
  const c = (name) => new THREE.Color(cs.getPropertyValue(name).trim() || '#888');
  return {
    sea: c('--sea'), sky: c('--sky'), grid: c('--grid'), gridMajor: c('--grid-major'),
    own: c('--own'), gps: c('--gps'), est: c('--est'), target: c('--target'),
    route: c('--route'), crit: c('--crit'), warn: c('--warn'), muted: c('--muted'), avoid: c('--avoid'),
  };
}

function hullGeometry() {
  const L = HULL_L, B = HULL_B;
  const s = new THREE.Shape();
  s.moveTo(-B / 2, -L / 2);
  s.lineTo(B / 2, -L / 2);
  s.lineTo(B / 2, L * 0.12);
  s.quadraticCurveTo(B / 2, L * 0.36, 0, L / 2);
  s.quadraticCurveTo(-B / 2, L * 0.36, -B / 2, L * 0.12);
  s.closePath();
  const g = new THREE.ExtrudeGeometry(s, { depth: 9, bevelEnabled: false });
  g.rotateX(-Math.PI / 2); // 선수(+y)가 북쪽(-z), 압출 방향이 위쪽
  return g;
}

// 바다에 눕힌 화살표(+y가 앞). 회피 침로 표시용
function arrowGeometry(len) {
  const s = new THREE.Shape();
  const w = 11, hw = 40, hl = 120;
  s.moveTo(-w, 70);
  s.lineTo(w, 70);
  s.lineTo(w, len - hl);
  s.lineTo(hw, len - hl);
  s.lineTo(0, len);
  s.lineTo(-hw, len - hl);
  s.lineTo(-w, len - hl);
  s.closePath();
  const g = new THREE.ShapeGeometry(s);
  g.rotateX(-Math.PI / 2);
  return g;
}

const HULL = hullGeometry();
const BRIDGE = new THREE.BoxGeometry(HULL_B * 0.7, 14, HULL_L * 0.2).translate(0, 16, HULL_L * 0.24);
const SHARED = new Set([HULL, BRIDGE]);

function makeShip(color, { ghost = false } = {}) {
  const group = new THREE.Group();
  const mat = ghost
    ? new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.28, depthWrite: false })
    : new THREE.MeshStandardMaterial({ color, roughness: 0.65, metalness: 0.05, flatShading: true });
  group.add(new THREE.Mesh(HULL, mat));
  if (ghost) {
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(HULL), new THREE.LineBasicMaterial({ color }));
    group.add(edges);
  } else {
    group.add(new THREE.Mesh(BRIDGE, mat));
  }
  group.userData.materials = [...new Set(group.children.map((m) => m.material))];
  return group;
}

function lineMaterial(color, width, dashed) {
  return new LineMaterial({ color, linewidth: width, dashed, dashSize: 30, gapSize: 22, transparent: true });
}

function makeTrail(points, color, width, { dashed = false, height = 2 } = {}) {
  const pos = [];
  for (const [x, y] of points) pos.push(x, height, -y);
  if (pos.length < 6) pos.push(...pos.slice(0, 3)); // 점 하나면 길이 0 선분
  const geo = new LineGeometry();
  geo.setPositions(pos);
  const line = new Line2(geo, lineMaterial(color, width, dashed));
  if (dashed) line.computeLineDistances();
  line.frustumCulled = false;
  return line;
}

// 선분 묶음(끊긴 항적용). segs = [[x0, y0, x1, y1], ...]
function makeSegTrail(segs, color, width, { dashed = false, height = 2 } = {}) {
  if (!segs.length) return null;
  const pos = [];
  for (const [x0, y0, x1, y1] of segs) pos.push(x0, height, -y0, x1, height, -y1);
  const geo = new LineSegmentsGeometry();
  geo.setPositions(pos);
  const line = new LineSegments2(geo, lineMaterial(color, width, dashed));
  if (dashed) line.computeLineDistances();
  line.frustumCulled = false;
  return line;
}

function flatRing(inner, outer, color, opacity = 1) {
  const geo = new THREE.RingGeometry(inner, outer, 128);
  geo.rotateX(-Math.PI / 2);
  const mat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false });
  return new THREE.Mesh(geo, mat);
}

// CSS2DRenderer가 바깥 요소의 transform을 덮어쓰므로, 위치 보정은 안쪽 요소에 준다.
// 글자는 로그(외부 파일)에서 올 수 있으므로 textContent로만 넣는다.
function tag(text, colorVar, { cls = '', side = 'up' } = {}) {
  const wrap = document.createElement('div');
  const el = document.createElement('div');
  el.className = `tag ${side} ${cls}`.trim();
  if (colorVar) {
    const dot = document.createElement('i');
    dot.style.background = `var(${colorVar})`;
    el.appendChild(dot);
  }
  const label = document.createElement('span');
  label.textContent = text;
  el.appendChild(label);
  wrap.appendChild(el);
  const obj = new CSS2DObject(wrap);
  obj.userData.el = el;
  obj.userData.label = label;
  obj.userData.text = text;
  return obj;
}

function setTagText(obj, text) {
  if (obj.userData.text === text) return;
  obj.userData.text = text;
  obj.userData.label.textContent = text;
}

function disposeGroup(group) {
  group.traverse((obj) => {
    if (obj.isCSS2DObject) obj.element.remove();
    if (obj.geometry && !SHARED.has(obj.geometry)) obj.geometry.dispose();
    if (obj.material) {
      if (obj.material.map) obj.material.map.dispose();
      obj.material.dispose();
    }
  });
  group.clear();
}

const lerp = (a, b, k) => a + (b - a) * k;
const lerpHdg = (a, b, k) => a + ((((b - a + 540) % 360) - 180) * k);
const pad3 = (d) => String(Math.round(((d % 360) + 360) % 360) % 360).padStart(3, '0');
const fmtM = (v) => (v >= 1000 ? `${(v / 1000).toFixed(2)} km` : `${Math.round(v)} m`);

export class Panel {
  constructor(container, kind) {
    this.kind = kind; // 'off' | 'on'
    this.container = container;
    this.tokens = readTokens();
    this.dirty = true;
    this.reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

    // 해면 근처 층(바다·수심 음영·수심선·조류 화살표)이 1 m 안쪽으로 겹쳐 있어,
    // 멀리서 보면 일반 깊이 버퍼로는 정밀도가 모자라 깜박인다(z-fighting). 로그 깊이 버퍼로 막는다.
    this.renderer = new THREE.WebGLRenderer({ antialias: true, logarithmicDepthBuffer: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    container.prepend(this.renderer.domElement);

    this.labelRenderer = new CSS2DRenderer();
    this.labelRenderer.domElement.className = 'labels';
    container.appendChild(this.labelRenderer.domElement);

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(38, 1, 10, 60000);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.maxPolarAngle = Math.PI * 0.47;
    this.controls.minDistance = 300;
    this.controls.maxDistance = 14000;
    this.controls.addEventListener('change', () => { this.dirty = true; });

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x667788, 1.6));
    const sun = new THREE.DirectionalLight(0xffffff, 1.4);
    sun.position.set(-1200, 2400, 900);
    this.scene.add(sun);

    this.water = new THREE.Mesh(
      new THREE.PlaneGeometry(100000, 100000).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: this.tokens.sea }),
    );
    this.water.position.y = -1;
    this.scene.add(this.water);
    this.grid = this.buildGrid();
    this.scene.add(this.grid);

    this.chart = new THREE.Group();     // 해도(수심·육지·암초·부표·조류). 환경이 바뀔 때만 다시 만든다
    this.scene.add(this.chart);
    this.dynamic = new THREE.Group();
    this.scene.add(this.dynamic);

    new ResizeObserver(() => this.resize()).observe(container);
    this.resize();
    this.applyTheme();
  }

  buildGrid() {
    const minor = [], major = [];
    const ext = 6000;
    for (let v = -ext; v <= ext; v += 250) {
      const arr = v % 1000 === 0 ? major : minor;
      arr.push(v, 0, -ext, v, 0, ext, -ext, 0, v, ext, 0, v);
    }
    const g = new THREE.Group();
    const mk = (arr) => {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(arr, 3));
      return new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ transparent: true }));
    };
    g.userData.minor = mk(minor);
    g.userData.major = mk(major);
    g.add(g.userData.minor, g.userData.major);
    return g;
  }

  applyTheme() {
    const k = (this.tokens = readTokens());
    this.scene.background = k.sky;
    this.scene.fog = new THREE.Fog(k.sky, FOG_NEAR, FOG_FAR);
    this.water.material.color.copy(k.sea);
    this.grid.userData.minor.material.color.copy(k.grid);
    this.grid.userData.major.material.color.copy(k.gridMajor);
    if (this.objs) this.colorObjects();
    if (this.chartEnv) this.buildChart(this.chartEnv);
    this.dirty = true;
  }

  // 해도는 색을 텍스처에 구워 두므로 테마가 바뀌면 다시 만든다. 해도가 있으면 격자는 옅게
  buildChart(env) {
    disposeGroup(this.chart);
    this.chartEnv = env ?? null;
    if (env) this.chart.add(buildChart(env));
    this.chartTags = this.chart.children[0]?.userData.tags ?? {};
    const faint = this.chart.children.length > 0;
    this.grid.userData.minor.material.opacity = faint ? 0.25 : 1;
    this.grid.userData.major.material.opacity = faint ? 0.4 : 1;
  }

  colorObjects() {
    const k = this.tokens, o = this.objs;
    this.damaged = { own: k.own.clone().lerp(k.crit, 0.72), target: k.target.clone().lerp(k.crit, 0.62) };
    const paint = (group, color) => group.userData.materials.forEach((m) => m.color.copy(color));
    paint(o.own, o.ownHit ? this.damaged.own : k.own);
    paint(o.gpsShip, k.gps);
    o.ownTrail.material.color.copy(k.own);
    o.gpsTrail.material.color.copy(k.gps);
    o.route.material.color.copy(k.route);
    o.link.material.color.copy(k.gps);
    o.pulse.material.color.copy(k.crit);
    o.avoidArrow.material.color.copy(k.avoid);
    o.threatRing.material.color.copy(k.avoid);
    if (o.ownDrift) o.ownDrift.material.color.copy(k.crit);
    for (const mk of [o.impact, o.aground]) {
      if (mk) mk.traverse((m) => { if (m.material && m.material.color) m.material.color.copy(k.crit); });
    }
    for (const tr of o.targets) {
      paint(tr.hull, tr.hit ? this.damaged.target : k.target);
      if (tr.trail) tr.trail.material.color.copy(k.target);
      if (tr.drift) tr.drift.material.color.copy(k.crit);
    }
    if (o.est) {
      o.est.material.color.copy(k.est);
      o.estTrail.material.color.copy(k.est);
    }
  }

  setData(meta, run) {
    this.meta = meta;
    this.run = run;
    this.frames = run.frames;
    const f = this.frames, n = f.length, k = this.tokens;
    this.clearDynamic();
    if ((meta.environment ?? null) !== this.chartEnv) this.buildChart(meta.environment);
    this.col = collisionEvent(meta, run);
    this.gr = groundingEvent(meta, run);
    // 충돌·좌초 중 이른 쪽. 이 뒤의 항적은 '사고 후 표류'로 따로 그린다.
    const stops = [this.col, this.gr].filter(Boolean).map((e) => e.t);
    this.stopT = stops.length ? Math.min(...stops) : null;
    const ic = this.stopT !== null ? Math.max(0, Math.min(n - 1, Math.round(this.stopT / meta.dt))) : n - 1;
    this.ic = ic;

    const o = { targets: [] };
    o.route = makeTrail(meta.route, k.route, 1.5, { dashed: true, height: 1 });
    o.route.material.dashSize = 60;
    o.route.material.gapSize = 40;
    o.ownTrail = makeTrail(f.slice(0, ic + 1).map((r) => [r.own.x, r.own.y]), k.own, 3, { height: 3 });
    if (this.stopT !== null && ic < n - 1) {
      o.ownDrift = makeTrail(f.slice(ic).map((r) => [r.own.x, r.own.y]), k.crit, 2.5, { dashed: true, height: 3.2 });
      o.ownDrift.material.dashSize = 14;
      o.ownDrift.material.gapSize = 10;
    }
    o.gpsTrail = makeTrail(f.map((r) => [r.gps.x, r.gps.y]), k.gps, 2, { dashed: true, height: 2.5 });
    o.gpsTrail.material.opacity = 0.85;
    o.own = makeShip(k.own);
    o.own.rotation.order = 'YXZ';   // 침로 → 선수 들림 → 기울기 순서(좌초 표현)
    o.gpsShip = makeShip(k.gps, { ghost: true });

    o.link = new Line2(new LineGeometry().setPositions([0, 6, 0, 0, 6, 1]),
      new LineMaterial({ color: k.gps, linewidth: 1.5, transparent: true, opacity: 0.7 }));
    o.link.frustumCulled = false;

    o.danger = flatRing(meta.thresholds.danger - 4, meta.thresholds.danger, k.muted, 0.5);
    o.pulse = flatRing(0.94, 1, k.crit, 0);
    o.threatRing = flatRing(96, 104, k.avoid, 0.9);
    o.threatRing.visible = false;

    o.avoidArrow = new THREE.Mesh(arrowGeometry(AVOID_ARROW_L),
      new THREE.MeshBasicMaterial({ color: k.avoid, transparent: true, opacity: 0.9, depthWrite: false, side: THREE.DoubleSide }));
    o.avoidArrow.visible = false;
    o.avoidTag = tag('회피 침로', '--avoid', { cls: 'avoid' });
    o.avoidTag.position.set(0, 10, -AVOID_ARROW_L - 10);
    o.avoidArrow.add(o.avoidTag);

    o.ownTag = tag('자선', '--own');
    o.gpsTag = tag('GPS', '--gps', { side: 'right' });
    o.own.add(o.ownTag);
    o.gpsShip.add(o.gpsTag);
    [o.ownTag, o.gpsTag].forEach((t) => t.position.set(0, 40, 0));

    this.dynamic.add(o.route, o.gpsTrail, o.ownTrail, o.own, o.gpsShip, o.link, o.danger, o.pulse, o.threatRing, o.avoidArrow);
    if (o.ownDrift) this.dynamic.add(o.ownDrift);

    this.buildTargets(o, meta, f, ic);
    if (this.col) this.buildImpact(o, meta);
    if (this.gr) this.buildAground(o, meta);

    // 추측항법 추정은 경보 뒤 항법에 쓰일 때부터 보여 준다.
    if (this.kind === 'on' && run.events.alarmT !== null && run.events.alarmT !== undefined) {
      o.estStart = Math.min(n - 1, Math.round(run.events.alarmT / meta.dt));
      o.est = new THREE.Mesh(new THREE.OctahedronGeometry(16), new THREE.MeshStandardMaterial({ color: k.est, flatShading: true }));
      o.estTrail = makeTrail(f.slice(o.estStart).map((r) => [r.est.x, r.est.y]), k.est, 1.5, { dashed: true, height: 4 });
      o.estTag = tag('추정', '--est', { side: 'right' });
      o.estTag.position.set(0, 34, 0);
      o.est.add(o.estTag);
      this.dynamic.add(o.estTrail, o.est);
    }
    this.objs = o;
    this.colorObjects();
    this.bounds = this.computeBounds();
    this.dirty = true;
  }

  // 타선마다 선체·항적·라벨. AIS가 끊긴(valid=false) 구간은 항적을 잇지 않는다.
  buildTargets(o, meta, f, ic) {
    const n = f.length, k = this.tokens;
    const hitId = this.col ? this.col.targetId : null;
    for (const tm of meta.targets) {
      const xs = new Float64Array(n), ys = new Float64Array(n), hdgs = new Float64Array(n), valid = new Uint8Array(n);
      for (let i = 0; i < n; i++) {
        const tg = f[i].targets.find((x) => x.id === tm.id);
        if (tg && tg.valid) { xs[i] = tg.x; ys[i] = tg.y; hdgs[i] = tg.hdg; valid[i] = 1; }
      }
      if (!valid.some((v) => v)) continue;
      const isHit = tm.id === hitId;
      const pre = [], post = [];
      const cum = new Uint32Array(n), cumPost = new Uint32Array(n);
      for (let i = 1; i < n; i++) {
        cum[i] = cum[i - 1];
        cumPost[i] = cumPost[i - 1];
        if (!valid[i] || !valid[i - 1]) continue;
        const seg = [xs[i - 1], ys[i - 1], xs[i], ys[i]];
        if (isHit && i > ic) { post.push(seg); cumPost[i] += 1; } else { pre.push(seg); cum[i] += 1; }
      }
      const tr = { id: tm.id, meta: tm, xs, ys, hdgs, valid, cum, cumPost, isHit, hit: false };
      tr.trail = makeSegTrail(pre, k.target, 2, { height: 2 });
      tr.drift = makeSegTrail(post, k.crit, 2, { dashed: true, height: 2.2 });
      if (tr.drift) { tr.drift.material.dashSize = 14; tr.drift.material.gapSize = 10; }
      tr.hull = makeShip(k.target, { ghost: !!tm.fake });   // 유령 선박(AIS 위조)은 반투명 윤곽선
      const len = Number(tm.length);
      if (Number.isFinite(len) && len > 0) tr.hull.scale.setScalar(Math.min(2, Math.max(0.6, len / 40)));
      tr.tag = tag(tm.name, '--target', { side: 'left', cls: tm.fake ? 'ghost' : '' });
      tr.tag.position.set(0, 40 / tr.hull.scale.x, 0);
      tr.hull.add(tr.tag);
      for (const obj of [tr.trail, tr.drift, tr.hull]) if (obj) this.dynamic.add(obj);
      o.targets.push(tr);
    }
  }

  // 사고 지점 표시: 고리, 방사선, 여러 줄 라벨(첫 줄 굵게)
  buildMarker(ev, lines) {
    const k = this.tokens;
    const g = new THREE.Group();
    g.add(flatRing(70, 80, k.crit, 0.9));
    const disc = new THREE.Mesh(new THREE.CircleGeometry(70, 48).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: k.crit, transparent: true, opacity: 0.12, depthWrite: false }));
    g.add(disc);
    const rays = [];
    for (let a = 0; a < 8; a++) {
      const th = (a / 8) * Math.PI * 2 + Math.PI / 8;
      rays.push(Math.cos(th) * 92, 0, Math.sin(th) * 92, Math.cos(th) * 132, 0, Math.sin(th) * 132);
    }
    const rg = new THREE.BufferGeometry();
    rg.setAttribute('position', new THREE.Float32BufferAttribute(rays, 3));
    g.add(new THREE.LineSegments(rg, new THREE.LineBasicMaterial({ color: k.crit })));
    g.position.copy(toWorld(ev.x, ev.y, 2));

    const wrap = document.createElement('div');
    const el = document.createElement('div');
    el.className = 'tag up event impact';
    lines.filter(Boolean).forEach((text, i) => {
      const s = document.createElement(i === 0 ? 'b' : 'span');
      s.textContent = text;
      el.appendChild(s);
    });
    wrap.appendChild(el);
    const label = new CSS2DObject(wrap);
    label.position.set(0, 70, 0);
    g.add(label);
    g.visible = false;
    this.dynamic.add(g);
    return g;
  }

  // 충돌 지점: 상대속력·충돌각·부위
  buildImpact(o, meta) {
    const c = this.col;
    const bits = [];
    if (Number.isFinite(c.relSpeed)) bits.push(`상대속력 ${(c.relSpeed * KN).toFixed(1)} kn`);
    if (Number.isFinite(c.impactAngle)) bits.push(`충돌각 ${Math.round(c.impactAngle)}°`);
    o.impact = this.buildMarker(c, [
      `충돌 T+${Math.round(c.t)} s${c.derived ? ' (로그에서 추정)' : ''}`,
      bits.join(' · '),
      c.ownPart || c.targetPart ? `자선 ${c.ownPart ?? '?'} ↔ ${targetName(meta, c.targetId)} ${c.targetPart ?? '?'}` : '',
    ]);
  }

  // 좌초 지점: 위험물 이름, 수심, 좌초 직전 속력
  buildAground(o, meta) {
    const g = this.gr;
    const bits = [];
    if (Number.isFinite(g.depth)) bits.push(`수심 ${g.depth.toFixed(1)} m (흘수 ${meta.ship?.draft ?? meta.environment?.draft ?? 3} m)`);
    if (Number.isFinite(g.sog)) bits.push(`${(g.sog * KN).toFixed(1)} kn`);
    o.aground = this.buildMarker(g, [
      `좌초 T+${Math.round(g.t)} s${g.derived ? ' (로그에서 추정)' : ''}`,
      g.hazardId ? hazardName(meta, g.hazardId) : '',
      bits.join(' · '),
    ]);
  }

  // 이전 실행의 객체를 치운다. 라벨 DOM은 자식 객체에 붙어 있어 직접 지워야 한다.
  clearDynamic() {
    disposeGroup(this.dynamic);
  }

  // 시점 맞춤 범위: 자선 항적 둘레 1.2 km 안에 들어오는 타선까지만(멀리 있는 AIS 선박 때문에 너무 멀어지지 않게)
  computeBounds() {
    const box = new THREE.Box3();
    for (const r of this.frames) box.expandByPoint(toWorld(r.own.x, r.own.y));
    const near = box.clone().expandByScalar(1200);
    const p = new THREE.Vector3();
    for (const tr of this.objs.targets) {
      for (let i = 0; i < tr.valid.length; i++) {
        if (!tr.valid[i]) continue;
        p.set(tr.xs[i], 0, -tr.ys[i]);
        if (near.containsPoint(p)) box.expandByPoint(p);
      }
    }
    return box;
  }

  frameAt(t) {
    const i = Math.max(0, Math.min(this.frames.length - 1, Math.round(t / this.meta.dt)));
    return this.frames[i];
  }

  // 프레임 사이를 보간한 현재 상태
  sample(t) {
    const f = this.frames, dt = this.meta.dt;
    const x = Math.max(0, Math.min(f.length - 1, t / dt));
    const i = Math.min(f.length - 2, Math.floor(x));
    const k = x - i;
    const a = f[i], b = f[i + 1];
    return {
      i: k > 0.5 ? i + 1 : i,
      seg: Math.floor(x),
      x, i0: i, k,
      own: { x: lerp(a.own.x, b.own.x, k), y: lerp(a.own.y, b.own.y, k), hdg: lerpHdg(a.own.hdg, b.own.hdg, k) },
      gps: { x: lerp(a.gps.x, b.gps.x, k), y: lerp(a.gps.y, b.gps.y, k), valid: (k > 0.5 ? b : a).gps.valid !== false },
      est: { x: lerp(a.est.x, b.est.x, k), y: lerp(a.est.y, b.est.y, k) },
    };
  }

  sampleTarget(tr, s) {
    const i = s.i0, k = s.k;
    const va = tr.valid[i], vb = tr.valid[i + 1];
    if (va && vb) return { x: lerp(tr.xs[i], tr.xs[i + 1], k), y: lerp(tr.ys[i], tr.ys[i + 1], k), hdg: lerpHdg(tr.hdgs[i], tr.hdgs[i + 1], k) };
    const j = k < 0.5 ? i : i + 1;
    if (tr.valid[j]) return { x: tr.xs[j], y: tr.ys[j], hdg: tr.hdgs[j] };
    return null;
  }

  setTime(t, followMode) {
    if (!this.frames) return null;
    this.t = t;
    const o = this.objs, s = this.sample(t), ev = this.run.events, k = this.tokens;
    const cur = this.frames[s.i];
    const crashed = !!this.col && t >= this.col.t;
    const grounded = !!this.gr && t >= this.gr.t && !(crashed && this.col.t <= this.gr.t);
    const hit = crashed || grounded;
    const sinceCrash = crashed ? t - this.col.t : 0;
    const ramp = hit ? Math.min(1, (t - this.stopT) / DAMAGE_RAMP_S) : 0;
    // 충돌: 옆으로 기울며 가라앉는다. 좌초: 바위에 얹혀 선수가 들리고 조금 기운다
    const roll = grounded ? AGROUND_ROLL * ramp : DAMAGE_ROLL * ramp;
    const pitch = grounded ? AGROUND_PITCH * ramp : 0;

    o.own.position.copy(toWorld(s.own.x, s.own.y, crashed ? -4 * ramp : grounded ? 1.5 * ramp : 0));
    o.own.rotation.set(pitch, -THREE.MathUtils.degToRad(s.own.hdg), roll);
    if (o.ownHit !== hit) {
      o.ownHit = hit;
      o.own.userData.materials.forEach((m) => m.color.copy(hit ? this.damaged.own : k.own));
    }
    o.gpsShip.position.copy(toWorld(s.gps.x, s.gps.y, 0.5));
    o.gpsShip.rotation.y = -THREE.MathUtils.degToRad(s.own.hdg);

    // 실제 위치와 GPS 위치가 어긋난 만큼 연결선. 재밍으로 GPS가 끊기면 GPS 표시를 숨긴다.
    o.gpsShip.visible = s.gps.valid;
    const off = Math.hypot(s.gps.x - s.own.x, s.gps.y - s.own.y);
    o.link.visible = s.gps.valid && off > 15;
    const buf = o.link.geometry.attributes.instanceStart.data;
    buf.array.set([s.own.x, 6, -s.own.y, s.gps.x, 6, -s.gps.y]);
    buf.needsUpdate = true;
    o.gpsTag.visible = s.gps.valid && off > 40;

    o.ownTrail.geometry.instanceCount = Math.min(s.seg, this.ic);
    if (o.ownDrift) o.ownDrift.geometry.instanceCount = Math.max(0, s.seg - this.ic);
    o.gpsTrail.geometry.instanceCount = s.seg;

    // 타선: 보이지 않는(valid=false) 타선은 숨기고, 가장 가까운 타선과 회피 대상은 라벨로 강조
    const avoiding = cur.avoid.active && !hit;
    let threatPos = null;
    for (const tr of o.targets) {
      const p = this.sampleTarget(tr, s);
      const seen = !!p;
      tr.hull.visible = seen;
      tr.tag.visible = seen;
      if (tr.trail) tr.trail.geometry.instanceCount = tr.cum[s.seg];
      if (tr.drift) tr.drift.geometry.instanceCount = tr.cumPost[s.seg];
      if (!seen) continue;
      const trHit = tr.isHit && crashed;
      const r = trHit ? -DAMAGE_ROLL * Math.min(1, sinceCrash / DAMAGE_RAMP_S) : 0;
      tr.hull.position.copy(toWorld(p.x, p.y, trHit ? -4 * (-r / DAMAGE_ROLL) : 0));
      tr.hull.rotation.set(0, -THREE.MathUtils.degToRad(p.hdg), r);
      if (tr.hit !== trHit) {
        tr.hit = trHit;
        tr.hull.userData.materials.forEach((m) => m.color.copy(trHit ? this.damaged.target : k.target));
      }
      const enc = cur.colreg.find((c) => c.targetId === tr.id)?.encounter;
      const near = cur.m.nearestId === tr.id && cur.m.range !== null;
      const threat = avoiding && cur.avoid.targetId === tr.id;
      const parts = [tr.meta.name];
      if (trHit) parts.push('충돌');
      else if (enc && ENCOUNTER_LABELS[enc]) parts.push(ENCOUNTER_LABELS[enc]);
      else if (enc && enc !== 'none') parts.push(enc);
      if (near) parts.push(fmtM(cur.m.range));
      setTagText(tr.tag, parts.join(' · '));
      const el = tr.tag.userData.el;
      el.classList.toggle('near', near);
      el.classList.toggle('threat', threat);
      el.classList.toggle('hit', trHit);
      if (threat) threatPos = p;
    }
    o.threatRing.visible = !!threatPos;
    if (threatPos) o.threatRing.position.copy(toWorld(threatPos.x, threatPos.y, 1.6));

    // 회피 침로 화살표(타선 회피, 위험물 회피 모두)
    const hzAvoid = !hit && cur.avoid.hazardId ? cur.avoid.hazardId : null;
    o.avoidArrow.visible = (avoiding || !!hzAvoid) && cur.avoid.cmdHdg !== null;
    o.avoidTag.visible = o.avoidArrow.visible;
    if (o.avoidArrow.visible) {
      o.avoidArrow.position.copy(toWorld(s.own.x, s.own.y, 5));
      o.avoidArrow.rotation.y = -THREE.MathUtils.degToRad(cur.avoid.cmdHdg);
      setTagText(o.avoidTag, `회피 침로 ${pad3(cur.avoid.cmdHdg)}°${hzAvoid && !avoiding ? ` · ${hazardName(this.meta, hzAvoid)}` : ''}`);
    }
    // 해도 라벨: 피하는 위험물은 회피색, 좌초한 위험물은 위험색
    const groundId = grounded ? this.gr.hazardId : null;
    for (const [id, tg] of Object.entries(this.chartTags)) {
      const el = tg.element.firstChild;
      el.classList.toggle('threat', id === hzAvoid);
      el.classList.toggle('hit', id === groundId);
    }

    // 근접 경계: 타선이 들어오면 경고색, 충돌 후에는 위험색
    const inDanger = cur.m.range !== null && cur.m.range < this.meta.thresholds.danger;
    o.danger.position.copy(toWorld(s.own.x, s.own.y, 1.5));
    o.danger.material.color.copy(hit ? k.crit : inDanger ? k.warn : k.muted);
    o.danger.material.opacity = hit || inDanger ? 0.95 : 0.45;
    // CSS2D 라벨은 부모가 숨겨지면 같이 숨겨진다
    if (o.impact) o.impact.visible = crashed;
    if (o.aground) o.aground.visible = !!this.gr && t >= this.gr.t;

    if (o.est) {
      const alarmed = t >= ev.alarmT;
      o.est.position.copy(toWorld(s.est.x, s.est.y, 30));
      o.est.visible = alarmed;
      o.estTag.visible = alarmed;
      o.estTrail.visible = alarmed;
      o.estTrail.geometry.instanceCount = Math.max(0, s.seg - o.estStart);
    }

    // 경보 펄스(ON)
    const since = ev.alarmT === null || ev.alarmT === undefined ? -1 : t - ev.alarmT;
    if (since >= 0 && since <= ALARM_PULSE_S) {
      const phase = this.reducedMotion ? 0.6 : (since % 3.5) / 3.5;
      o.pulse.visible = true;
      o.pulse.position.copy(toWorld(s.own.x, s.own.y, 2));
      o.pulse.scale.setScalar(60 + phase * 340);
      o.pulse.material.opacity = (1 - phase) * 0.9;
    } else {
      o.pulse.visible = false;
    }

    if (followMode) this.follow(s.own);
    this.dirty = true;
    return cur;
  }

  // 시점 프리셋. focus는 두 패널이 같은 곳을 보도록 바깥에서 정해 준다(시뮬레이터 좌표).
  setView(mode, focus) {
    const center = toWorld(focus.x, focus.y);
    const fit = (span) => (span / 2) / Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)) / Math.min(1.4, Math.max(0.75, this.camera.aspect));
    this.controls.enablePan = mode !== 'follow';
    if (mode === 'top') {
      const box = this.bounds, size = box.getSize(new THREE.Vector3());
      const d = fit(Math.max(size.x, size.z * 0.9, 1500));
      this.controls.target.copy(box.getCenter(new THREE.Vector3()));
      this.camera.position.set(this.controls.target.x, d, this.controls.target.z + 1);
    } else if (mode === 'follow') {
      const s = this.sample(this.t ?? 0);
      this.controls.target.copy(toWorld(s.own.x, s.own.y));
      this.camera.position.copy(this.controls.target).add(new THREE.Vector3(-420, 620, 980));
    } else {
      const d = fit(2400);
      this.controls.target.copy(center);
      this.camera.position.set(center.x - d * 0.18, d * 0.5, center.z + d * 0.82);
    }
    this.controls.update();
    this.dirty = true;
  }

  follow(pos) {
    const target = toWorld(pos.x, pos.y);
    const delta = target.sub(this.controls.target);
    this.controls.target.add(delta);
    this.camera.position.add(delta);
    this.controls.update();
  }

  // 다른 패널의 카메라 자세를 따라간다(추적 모드에서는 목표점은 각자 자선).
  copyCamera(from, keepTarget) {
    const offset = from.camera.position.clone().sub(from.controls.target);
    if (!keepTarget) this.controls.target.copy(from.controls.target);
    this.camera.position.copy(this.controls.target).add(offset);
    this.camera.lookAt(this.controls.target);
    this.dirty = true;
  }

  azimuth() {
    return this.controls.getAzimuthalAngle();
  }

  resize() {
    const w = this.container.clientWidth, h = this.container.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.labelRenderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.dirty = true;
  }

  render() {
    if (!this.dirty) return false;
    const d = this.camera.position.distanceTo(this.controls.target);
    this.scene.fog.near = d + FOG_NEAR;
    this.scene.fog.far = d + FOG_FAR;
    this.renderer.render(this.scene, this.camera);
    this.labelRenderer.render(this.scene, this.camera);
    this.dirty = false;
    return true;
  }
}
