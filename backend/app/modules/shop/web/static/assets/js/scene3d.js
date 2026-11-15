// Interactive 3D crystal for the hero tile (three.js). Kéo để xoay, có quán tính.
// Không tải được three.js (mất mạng/CDN chặn) thì trang vẫn chạy bình thường.

export async function mountCrystal(container, { energy = 0.5 } = {}) {
  let THREE;
  try {
    THREE = await import("three");
  } catch {
    container.style.background = "radial-gradient(circle at 70% 40%, rgba(212,255,58,.35), transparent 55%)";
    return () => {};
  }
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const highContrast = () => document.documentElement.dataset.contrast === "high";

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio));
  container.append(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
  camera.position.set(0, 0, 7.2);

  const group = new THREE.Group();
  group.position.x = 1.9;
  scene.add(group);

  const geo = new THREE.IcosahedronGeometry(1.55, 1);
  const mat = new THREE.MeshStandardMaterial({ color: 0x1b1d26, metalness: 0.85, roughness: 0.18, flatShading: true });
  const crystal = new THREE.Mesh(geo, mat);
  group.add(crystal);

  const wire = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(1.95, 1)),
    new THREE.LineBasicMaterial({ color: 0xd4ff3a, transparent: true, opacity: 0.55 }),
  );
  group.add(wire);

  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(2.6, 0.018, 8, 160),
    new THREE.MeshBasicMaterial({ color: 0x9085e9, transparent: true, opacity: 0.7 }),
  );
  ring.rotation.x = Math.PI / 2.4;
  group.add(ring);

  const count = 420;
  const positions = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    const r = 2.4 + Math.random() * 1.8;
    const t = Math.random() * Math.PI * 2;
    const p = Math.acos(2 * Math.random() - 1);
    positions.set([r * Math.sin(p) * Math.cos(t), r * Math.sin(p) * Math.sin(t), r * Math.cos(p)], i * 3);
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  const points = new THREE.Points(pGeo, new THREE.PointsMaterial({ color: 0xffffff, size: 0.028, transparent: true, opacity: 0.7 }));
  group.add(points);

  scene.add(new THREE.AmbientLight(0xffffff, 0.25));
  const l1 = new THREE.PointLight(0xd4ff3a, 40, 20);
  l1.position.set(4, 3, 4);
  const l2 = new THREE.PointLight(0x6d5dfc, 55, 20);
  l2.position.set(-4, -2, 3);
  const l3 = new THREE.PointLight(0x00c2a8, 35, 20);
  l3.position.set(0, -4, -3);
  scene.add(l1, l2, l3);

  // --- interaction: drag with inertia + pointer parallax ---
  let dragging = false;
  let lastX = 0;
  let lastY = 0;
  let vx = 0.004 + energy * 0.006;
  let vy = 0;
  let px = 0;
  let py = 0;
  let pulse = 0;
  const el = renderer.domElement;
  el.addEventListener("pointerdown", (e) => {
    dragging = true;
    lastX = e.clientX;
    lastY = e.clientY;
    el.setPointerCapture(e.pointerId);
    pulse = 1;
  });
  el.addEventListener("pointermove", (e) => {
    const r = el.getBoundingClientRect();
    px = ((e.clientX - r.left) / r.width - 0.5) * 2;
    py = ((e.clientY - r.top) / r.height - 0.5) * 2;
    if (!dragging) return;
    vx = (e.clientX - lastX) * 0.005;
    vy = (e.clientY - lastY) * 0.005;
    lastX = e.clientX;
    lastY = e.clientY;
  });
  const end = () => (dragging = false);
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);

  const resize = () => {
    const w = container.clientWidth;
    const h = container.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    group.position.x = w < 560 ? 0.9 : 1.9;
    camera.updateProjectionMatrix();
  };
  const ro = new ResizeObserver(resize);
  ro.observe(container);
  resize();

  let raf = 0;
  let visible = true;
  const io = new IntersectionObserver(([entry]) => (visible = entry.isIntersecting));
  io.observe(container);
  const clock = new THREE.Clock();
  const idle = 0.004 + energy * 0.006;

  const frame = () => {
    raf = requestAnimationFrame(frame);
    if (!visible) return;
    const t = clock.getElapsedTime();
    wire.material.color.set(highContrast() ? 0xffe600 : 0xd4ff3a);
    if (!dragging) {
      vx += (idle - vx) * 0.02;
      vy *= 0.95;
    }
    crystal.rotation.y += vx;
    crystal.rotation.x += vy;
    wire.rotation.y -= vx * 0.6;
    wire.rotation.x -= vy * 0.6;
    ring.rotation.z += 0.003;
    points.rotation.y += 0.0008;
    pulse *= 0.94;
    const s = 1 + Math.sin(t * 1.6) * 0.025 + pulse * 0.12;
    crystal.scale.setScalar(s);
    group.rotation.x += (py * 0.25 - group.rotation.x) * 0.05;
    group.rotation.y += (px * 0.35 - group.rotation.y) * 0.05;
    renderer.render(scene, camera);
  };
  if (reduce) renderer.render(scene, camera);
  else frame();

  return () => {
    cancelAnimationFrame(raf);
    ro.disconnect();
    io.disconnect();
    renderer.dispose();
    [geo, wire.geometry, ring.geometry, pGeo].forEach((g) => g.dispose());
    el.remove();
  };
}
