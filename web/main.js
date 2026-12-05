// SPINE-1 page: film hero + live engine you can turn, recolour and pull apart.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const $ = (s) => document.querySelector(s);
const fmt = (n) => n.toLocaleString("en-US");

// ------------------------------------------------------------------ hero
const film = $("#film");
$("#ignite").addEventListener("click", () => {
  film.currentTime = 0;
  film.play().catch(() => {
    // no film rendered yet: jump to the live engine and start it turning instead
    $("#explore").scrollIntoView({ behavior: "smooth" });
    setSpin(true);
  });
});

// ------------------------------------------------------------------ renderer
const canvas = $("#three");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });  // alpha: let the page gradient show behind the engine
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
const scene = new THREE.Scene();
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
const camera = new THREE.PerspectiveCamera(35, 1, 0.05, 100);
camera.position.set(-2.2, 2.0, 5.4);
const controls = new OrbitControls(camera, canvas);
controls.target.set(2.0, 0, 0);
controls.enableDamping = true;
controls.minDistance = 1.2;
controls.maxDistance = 14;
const key = new THREE.DirectionalLight(0xfff4e6, 2.2);
key.position.set(-3, 5, 4);
scene.add(key, new THREE.HemisphereLight(0xc9d6ff, 0x101522, 0.6));

function resize() {
  const r = canvas.parentElement.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false);
  camera.aspect = r.width / r.height;
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(canvas.parentElement);

// ------------------------------------------------------------------ state
let manifest = null;
let engine = null;               // THREE.Group of the loaded glTF
const nodes = [];                // { mesh, owner, section, rotor, base }
const rotors = new Set();        // nodes that spin round the engine axis
let mode = "material";
let explode = 0;
let spinning = false;
let selected = null;
const sectionMats = {};
const partMat = new THREE.MeshStandardMaterial({ vertexColors: true, metalness: 0.25, roughness: 0.45 });

function pickDetail() {
  const saved = localStorage.getItem("spine1-detail");
  if (saved) return saved;
  const weak = /Mobi|Android/i.test(navigator.userAgent) || (navigator.deviceMemory || 8) < 4 || (navigator.hardwareConcurrency || 8) <= 4;
  return weak ? "light" : "heavy";
}

async function init() {
  manifest = await (await fetch("assets/manifest.json")).json();
  const pieces = manifest.sections.reduce((a, s) => a + s.pieces, 0);
  $("#hero-pieces").textContent = fmt(pieces);
  $("#n-pieces").textContent = fmt(pieces);
  $("#n-sections").textContent = manifest.sections.length;
  for (const s of manifest.sections) sectionMats[s.id] = new THREE.MeshStandardMaterial({ color: s.colour, metalness: 0.35, roughness: 0.4 });
  buildSectionList();
  await load(pickDetail());
}

async function load(detail) {
  document.querySelectorAll("[data-detail]").forEach((b) => b.classList.toggle("on", b.dataset.detail === detail));
  $("#loading").style.display = "grid";
  if (engine) { scene.remove(engine); nodes.length = 0; rotors.clear(); }
  const gltf = await new GLTFLoader().loadAsync(`assets/${manifest.files[detail]}`);
  engine = gltf.scene;
  let tris = 0;
  engine.traverse((o) => {
    if (!o.isMesh) return;
    const owner = o.parent && o.parent !== engine && !o.parent.isScene ? o.parent : o;  // multi-material meshes come as a group
    const name = owner.name || o.name;
    const section = name.replace("__rotor", "").replace(/_\d+$/, "");
    const mats = (Array.isArray(o.material) ? o.material : [o.material]).map((m) => { const c = m.clone(); c.vertexColors = false; return c; });
    o.material = Array.isArray(o.material) ? mats : mats[0];
    o.userData.origMats = o.material;
    nodes.push({ mesh: o, owner, section, rotor: name.includes("__rotor"), base: owner.position.clone() });
    if (name.includes("__rotor")) rotors.add(owner);
    tris += o.geometry.index ? o.geometry.index.count / 3 : o.geometry.attributes.position.count / 3;
  });
  scene.add(engine);
  $("#n-tris").textContent = fmt(Math.round(tris));
  $("#loading").style.display = "none";
  applyMode();
  applyExplode();
}

// ------------------------------------------------------------------ modes
function applyMode() {
  for (const n of nodes) {
    if (mode === "material") n.mesh.material = n.mesh.userData.origMats;
    else if (mode === "section") n.mesh.material = sectionMats[n.section] || partMat;
    else n.mesh.material = partMat;
  }
  highlight();
}

function applyExplode() {
  const order = Object.fromEntries(manifest.sections.map((s) => [s.id, s.explode_order]));
  const mid = (manifest.sections.length - 1) / 2;
  const seen = new Set();
  for (const n of nodes) {
    if (seen.has(n.owner)) continue;
    seen.add(n.owner);
    const k = n.section === "externals" ? 0 : (order[n.section] ?? mid) - mid;
    n.owner.position.x = n.base.x + k * 0.55 * explode;
    n.owner.position.y = n.base.y + (n.section === "externals" ? 0.9 * explode : 0);
  }
}

function highlight() {
  for (const n of nodes) {
    const mats = Array.isArray(n.mesh.material) ? n.mesh.material : [n.mesh.material];
    for (const m of mats) {
      if (!m.emissive) continue;
      if (m === partMat || Object.values(sectionMats).includes(m)) continue;
      m.emissive.set(selected && n.section === selected ? 0x5a2800 : 0x000000);
    }
  }
  for (const [id, m] of Object.entries(sectionMats)) m.emissive.set(selected === id ? 0x331400 : 0x000000);
  document.querySelectorAll("#sections li").forEach((li) => li.classList.toggle("on", li.dataset.id === selected));
}

function select(id) {
  selected = id;
  const s = manifest.sections.find((x) => x.id === id);
  if (!s) return;
  const rows = s.parts.map((p) => `<tr><td>${p.id.replaceAll("_", " ")}</td><td>${p.pieces} × ${p.material.replaceAll("_", " ")}</td></tr>`).join("");
  const t = s.triangles || {};
  $("#info").innerHTML = `<h3>${s.label}</h3><p>${s.blurb}</p>
    <p><b>${fmt(s.pieces)}</b> pieces · ${fmt(t.heavy || 0)} triangles full, ${fmt(t.light || 0)} light</p>
    <table>${rows}</table>`;
  highlight();
}

function buildSectionList() {
  const ol = $("#sections");
  for (const s of manifest.sections) {
    const li = document.createElement("li");
    li.dataset.id = s.id;
    li.innerHTML = `<span class="chip" style="background:${s.colour}"></span>${s.label}<span class="count">${fmt(s.pieces)}</span>`;
    li.addEventListener("click", () => select(s.id));
    ol.appendChild(li);
  }
}

// ------------------------------------------------------------------ controls
document.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
  mode = b.dataset.mode;
  document.querySelectorAll("[data-mode]").forEach((x) => x.classList.toggle("on", x === b));
  applyMode();
}));
document.querySelectorAll("[data-detail]").forEach((b) => b.addEventListener("click", () => {
  localStorage.setItem("spine1-detail", b.dataset.detail);
  load(b.dataset.detail);
}));
$("#explode").addEventListener("input", (e) => { explode = +e.target.value; applyExplode(); });
function setSpin(on) { spinning = on; $("#spin").classList.toggle("on", on); }
$("#spin").addEventListener("click", () => setSpin(!spinning));

const ray = new THREE.Raycaster();
let down = null;
canvas.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; });
canvas.addEventListener("pointerup", (e) => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;  // it was a drag, not a click
  const r = canvas.getBoundingClientRect();
  ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
  const hit = ray.intersectObjects(nodes.map((n) => n.mesh), false)[0];
  if (hit) select(nodes.find((n) => n.mesh === hit.object).section);
});

// ------------------------------------------------------------------ loop
const clock = new THREE.Clock();
renderer.setAnimationLoop(() => {
  const dt = clock.getDelta();
  if (spinning) for (const o of rotors) o.rotation.x += dt * 6;
  controls.update();
  renderer.render(scene, camera);
});

init().catch((err) => {
  $("#loading").textContent = "Could not load the engine. Run blender/export_web.py first, then serve this folder (see README).";
  console.error(err);
});
