// 해도 장면: 수심 음영·수심선·육지·암초·장애물·부표·조류 화살표.
// meta.environment(python/spoofguard/environment.export)를 그린다. 없으면(예전 로그) 아무것도 그리지 않는다.
import * as THREE from 'three';
import { CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';

const toWorld = (x, y, h = 0) => new THREE.Vector3(x, h, -y);
const CONTOURS = [5, 10, 20];          // 수심선(m)
const LAND_HEIGHT = 18;                // 육지 높이(표시용, m)
const BUOY_SCALE = 3;                  // 선박처럼 부표도 보기 쉽게 키운다

// 부표는 실제 물체 색(IALA B 지역)이라 테마와 상관없이 같다.
const IALA = { green: 0x2f9e4f, red: 0xd23c3c, yellow: 0xe6bf1c, black: 0x1f2428 };

function cssColor(name, fallback) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return new THREE.Color(v || fallback);
}

export function chartTokens() {
  return {
    deep: cssColor('--sea', '#e2ebee'),
    mid: cssColor('--depth-mid', '#cfe2ea'),
    shallow: cssColor('--depth-shallow', '#a9cfe0'),
    danger: cssColor('--depth-danger', '#6fa8c9'),
    land: cssColor('--land', '#e3d6b4'),
    landEdge: cssColor('--land-edge', '#b8a77e'),
    contour: cssColor('--contour', '#9fb6c0'),
    current: cssColor('--current', '#5f9aa8'),
    rock: cssColor('--rock', '#5d5a52'),
  };
}

// 수심(m) → 해도 색. 깊을수록 바탕(--sea)에 가깝고, 흘수보다 얕은 곳은 위험색
function depthColor(d, draft, k, out) {
  if (d < draft) return out.copy(k.danger);
  if (d < 5) return out.copy(k.shallow).lerp(k.danger, (5 - d) / Math.max(5 - draft, 1e-6) * 0.35);
  if (d < 10) return out.copy(k.shallow).lerp(k.mid, (d - 5) / 5);
  if (d < 20) return out.copy(k.mid).lerp(k.deep, (d - 10) / 10);
  return out.copy(k.deep);
}

function depthTexture(grid, draft, k) {
  const { nx, ny, values } = grid;
  const canvas = document.createElement('canvas');
  canvas.width = nx;
  canvas.height = ny;
  const ctx = canvas.getContext('2d');
  const img = ctx.createImageData(nx, ny);
  const c = new THREE.Color();
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const d = values[j * nx + i];
      depthColor(d < 0 ? draft - 1 : d, draft, k, c);   // 육지 칸은 메시가 덮으므로 얕은 색으로만 채운다
      const p = ((ny - 1 - j) * nx + i) * 4;             // 캔버스 위쪽이 북쪽
      img.data[p] = Math.round(c.r * 255);
      img.data[p + 1] = Math.round(c.g * 255);
      img.data[p + 2] = Math.round(c.b * 255);
      img.data[p + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  return tex;
}

// 사각 격자 마칭 스퀘어: 수심 level 등치선을 선분으로
function contourSegments(grid, level) {
  const { nx, ny, values, x0, y0, dx } = grid;
  const out = [];
  const v = (i, j) => values[j * nx + i];
  const lerpP = (xa, ya, va, xb, yb, vb) => {
    const t = (level - va) / (vb - va || 1e-9);
    return [xa + (xb - xa) * t, ya + (yb - ya) * t];
  };
  for (let j = 0; j < ny - 1; j++) {
    for (let i = 0; i < nx - 1; i++) {
      const a = v(i, j), b = v(i + 1, j), c = v(i + 1, j + 1), d = v(i, j + 1);
      if (a < 0 && b < 0 && c < 0 && d < 0) continue;      // 육지 안
      const xa = x0 + i * dx, ya = y0 + j * dx, xb = xa + dx, yb = ya + dx;
      const pts = [];
      if ((a < level) !== (b < level)) pts.push(lerpP(xa, ya, a, xb, ya, b));
      if ((b < level) !== (c < level)) pts.push(lerpP(xb, ya, b, xb, yb, c));
      if ((c < level) !== (d < level)) pts.push(lerpP(xb, yb, c, xa, yb, d));
      if ((d < level) !== (a < level)) pts.push(lerpP(xa, yb, d, xa, ya, a));
      for (let q = 0; q + 1 < pts.length; q += 2) out.push(pts[q], pts[q + 1]);
    }
  }
  return out;
}

function hazardTag(text, cls = 'hazard') {
  const wrap = document.createElement('div');
  const el = document.createElement('div');
  el.className = `tag up ${cls}`;
  el.textContent = text;
  wrap.appendChild(el);
  return new CSS2DObject(wrap);
}

function shapeFrom(points) {
  const s = new THREE.Shape();
  points.forEach(([x, y], i) => (i ? s.lineTo(x, y) : s.moveTo(x, y)));
  s.closePath();
  return s;
}

function buildLand(env, k, g) {
  for (const land of env.land || []) {
    const geo = new THREE.ExtrudeGeometry(shapeFrom(land.polygon), { depth: LAND_HEIGHT, bevelEnabled: false });
    geo.rotateX(-Math.PI / 2);
    const mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: k.land, roughness: 0.95, flatShading: true }));
    mesh.userData.role = 'land';
    g.add(mesh);
    const edge = new THREE.LineLoop(
      new THREE.BufferGeometry().setFromPoints(land.polygon.map(([x, y]) => toWorld(x, y, LAND_HEIGHT + 0.5))),
      new THREE.LineBasicMaterial({ color: k.landEdge }));
    edge.userData.role = 'landEdge';
    g.add(edge);
    // 이름표는 꼭짓점 평균 위치(해안선처럼 오목한 다각형도 대개 육지 안쪽)
    const cx = land.polygon.reduce((acc, p) => acc + p[0], 0) / land.polygon.length;
    const cy = land.polygon.reduce((acc, p) => acc + p[1], 0) / land.polygon.length;
    if (!land.name) continue;   // 실제 해도의 이름 없는 육지
    const label = hazardTag(land.name, 'land');
    label.position.copy(toWorld(cx, cy, LAND_HEIGHT + 30));
    g.add(label);
    g.userData.tags[land.id] = label;
  }
}

function buildReefs(env, k, g) {
  for (const rf of env.reefs || []) {
    const disc = new THREE.Mesh(new THREE.CircleGeometry(rf.dangerR ?? rf.r, 48).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: k.danger, transparent: true, opacity: 0.55, depthWrite: false }));
    disc.position.copy(toWorld(rf.x, rf.y, 0.4));
    disc.userData.role = 'danger';
    g.add(disc);
    // 수면 위로 드러난 바위 몇 개(항상 같은 배치가 되게 반지름에서 정한다)
    for (let q = 0; q < 5; q++) {
      const a = q * 2.4 + rf.r * 0.01, rr = rf.r * (0.15 + 0.12 * q);
      const rock = new THREE.Mesh(new THREE.DodecahedronGeometry(7 + (q % 3) * 3),
        new THREE.MeshStandardMaterial({ color: k.rock, roughness: 1, flatShading: true }));
      rock.position.copy(toWorld(rf.x + Math.sin(a) * rr, rf.y + Math.cos(a) * rr, 2));
      rock.userData.role = 'rock';
      g.add(rock);
    }
    if (rf.label === false) continue;   // 실제 해도의 이름 없는 작은 암초는 이름표를 줄인다
    const label = hazardTag(`${rf.name} · ${rf.top} m`);
    label.position.copy(toWorld(rf.x, rf.y, 46));
    g.add(label);
    g.userData.tags[rf.id] = label;
  }
}

function buildObstacles(env, k, g) {
  for (const ob of env.obstacles || []) {
    if (ob.type === 'wreck') {
      const s = new THREE.Shape();
      s.moveTo(-8, -35); s.lineTo(8, -35); s.lineTo(8, 20); s.quadraticCurveTo(8, 30, 0, 35); s.quadraticCurveTo(-8, 30, -8, 20); s.closePath();
      const geo = new THREE.ExtrudeGeometry(s, { depth: 7, bevelEnabled: false });
      geo.rotateX(-Math.PI / 2);
      const hull = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: k.rock, roughness: 1, flatShading: true }));
      hull.position.copy(toWorld(ob.x, ob.y, -4));
      hull.rotation.set(0, -THREE.MathUtils.degToRad(ob.hdg ?? 0), 0.35);
      hull.userData.role = 'rock';
      g.add(hull);
      const ring = new THREE.Mesh(new THREE.RingGeometry(ob.r, ob.r + 4, 40).rotateX(-Math.PI / 2),
        new THREE.MeshBasicMaterial({ color: k.danger, transparent: true, opacity: 0.8, depthWrite: false }));
      ring.position.copy(toWorld(ob.x, ob.y, 0.5));
      ring.userData.role = 'danger';
      g.add(ring);
      if (ob.label !== false) {
        const label = hazardTag(`${ob.name}${Number.isFinite(ob.depth) ? ` · ${ob.depth} m` : ''}`);
        label.position.copy(toWorld(ob.x, ob.y, 40));
        g.add(label);
        g.userData.tags[ob.id] = label;
      }
    } else if (Array.isArray(ob.polygon)) {
      const outline = new THREE.LineLoop(
        new THREE.BufferGeometry().setFromPoints(ob.polygon.map(([x, y]) => toWorld(x, y, 1))),
        new THREE.LineBasicMaterial({ color: IALA.yellow }));
      g.add(outline);
      const xs = ob.polygon.map((p) => p[0]), ys = ob.polygon.map((p) => p[1]);
      const floats = [];
      for (let x = Math.min(...xs) + 25; x < Math.max(...xs); x += 50) {
        for (let y = Math.min(...ys) + 25; y < Math.max(...ys); y += 50) floats.push([x, y]);
      }
      const inst = new THREE.InstancedMesh(new THREE.SphereGeometry(5, 8, 6),
        new THREE.MeshStandardMaterial({ color: 0xf2f2ee, roughness: 0.6 }), floats.length);
      const m = new THREE.Matrix4();
      floats.forEach(([x, y], i) => inst.setMatrixAt(i, m.makeTranslation(x, 2, -y)));
      g.add(inst);
      const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
      const label = hazardTag(ob.name);
      label.position.copy(toWorld(cx, cy, 30));
      g.add(label);
      g.userData.tags[ob.id] = label;
    }
  }
}

function band(colors, h) {
  // 몸통을 위아래 띠로 나눈 원기둥들
  const g = new THREE.Group();
  const step = h / colors.length;
  colors.forEach((col, i) => {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(6, 7, step, 12), new THREE.MeshStandardMaterial({ color: col, roughness: 0.5 }));
    m.position.y = step * (colors.length - i - 0.5);
    g.add(m);
  });
  return g;
}

function buildBuoy(b) {
  const g = new THREE.Group();
  const mat = (c) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.5 });
  let body, top = [];
  switch (b.type) {
    case 'port':
      body = band([IALA.green], 20);
      top = [new THREE.Mesh(new THREE.CylinderGeometry(4.5, 4.5, 8, 10), mat(IALA.green))];
      top[0].position.y = 26;
      break;
    case 'starboard':
      body = band([IALA.red], 20);
      top = [new THREE.Mesh(new THREE.ConeGeometry(5.5, 9, 10), mat(IALA.red))];
      top[0].position.y = 26;
      break;
    case 'isolated':
      body = band([IALA.black, IALA.red, IALA.black], 20);
      top = [0, 1].map((q) => {
        const s = new THREE.Mesh(new THREE.SphereGeometry(3.6, 10, 8), mat(IALA.black));
        s.position.y = 25 + q * 7.5;
        return s;
      });
      break;
    case 'cardinal_e': {
      body = band([IALA.black, IALA.yellow, IALA.black], 20);
      const up = new THREE.Mesh(new THREE.ConeGeometry(4.5, 7, 10), mat(IALA.black));
      up.position.y = 31;
      const down = new THREE.Mesh(new THREE.ConeGeometry(4.5, 7, 10), mat(IALA.black));
      down.rotation.z = Math.PI;
      down.position.y = 24;
      top = [up, down];
      break;
    }
    default: {
      body = band([IALA.yellow], 20);
      const x1 = new THREE.Mesh(new THREE.BoxGeometry(10, 1.6, 1.6), mat(IALA.yellow));
      x1.position.y = 27;
      x1.rotation.z = Math.PI / 4;
      const x2 = x1.clone();
      x2.rotation.z = -Math.PI / 4;
      top = [x1, x2];
    }
  }
  g.add(body, ...top);
  g.scale.setScalar(BUOY_SCALE / 2.2);
  g.position.copy(toWorld(b.x, b.y, 0));
  g.userData.buoy = b;
  return g;
}

function arrowShape() {
  const s = new THREE.Shape();
  s.moveTo(-0.07, -0.5); s.lineTo(0.07, -0.5); s.lineTo(0.07, 0.15); s.lineTo(0.22, 0.15);
  s.lineTo(0, 0.5); s.lineTo(-0.22, 0.15); s.lineTo(-0.07, 0.15); s.closePath();
  const geo = new THREE.ShapeGeometry(s);
  geo.rotateX(-Math.PI / 2);
  return geo;
}

function buildCurrents(env, k, g) {
  const cells = (env.currentGrid || []).filter((c) => Math.hypot(c.u, c.v) > 0.03);
  if (!cells.length) return;
  const inst = new THREE.InstancedMesh(arrowShape(),
    new THREE.MeshBasicMaterial({ color: k.current, transparent: true, opacity: 0.4, depthWrite: false }), cells.length);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), sc = new THREE.Vector3(), pos = new THREE.Vector3();
  const up = new THREE.Vector3(0, 1, 0);
  cells.forEach((c, i) => {
    const spd = Math.hypot(c.u, c.v), to = Math.atan2(c.u, c.v);
    const len = 50 + 280 * spd;          // 0.5 m/s ≈ 190 m(격자 300 m 안에 들어가게)
    q.setFromAxisAngle(up, -to);
    sc.set(len * 0.55, 1, len);
    pos.set(c.x, 0.8, -c.y);
    inst.setMatrixAt(i, m.compose(pos, q, sc));
  });
  inst.userData.role = 'current';
  g.add(inst);
}

// 해도 전체 그룹. 테마가 바뀌면 다시 만든다(색이 캔버스 텍스처에 구워지므로).
export function buildChart(env) {
  const g = new THREE.Group();
  g.userData.tags = {};   // 위험물 id → 라벨(장면에서 회피·좌초 강조)
  if (!env || !env.depthGrid) return g;
  const k = chartTokens();
  const grid = env.depthGrid;
  const w = (grid.nx - 1) * grid.dx, h = (grid.ny - 1) * grid.dx;
  const plane = new THREE.Mesh(new THREE.PlaneGeometry(w, h).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: depthTexture(grid, env.draft ?? 3, k) }));
  plane.position.copy(toWorld(grid.x0 + w / 2, grid.y0 + h / 2, -0.8));
  g.add(plane);

  for (const level of CONTOURS) {
    const segs = contourSegments(grid, level);
    if (!segs.length) continue;
    const pts = segs.map(([x, y]) => toWorld(x, y, 0.2));
    const lines = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineBasicMaterial({ color: k.contour, transparent: true, opacity: level === 20 ? 0.45 : 0.75 }));
    g.add(lines);
  }
  buildCurrents(env, k, g);
  buildLand(env, k, g);
  buildReefs(env, k, g);
  buildObstacles(env, k, g);
  for (const b of env.buoys || []) g.add(buildBuoy(b));
  g.userData.isChart = true;
  return g;
}
