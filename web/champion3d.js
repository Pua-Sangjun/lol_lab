// 챔피언 3D 모델 뷰어 (화면 장식). Streamlit 배너와 웹 화면이 이 파일 하나를 함께 쓴다.
//
//   mountChampion3D(canvas, model, { onReady, onFail, onProgress, zoom }) → dispose()
//   onProgress({ loaded, total, slow })  받은 바이트 · 전체 바이트(모르면 0) · 15초가 넘었는지
//   45초 동안 받은 양이 늘지 않으면 받기를 멈추고 onFail("…") — 화면이 '불러오는 중'에 멈춰 있지 않게 한다.
//   model: { glb, bin, parts: [{ name, tex }] }   — glb가 있으면 뼈대 · 대기 애니메이션이 있는 모델 (scripts/build_animated.py)
//        | { bin, parts: [{ name, tex }] }        — 이 서버의 경량 정지 모델 (assets3d.py, 약 1/12 크기)
//        | { parts: [{ name, obj, tex }] }        — 아직 변환 전이면 CommunityDragon 원본 OBJ
//
// 경량 모델이 없으면 CommunityDragon(공개 게임 파일)에서 브라우저가 OBJ를 바로 받는다.
// 원래 색 텍스처에 조명(주광 · 가장자리 빛 · 주변광)을 주고, 챔피언 선택 화면 같은 금테 발판 위에 세운다.
// 끌어서 돌린다. zoom: true 면 휠 · 두 손가락으로 확대한다(배너에서는 페이지 스크롤을 빼앗지 않게 꺼 둔다).
// 모션 줄이기 설정이면 자동 회전을 멈춘다.
// 공개 파일에는 뼈대 · 애니메이션이 없어 기본 자세의 정지 모델이다.
import * as THREE from "three";
import { OBJLoader } from "three/addons/loaders/OBJLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const HEIGHT = 200;   // 모델을 이 키로 맞춘다

function pedestal() {
  const group = new THREE.Group();
  // 바닥 그림자 (부드러운 원형 그라디언트)
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  const grad = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grad.addColorStop(0, "rgba(0,0,0,0.75)");
  grad.addColorStop(1, "rgba(0,0,0,0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, 128, 128);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(150, 150),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.y = 0.6;
  // 발판: 어두운 원판 + 금테 + 안쪽 마법공학 청록 선
  const disk = new THREE.Mesh(new THREE.CylinderGeometry(72, 76, 6, 64),
    new THREE.MeshStandardMaterial({ color: "#0A1428", metalness: 0.6, roughness: 0.45 }));
  disk.position.y = -3;
  const gold = new THREE.Mesh(new THREE.TorusGeometry(74, 1.6, 12, 96),
    new THREE.MeshStandardMaterial({ color: "#C8AA6E", metalness: 1, roughness: 0.3, emissive: "#463714", emissiveIntensity: 0.4 }));
  gold.rotation.x = Math.PI / 2;
  const glow = new THREE.Mesh(new THREE.RingGeometry(58, 59.5, 96),
    new THREE.MeshBasicMaterial({ color: "#0AC8B9", transparent: true, opacity: 0.55 }));
  glow.rotation.x = -Math.PI / 2;
  glow.position.y = 0.3;
  group.add(disk, gold, glow, shadow);
  return { group, disposables: [shadow.geometry, shadow.material, shadow.material.map, disk.geometry, disk.material,
    gold.geometry, gold.material, glow.geometry, glow.material] };
}

// 경량 모델(.bin) 읽기 — 형식은 assets3d.py 설명 참고
function decodeModel(buffer) {
  const view = new DataView(buffer);
  if (String.fromCharCode(...new Uint8Array(buffer, 0, 4)) !== "RLM1") throw new Error("모델 형식이 다릅니다");
  let offset = 8;
  const align = () => { offset += (4 - (offset % 4)) % 4; };
  const geometries = [];
  for (let p = 0, n = view.getUint32(4, true); p < n; p++) {
    const count = view.getUint32(offset, true), indexCount = view.getUint32(offset + 4, true), indexBytes = view.getUint32(offset + 8, true);
    const f = new Float32Array(buffer.slice(offset + 12, offset + 12 + 40));
    offset += 52;
    const qpos = new Uint16Array(buffer, offset, count * 3); offset += count * 6; align();
    const quv = new Uint16Array(buffer, offset, count * 2); offset += count * 4; align();
    const index = indexBytes === 4 ? new Uint32Array(buffer, offset, indexCount) : new Uint16Array(buffer, offset, indexCount);
    offset += indexCount * indexBytes; align();
    const pos = new Float32Array(count * 3), uv = new Float32Array(count * 2);
    for (let i = 0; i < count * 3; i++) { const a = i % 3; pos[i] = f[a] + (qpos[i] / 65535) * (f[3 + a] - f[a]); }
    for (let i = 0; i < count * 2; i++) { const a = i % 2; uv[i] = f[6 + a] + (quv[i] / 65535) * (f[8 + a] - f[6 + a]); }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    g.setIndex(new THREE.BufferAttribute(index.slice(), 1));
    geometries.push(g);
  }
  return geometries;
}

const SLOW_MS = 15000, STALL_MS = 45000;

export function mountChampion3D(canvas, model, { onReady = () => {}, onFail = () => {}, onProgress = () => {}, zoom = false, capture = false } = {}) {
  const parts = Array.isArray(model) ? model : model.parts;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: capture });
  } catch {
    onFail("WebGL을 쓸 수 없습니다");
    return () => {};
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.15;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 1, 4000);
  // 화면 세로 범위 ≈ 바닥 -20 ~ 키 260: 발판 아래 빈 곳을 줄이고 머리 · 들어 올린 무기 위에 여유를 둔다
  camera.position.set(0, 150, 525);

  // 조명: 주변광(하늘 · 땅) + 따뜻한 주광 + 차가운 가장자리 빛 2개 + 정면 보조광
  scene.add(new THREE.HemisphereLight("#cfe6ff", "#1a1408", 1.1));
  const key = new THREE.DirectionalLight("#fff1dc", 2.4);
  key.position.set(160, 260, 220);
  const rimL = new THREE.DirectionalLight("#0AC8B9", 2.2);
  rimL.position.set(-260, 160, -200);
  const rimR = new THREE.DirectionalLight("#C8AA6E", 1.6);
  rimR.position.set(260, 120, -220);
  const fill = new THREE.DirectionalLight("#ffffff", 0.6);
  fill.position.set(0, 80, 300);
  scene.add(key, rimL, rimR, fill);

  const stand = pedestal();
  scene.add(stand.group);
  const disposables = [...stand.disposables];

  // 불러오는 동안: 발판 위를 아래에서 위로 훑는 청록 빛 고리
  const scan = new THREE.Mesh(new THREE.CylinderGeometry(60, 60, 6, 64, 1, true),
    new THREE.MeshBasicMaterial({ color: "#0AC8B9", transparent: true, opacity: 0.35, side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending, depthWrite: false }));
  scene.add(scan);
  disposables.push(scan.geometry, scan.material);

  // 받기 진행 · 멈춤 감시
  const abort = new AbortController();
  const started = performance.now();
  const progress = new Map();   // url → [받은 바이트, 전체 바이트]
  let lastGrowth = started, lastTotal = 0, finished = false;
  const report = () => {
    let loaded = 0, total = 0;
    for (const [l, t] of progress.values()) { loaded += l; total += t; }
    if (loaded > lastTotal) { lastTotal = loaded; lastGrowth = performance.now(); }
    onProgress({ loaded, total, slow: performance.now() - started > SLOW_MS });
  };
  const fail = (why) => {
    if (finished) return;
    finished = true;
    abort.abort();
    scene.remove(scan);
    onFail(why);
  };
  const watchdog = setInterval(() => {
    if (finished) return;
    report();
    if (performance.now() - lastGrowth > STALL_MS) fail(`${STALL_MS / 1000}초 동안 진행이 없어 멈췄습니다 (모델 서버가 응답하지 않음)`);
  }, 1000);

  // 받은 양을 세면서 받는다
  const download = async (url) => {
    const response = await fetch(url, { signal: abort.signal });
    if (!response.ok) throw new Error(`${response.status}`);
    const total = Number(response.headers.get("content-length")) || 0;
    progress.set(url, [0, total]);
    if (!response.body) return response.arrayBuffer();
    const reader = response.body.getReader();
    const chunks = [];
    let loaded = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      loaded += value.length;
      progress.set(url, [loaded, Math.max(total, loaded)]);
      report();
    }
    const out = new Uint8Array(loaded);
    let offset = 0;
    for (const c of chunks) { out.set(c, offset); offset += c.length; }
    return out.buffer;
  };

  const controls = new OrbitControls(camera, canvas);
  controls.target.set(0, HEIGHT * 0.6, 0);
  controls.enableDamping = true;
  controls.enablePan = false;
  controls.enableZoom = zoom;
  controls.minDistance = 220;
  controls.maxDistance = 700;
  controls.minPolarAngle = Math.PI * 0.2;
  controls.maxPolarAngle = Math.PI * 0.55;
  controls.autoRotate = !matchMedia("(prefers-reduced-motion: reduce)").matches;
  controls.autoRotateSpeed = 1.2;
  controls.update();
  canvas.style.cursor = "grab";

  const textures = new Map();
  const loadTexture = (url) => {
    if (!textures.has(url)) {
      textures.set(url, download(url).then((buffer) => new Promise((resolve) => {
        const blobUrl = URL.createObjectURL(new Blob([buffer]));
        new THREE.TextureLoader().load(blobUrl, (t) => {
          URL.revokeObjectURL(blobUrl);
          t.flipY = false;
          t.colorSpace = THREE.SRGBColorSpace;
          t.anisotropy = renderer.capabilities.getMaxAnisotropy();
          disposables.push(t);
          resolve(t);
        }, undefined, () => resolve(null));
      })).catch(() => null));
    }
    return textures.get(url);
  };
  const loadObj = (url) => download(url).then((b) => new OBJLoader().parse(new TextDecoder().decode(b))).catch(() => null);

  const makeMaterial = (tex) => {
    const material = new THREE.MeshStandardMaterial({
      map: tex, color: tex ? "#ffffff" : "#9aa4b5", roughness: 0.75, metalness: 0.05,
      side: THREE.DoubleSide, transparent: false,   // 게임 텍스처의 알파는 투명도가 아니라 마스크인 경우가 많다(이블린) — 잘라내지 않는다
    });
    disposables.push(material);
    return material;
  };

  // 경량 모델: .bin 하나 + 부품별 텍스처
  const loadCompact = async () => {
    const geometries = decodeModel(await download(model.bin));
    const textures = await Promise.all(parts.map((p) => (p.tex ? loadTexture(p.tex) : null)));
    return geometries.map((g, i) => {
      g.computeVertexNormals();
      disposables.push(g);
      const group = new THREE.Group();
      group.add(new THREE.Mesh(g, makeMaterial(textures[i])));
      return group;
    });
  };

  // 움직이는 모델: 뼈대 + 대기 애니메이션 (.glb). 재질 이름 = 부품 이름 → 텍스처
  let mixer = null;
  const loadAnimated = async () => {
    const buffer = await download(model.glb);
    const gltf = await new GLTFLoader().parseAsync(buffer, "");
    const texByName = new Map(parts.map((p) => [p.name.toLowerCase(), p.tex]));
    const meshes = [];
    gltf.scene.traverse((o) => { if (o.isMesh) meshes.push(o); });
    await Promise.all(meshes.map(async (m) => {
      const partName = m.material?.name || "";
      const url = texByName.get(partName.toLowerCase()) || parts[0]?.tex;
      m.material = makeMaterial(url ? await loadTexture(url) : null);
      m.material.userData.partName = partName;
      m.name = partName;
      m.geometry.computeVertexNormals();
      m.frustumCulled = false;   // 뼈가 움직이면 기본 자세의 경계 상자를 벗어난다
      disposables.push(m.geometry);
    }));
    if (gltf.animations.length) {
      mixer = new THREE.AnimationMixer(gltf.scene);
      mixer.clipAction(gltf.animations[0]).play();
      mixer.update(0);
      gltf.scene.userData.clipDuration = gltf.animations[0].duration;
    }
    gltf.scene.updateMatrixWorld(true);
    return { animatedScene: gltf.scene };
  };

  // 원본 OBJ (경량 모델이 아직 없을 때)
  const loadOriginal = () => Promise.all(parts.map(async (part) => {
    const [obj, tex] = await Promise.all([loadObj(part.obj), loadTexture(part.tex)]);
    if (!obj) return null;
    const material = makeMaterial(tex);
    obj.traverse((m) => {
      if (m.isMesh) {
        m.material = material;
        m.geometry.computeVertexNormals();
        disposables.push(m.geometry);
      }
    });
    return obj;
  }));

  const loadAny = () => model.glb
    ? loadAnimated().catch((error) => { console.warn("움직이는 모델 실패, 정지 모델로", error); return model.bin ? loadCompact() : loadOriginal(); })
    : model.bin ? loadCompact().catch(() => (parts[0]?.obj ? loadOriginal() : [])) : loadOriginal();

  loadAny().then((objects) => {
    if (finished) return;   // 이미 멈췄거나 화면이 바뀌었다
    if (objects?.animatedScene) {
      // 대기 자세(무기를 든 모습) 기준으로 크기 · 위치를 맞춘다 — 뼈가 적용된 실제 정점으로 계산
      const scene3d = objects.animatedScene;
      // 뼈 행렬은 첫 렌더링 때 갱신되므로, 크기를 재기 전에 직접 갱신한다
      scene3d.updateMatrixWorld(true);
      const skinned = [];
      scene3d.traverse((o) => { if (o.isSkinnedMesh) { o.skeleton.update(); o.computeBoundingBox(); skinned.push(o); } });
      // 크기 · 위치는 뼈가 적용된 실제 정점으로 재되, 극단값에 흔들리지 않게 한다.
      // 게임은 다른 형태 · 스킬용 부품을 아주 멀리 치워서 숨기기도 해서(사일러스 · 나르 등) 최솟값 · 최댓값을 쓰면 모델이 작아진다.
      //   높이 = 하위 2% ~ 상위 98% 구간, 가로 · 앞뒤 중심 = 중앙값 (무기는 정점이 적어 중심을 끌지 못한다)
      //   게임은 쓰지 않는 부품의 뼈를 크기 0으로 줄이거나 아주 멀리 보내서 숨긴다 → 그런 뼈에 주로 붙은 정점은 측정에서 뺀다
      //   또 대기 동작에서 땅속으로 내려 보내 숨기는 부품도 있다(리산드라). 게임 모델은 발이 높이 0이다.
      const effect = /smear|trail/;
      const bones = skinned[0].skeleton.bones;
      const bonePos = bones.map((b) => b.getWorldPosition(new THREE.Vector3()));
      const boneScale = bones.map((b) => b.getWorldScale(new THREE.Vector3()));
      const mid = new THREE.Vector3(...[0, 1, 2].map((a) => [...bonePos].map((p) => p.getComponent(a)).sort((x, y) => x - y)[bonePos.length >> 1]));
      const dists = bonePos.map((p) => p.distanceTo(mid)).sort((a, b) => a - b);
      const far = Math.max(dists[dists.length >> 1] * 5, 1);
      const hiddenBone = bones.map((b, i) => Math.min(boneScale[i].x, boneScale[i].y, boneScale[i].z) < 0.05 || bonePos[i].distanceTo(mid) > far);
      // 부품들은 정점 배열 하나를 함께 쓰고 삼각형 인덱스로 자기 정점을 고른다 → 부품의 정점 = 인덱스가 가리키는 것만
      const ownVerts = new Map();
      const vertsOf = (mesh) => {
        if (!ownVerts.has(mesh)) {
          const index = mesh.geometry.index;
          ownVerts.set(mesh, index ? [...new Set(index.array)] : [...Array(mesh.geometry.attributes.position.count).keys()]);
        }
        return ownVerts.get(mesh);
      };
      const sample = (mesh, limit) => {
        const verts = vertsOf(mesh), step = Math.max(1, Math.floor(verts.length / limit));
        const si = mesh.geometry.attributes.skinIndex, sw = mesh.geometry.attributes.skinWeight;
        const out = [], v = new THREE.Vector3();
        for (let n = 0; n < verts.length; n += step) {
          const i = verts[n];
          let best = 0;
          for (let k = 1; k < 4; k++) if (sw.getComponent(i, k) > sw.getComponent(i, best)) best = k;
          if (hiddenBone[si.getComponent(i, best)]) continue;
          out.push(mesh.getVertexPosition(i, v).applyMatrix4(mesh.matrixWorld).toArray());
        }
        return out;
      };
      const pick = (values, q) => { const s = [...values].sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.floor(q * (s.length - 1)))]; };
      // 숨기기는 보수적으로: 보여야 할 부품(다리 등)을 숨기는 것이 남는 부품 하나보다 훨씬 어색하다
      const underground = (pts) => pts.length && pts.filter((p) => p[1] < -15).length > pts.length * 0.5;
      const named = (m) => (m.material?.userData?.partName || m.name || "").toLowerCase();
      const candidates = skinned.filter((m) => !effect.test(named(m)) && !underground(sample(m, 400)));
      const main = (candidates.length ? candidates : skinned)
        .reduce((a, b) => (vertsOf(b).length > vertsOf(a).length ? b : a));
      const pts = sample(main, 6000);
      const ys = pts.map((p) => p[1]);
      const mainFloor = pick(ys, 0.02), top = pick(ys, 0.98);
      const cx = pick(pts.map((p) => p[0]), 0.5), cz = pick(pts.map((p) => p[2]), 0.5);
      const box = new THREE.Box3(new THREE.Vector3(cx - (top - mainFloor), mainFloor, cz - (top - mainFloor)), new THREE.Vector3(cx + (top - mainFloor), top, cz + (top - mainFloor)));
      const size = new THREE.Vector3(0, top - mainFloor, 0);
      // 잔상 · 궤적 효과(smear · trail)와 대부분이 몸 범위를 벗어난 부품은 숨긴다
      const allowed = box.clone().expandByScalar(size.y * 0.5);
      for (const m of skinned) {
        if (m === main) continue;
        const pts2 = sample(m, 400);
        const inside = pts2.filter((p) => allowed.containsPoint(new THREE.Vector3(...p))).length;
        if (effect.test(named(m)) || !pts2.length || underground(pts2) || inside < pts2.length * 0.3) m.visible = false;
      }
      // 키의 꼭대기는 보이는 부품 전체로 잰다 (정점 수에 비례해 뽑아 상위 98%).
      //   main만 쓰면 따로 된 투구(노틸러스) · 위에 탄 몸(누누)이 빠져 화면 위로 잘린다. 작은 무기는 정점이 적어 거의 움직이지 않는다
      const visibleYs = () => {
        const ys = [];
        for (const m of skinned) {
          if (!m.visible) continue;
          const limit = Math.max(50, Math.round(6000 * vertsOf(m).length / vertsOf(main).length));
          for (const p of sample(m, limit)) ys.push(p[1]);
        }
        return ys;
      };
      // 바닥도 보이는 부품 전체로 잰다. 몸통만 쓰면 다리가 따로 된 에즈리얼 · 오로라처럼
      // 몸통보다 아래 있는 부품이 발판 밑으로 들어가 '땅에 묻힌' 것처럼 보였다.
      // 또 대기 동작 전체에서 잰다 — 유미처럼 위아래로 크게 둥실거리면 첫 순간 기준으로는 내려갈 때 발판 밑으로 들어간다
      let fullTop = top, floor = mainFloor;
      const clip = mixer ? scene3d.userData.clipDuration : 0;
      const times = clip ? [0, 0.17, 0.33, 0.5, 0.67, 0.83].map((f) => f * clip) : [0];
      for (const t of times) {
        if (clip) { mixer.setTime(t); scene3d.updateMatrixWorld(true); skinned.forEach((m) => m.skeleton.update()); }
        const ys = visibleYs();
        fullTop = Math.max(fullTop, pick(ys, 0.98));
        floor = Math.min(floor, pick(ys, 0.02));
      }
      if (clip) { mixer.setTime(0); scene3d.updateMatrixWorld(true); skinned.forEach((m) => m.skeleton.update()); }
      size.y = fullTop - floor;
      const holder = new THREE.Group();
      holder.add(scene3d);
      // 실제 크기 비율: 게임 속 키(모델 키 × skinScale)를 그대로 쓰되, 배너에 들어가도록 너무 크면 줄인다
      //   (모두 같은 키로 맞추면 작은 아무무 · 티모가 거대하게 보인다)
      const worldHeight = size.y * (model.skinScale || 1);
      // 스카너처럼 옆으로 넓은 챔피언은 돌 때 화면 밖으로 나가지 않게 가로 반지름도 맞춘다
      //   (85% 정점 기준 — 아칼리 · 파이크처럼 옆으로 치워 둔 정점이 섞여도 흔들리지 않게)
      const radius = pick(pts.map((p) => Math.hypot(p[0] - cx, p[2] - cz)), 0.85) * (model.skinScale || 1);
      // 배너에 머리까지 들어가는 최대 키 — 더 크면(노틸러스 · 사이온) 줄인다
      const scale = (model.skinScale || 1) * Math.min(1, HEIGHT / Math.max(worldHeight, 1), 110 / Math.max(radius, 1));
      holder.scale.setScalar(scale);
      holder.position.set(-cx * scale, -floor * scale, -cz * scale);
      const info = {
        height: Math.round(size.y), shown: Math.round(size.y * scale), center: [Math.round(cx), Math.round(cz)], floor: Math.round(floor), mainFloor: Math.round(mainFloor),
        main: named(main), radius: Math.round(radius),
        hidden: skinned.filter((m) => !m.visible).map((m) => m.name),
      };
      scene.add(holder);
      scene.remove(scan);
      finished = true;
      report();
      onReady(info);
      return;
    }
    const loaded = objects.filter(Boolean);
    if (!loaded.length) { fail("모델 파일을 받지 못했습니다"); return; }
    // 기본 자세(애니메이션 없는 상태)에서는 꼬리 · 무기 같은 부품이 몸에서 멀리 뻗어 있곤 하다.
    // 가장 큰 부품(몸)을 기준으로 삼고, 몸 범위를 크게 벗어나는 부품은 뺀다.
    const vertexCount = (o) => { let n = 0; o.traverse((m) => { if (m.isMesh) n += m.geometry.attributes.position.count; }); return n; };
    const main = loaded.reduce((a, b) => (vertexCount(b) > vertexCount(a) ? b : a));
    const box = new THREE.Box3().setFromObject(main);
    const size = box.getSize(new THREE.Vector3());
    const allowed = box.clone().expandByScalar(size.y * 0.25);
    const staticModel = new THREE.Group();
    for (const o of loaded) {
      if (o === main || allowed.containsBox(new THREE.Box3().setFromObject(o))) staticModel.add(o);
    }
    const scale = HEIGHT / Math.max(size.y, 1);
    staticModel.scale.setScalar(scale);
    staticModel.position.set(-(box.min.x + size.x / 2) * scale, -box.min.y * scale, -(box.min.z + size.z / 2) * scale);
    scene.add(staticModel);
    scene.remove(scan);
    finished = true;
    report();
    onReady();
  }).catch((error) => fail(`모델을 그리지 못했습니다 (${error.message})`));

  const resize = () => {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();

  // 화면 밖이면 그리지 않는다
  let visible = true;
  const io = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; });
  io.observe(canvas);

  const clock = new THREE.Clock();
  renderer.setAnimationLoop(() => {
    const delta = clock.getDelta();
    if (!visible) return;
    mixer?.update(delta);
    if (!finished) {   // 불러오는 중: 빛 고리가 발판에서 머리 높이까지 오르내린다
      const t = ((performance.now() - started) / 1600) % 1;
      scan.position.y = t * HEIGHT;
      scan.material.opacity = 0.45 * (1 - t);
    }
    controls.update();
    renderer.render(scene, camera);
  });

  return () => {
    finished = true;
    clearInterval(watchdog);
    abort.abort();
    renderer.setAnimationLoop(null);
    observer.disconnect();
    io.disconnect();
    controls.dispose();
    disposables.forEach((d) => d?.dispose?.());
    renderer.dispose();
  };
}
