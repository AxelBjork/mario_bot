import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { Line2 } from 'three/addons/lines/Line2.js';
import { LineGeometry } from 'three/addons/lines/LineGeometry.js';
import { LineMaterial } from 'three/addons/lines/LineMaterial.js';

// Fixed decoration in the floor texture, below all editable geometry and tags.
// Seed the pattern so moving an anchor or receiving a pose never shakes the grass.
function landscape(ctx, box, unit) {
  let seed = 41;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const circle = (x, y, r, color) => {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  };
  const cell = Math.max(.25, unit * 30);
  ctx.fillStyle = '#ffffff10';
  for (let x = Math.floor(box.x / cell); x * cell < box.x + box.width; x++) {
    for (let y = Math.floor(box.y / cell); y * cell < box.y + box.height; y++) {
      if ((x + y) % 2 === 0) ctx.fillRect(x * cell, y * cell, cell, cell);
    }
  }
  for (let i = 0; i < 170; i++) {
    const x = box.x + random() * box.width;
    const y = box.y + random() * box.height;
    const size = cell * (.04 + random() * .05);
    if (i % 7 === 0) {
      for (let j = 0; j < 5; j++) {
        const angle = j * Math.PI * .4;
        circle(x + size * Math.cos(angle), y + size * Math.sin(angle), size * .72, '#fffedb');
      }
      circle(x, y, size * .68, '#ffbe1c');
    } else {
      ctx.fillStyle = i % 2 ? '#28865047' : '#f1ff9f70';
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x - size, y - size * 1.4);
      ctx.lineTo(x + size * .25, y - size * .6);
      ctx.lineTo(x + size * 1.5, y - size * 1.7);
      ctx.lineTo(x + size, y);
      ctx.fill();
    }
  }

  // Rounded tree canopies at the edges frame the circuit without hiding the track.
  function tree(x, y, r, lime) {
    circle(x + .24 * r, y + .42 * r, 1.04 * r, '#195f5742');
    circle(x, y, r, '#147b53');
    const crown = ctx.createRadialGradient(x - r * .34, y - r * .5, r * .05, x, y, r);
    crown.addColorStop(0, lime ? '#dafa65' : '#96ed63');
    crown.addColorStop(.7, lime ? '#84d435' : '#42be55');
    crown.addColorStop(1, lime ? '#359636' : '#15934b');
    circle(x, y - .12 * r, .98 * r, crown);
    for (const [dx, dy, size] of [[-.43, -.35, .39], [.34, -.15, .48], [-.17, .17, .48]]) {
      circle(x + dx * r, y + dy * r, size * r, '#2b7d362b');
      circle(x + dx * r, y + (dy - .12) * r, size * r, '#d4fc7660');
    }
    circle(x - .38 * r, y - .63 * r, r * .13, '#f4ffa483');
  }
  for (const [u, v, r] of [[.016, .12, 1], [.049, .195, .65], [.06, .054, .78],
    [.986, .04, 1], [.951, .121, .77], [.999, .178, .62], [.976, .72, 1], [.945, .79, .58],
    [.014, .84, .74], [.056, .93, .95], [.004, .995, .69]]) {
    tree(box.x + u * box.width, box.y + v * box.height, r * Math.min(box.width * .047, box.height * .08), r < .8);
  }
}

// The SVG editor and ground plane share the same metre coordinates and paths.
// Bake the static layers only when the view, draft or visible tags change.
function paintFloor(canvas, map, floor, scale) {
  const box = map.viewBox.baseVal;
  const ctx = canvas.getContext('2d');
  const unit = box.width / map.clientWidth;
  ctx.setTransform(scale / unit, 0, 0, canvas.height / box.height, 0, 0);
  ctx.translate(-box.x, -box.y);
  const gradient = ctx.createRadialGradient(box.x + box.width / 2, box.y + box.height / 2, 0,
    box.x + box.width / 2, box.y + box.height / 2, box.width * .66);
  gradient.addColorStop(0, '#98df61');
  gradient.addColorStop(1, '#51be77');
  ctx.fillStyle = gradient;
  ctx.fillRect(box.x, box.y, box.width, box.height);
  landscape(ctx, box, unit);
  ctx.lineCap = ctx.lineJoin = 'round';
  function stroke(path, color, width, dash = []) {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash.map(d => d * unit));
    ctx.stroke(path);
  }
  const path = id => new Path2D(map.querySelector('#' + id).getAttribute('d') ?? '');
  for (const [step, color] of [[.1, '#f5ffd625'], [.5, '#19634c33']]) {
    if (step < unit * 5) continue;
    const grid = new Path2D();
    for (let x = Math.ceil(box.x / step) * step; x < box.x + box.width; x += step) {
      grid.moveTo(x, box.y);
      grid.lineTo(x, box.y + box.height);
    }
    for (let y = Math.ceil(box.y / step) * step; y < box.y + box.height; y += step) {
      grid.moveTo(box.x, y);
      grid.lineTo(box.x + box.width, y);
    }
    stroke(grid, color, unit * .8);
  }
  stroke(path('map-axes'), '#155b4c66', unit);
  for (const node of map.querySelectorAll('[data-tag]')) {
    const pose = floor.tags[node.dataset.tag];
    ctx.save();
    ctx.translate(pose.x, -pose.y);
    ctx.rotate(-pose.yaw);
    ctx.scale(floor.tag_size / 8, floor.tag_size / 8);
    ctx.fillStyle = node.dataset.visible === 'true' ? '#165bfc' : '#83919b';
    ctx.fillRect(-5.85, -5.85, 11.7, 11.7);
    ctx.fillStyle = '#fffef9';
    ctx.fillRect(-5, -5, 10, 10);
    ctx.fillStyle = '#172328';
    ctx.fillRect(-4, -4, 8, 8);
    ctx.fillStyle = '#fffef9';
    ctx.fill(new Path2D(node.querySelector('path').getAttribute('d')));
    ctx.restore();
  }

  const track = path('track-lane');
  const width = Number(map.querySelector('#track-lane').getAttribute('stroke-width'));
  ctx.save();
  ctx.translate(.009, .023);
  stroke(track, '#20564c66', width + .116);
  ctx.restore();
  stroke(track, '#283d53', width + .092);
  stroke(track, '#fffef1', width + .073);
  ctx.lineCap = 'butt';
  stroke(track, '#f83d48', width + .073, [15, 15]);
  ctx.lineCap = 'round';
  stroke(track, '#26304c', width);
  stroke(track, '#e0e5f0', width * .945);
  stroke(track, '#424b64', width * .912);
  stroke(path('track-center'), '#ffffff80', 1.6 * unit, [6, 8]);
  const start = map.querySelector('#start-line').transform.baseVal.getItem(0).matrix;
  // The start line has a translation followed by the tangent rotation.
  ctx.save();
  ctx.translate(start.e, start.f);
  ctx.rotate(map.querySelector('#start-line').transform.baseVal.getItem(1).angle * Math.PI / 180);
  const cell = width / 14;
  for (let i = 0; i < 28; i++) {
    ctx.fillStyle = (i + Math.floor(i / 14)) % 2 ? '#f6f7ed' : '#15202a';
    ctx.fillRect((Math.floor(i / 14) - 1) * cell, (i % 14 - 7) * cell, cell, cell);
  }
  ctx.restore();
  stroke(path('planned-trail'), '#ffe459a0', 1.2 * unit);
  if (map.querySelector('#ghost-track').getAttribute('visibility') === 'visible') {
    stroke(path('ghost-lane'), '#4243f58a', width);
    stroke(path('ghost-center'), '#ffffff', 2 * unit, [5, 5]);
  }
}

function contactShadow() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 64;
  const ctx = canvas.getContext('2d');
  const shade = ctx.createRadialGradient(32, 32, 8, 32, 32, 32);
  shade.addColorStop(0, '#000b');
  shade.addColorStop(1, '#0000');
  ctx.fillStyle = shade;
  ctx.fillRect(0, 0, 64, 64);
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(.4, .58),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(canvas), transparent: true, depthWrite: false }));
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.set(0, .003, .115);
  return mesh;
}

export async function createScene(map, floor, tilt, onLoss) {
  const canvas = document.createElement('canvas');
  const context = canvas.getContext('webgl2', { antialias: true, alpha: false });
  if (!context) throw Error('WebGL 2 unavailable');
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const { scene: model } = await loader.loadAsync(new URL('kart-v5.glb',import.meta.url).href);
  const renderer = new THREE.WebGLRenderer({ canvas, context });
  canvas.setAttribute('aria-hidden', 'true');
  canvas.addEventListener('webglcontextlost', onLoss, { once: true });
  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera();
  const light = new THREE.DirectionalLight('#fff4e1', 2.4);
  light.position.set(-2, 5, 3);
  scene.add(light, new THREE.HemisphereLight('#ffffff', '#b6c9df', 2.1));
  model.traverse(child => {
    if (child.isMesh) {
      child.material.flatShading = true;
      child.material.roughness = .68;
    }
  });
  model.add(contactShadow());
  scene.add(model);

  const buffer = document.createElement('canvas');
  const texture = new THREE.CanvasTexture(buffer);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.generateMipmaps = false;
  texture.minFilter = THREE.LinearFilter;
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(), new THREE.MeshBasicMaterial({ map: texture }));
  ground.rotation.x = -Math.PI / 2;
  scene.add(ground);
  const trail = new Line2(new LineGeometry(), new LineMaterial({ color: '#ffdf2d', linewidth: 3.5 }));
  trail.visible = model.visible = false;
  scene.add(trail);
  let result;
  let scale;
  function paint() {
    paintFloor(buffer, map, floor, scale);
    texture.needsUpdate = true;
    renderer.render(scene, camera);
  }
  function resize() {
    const box = map.viewBox.baseVal;
    const cx = box.x + box.width / 2;
    const cz = box.y + box.height / 2;
    scale = Math.min(devicePixelRatio, 2, 4096 / Math.max(map.clientWidth, map.clientHeight));
    renderer.setPixelRatio(scale);
    renderer.setSize(map.clientWidth, map.clientHeight, false);
    // WebGL texture storage is immutable once uploaded.
    if (buffer.width !== canvas.width || buffer.height !== canvas.height) texture.dispose();
    buffer.width = canvas.width;
    buffer.height = canvas.height;
    const half = box.height * Math.cos(tilt) / 2;
    const distance = Math.max(box.width, box.height, 1) * 2;
    Object.assign(camera, { left: -box.width / 2, right: box.width / 2, top: half, bottom: -half, far: distance * 2 });
    camera.position.set(cx, distance * Math.cos(tilt), cz + distance * Math.sin(tilt));
    camera.lookAt(cx, 0, cz);
    camera.updateProjectionMatrix();
    ground.position.set(cx, 0, cz);
    ground.scale.set(box.width, box.height, 1);
    paint();
  }
  function move(trace, pose, index) {
    if (result !== trace) {
      result = trace;
      const points = trace.commands.flatMap(({ actual_pose: p }) => [p.x, .001, -p.y]);
      points.push(trace.final_pose.x, .001, -trace.final_pose.y);
      trail.geometry.dispose();
      trail.geometry = new LineGeometry().setPositions(points);
      trail.visible = model.visible = true;
    }
    trail.geometry.instanceCount = index;
    model.position.set(pose.x, 0, -pose.y);
    model.rotation.y = Math.PI / 2 + pose.yaw;
    renderer.render(scene, camera);
  }
  resize();
  map.before(canvas);
  return { resize, paint, move };
}

// A separate sensor scene. No map overlays, editor handles or pose estimates
// are painted into the detector's input. Map (x, y, z) maps to Three (x, z, -y).
export async function createVideoScene(course, vision) {
  const { width, height, fx, fy, cx, cy } = course.camera;
  const canvas = new OffscreenCanvas(width, height);
  const context = canvas.getContext('webgl2', { antialias: true, alpha: false });
  if (!context) throw Error('WebGL 2 unavailable. Select Synthetic markers.');
  const renderer = new THREE.WebGLRenderer({ canvas, context });
  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#56ac6d');
  const camera = new THREE.PerspectiveCamera();
  const near = .03;
  camera.projectionMatrix.makePerspective(-cx * near / fx, (width - cx) * near / fx,
    cy * near / fy, (cy - height) * near / fy, near, 150);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  const light = new THREE.DirectionalLight('#fff4e1', 2.4);
  light.position.set(-2, 5, 3);
  scene.add(light, new THREE.HemisphereLight('#ffffff', '#b6c9df', 2.1));
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const { scene: model } = await loader.loadAsync(new URL('kart-v5.glb',import.meta.url).href);
  const kart = new THREE.Group();
  model.rotation.y = Math.PI / 2;
  kart.add(model);
  scene.add(kart);
  const vector = ([x,y,z]) => new THREE.Vector3(x,z,-y);
  const points = course.path;
  const bounds = new THREE.Box3().setFromPoints(points.map(([x,y]) => vector([x,y,0])));
  const center = bounds.getCenter(new THREE.Vector3());
  const span = Math.max(bounds.max.x - bounds.min.x, bounds.max.z - bounds.min.z) + 5;
  const floor = new OffscreenCanvas(2048,2048);
  const ctx = floor.getContext('2d');
  const scale = floor.width / span;
  const box = {x:center.x - span/2, y:center.z - span/2, width:span, height:span};
  ctx.scale(scale,scale);
  ctx.translate(-box.x,-box.y);
  ctx.fillStyle = '#56ac6d';
  ctx.fillRect(box.x,box.y,span,span);
  landscape(ctx,box,1/scale);
  ctx.beginPath();
  for (const [x,y] of points) ctx.lineTo(x,-y);
  ctx.closePath();
  ctx.lineJoin = 'round';
  for (const [width,color,dash] of [[course.lane_width+.07,'#fff',[]],
    [course.lane_width+.07,'#dc4141',[.14,.14]],[course.lane_width,'#49566e',[]],[.012,'#f8e384',[.085,.08]]]) {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.stroke();
  }
  function plane(surface, w, h) {
    const map = new THREE.CanvasTexture(surface);
    map.colorSpace = THREE.SRGBColorSpace;
    map.anisotropy = 4;
    return new THREE.Mesh(new THREE.PlaneGeometry(w,h), new THREE.MeshBasicMaterial({map}));
  }
  const ground = plane(floor,span,span);
  ground.rotation.x = -Math.PI/2;
  ground.position.copy(center);
  scene.add(ground);

  const markers = new Map();
  function marker(id,size) {
    // Use OpenCV's actual dictionary, including a one-cell white margin.
    const texture = new OffscreenCanvas(120,120);
    const corners = [[11.5,11.5],[107.5,11.5],[107.5,107.5],[11.5,107.5]];
    texture.getContext('2d').putImageData(vision.pixels({width:120,height:120,tags:[{id:+id,corners}]}),0,0);
    const mesh = plane(texture,size*1.25,size*1.25);
    mesh.material.map.minFilter = THREE.LinearFilter;
    mesh.material.map.generateMipmaps = false;
    mesh.material.map.anisotropy = 1;
    markers.set(+id,mesh);
    return mesh;
  }
  for (const [id,p] of Object.entries(course.floor.tags)) {
    const tag = marker(id,course.floor.tag_size);
    tag.position.set(p.x,.0001,-p.y);
    tag.rotation.order = 'YXZ';
    tag.rotation.set(-Math.PI/2,p.yaw,0);
    scene.add(tag);
  }
  // A continuous light backing keeps the outer paper edge from competing
  // with the black border during sub-pixel corner refinement.
  const rack = new THREE.Mesh(new THREE.PlaneGeometry(course.rig.wheelbase*.8+.28,.28),
    new THREE.MeshBasicMaterial({color:0xffffff}));
  rack.position.set(course.rig.wheelbase*.4-.0075,.319,0);
  rack.rotation.x = -Math.PI/2;
  kart.add(rack);
  for (const [id,points] of Object.entries(course.rig.markers)) {
    const [a,b,,d] = points.map(vector);
    const right = b.clone().sub(a);
    const up = a.clone().sub(d).normalize();
    const tag = marker(id,right.length());
    tag.position.lerpVectors(b,d,.5);
    tag.setRotationFromMatrix(new THREE.Matrix4().makeBasis(right.normalize(),up,
      new THREE.Vector3().crossVectors(right,up)));
    kart.add(tag);
  }
  return ({ view, axes, truth, frame }, next, fraction) => {
    if (context.isContextLost()) throw Error('Camera WebGL context lost');
    kart.position.set(truth.x,0,-truth.y);
    kart.rotation.y = truth.yaw;
    camera.position.set(view.x,view.height,-view.y);
    const [right,down,forward] = axes.map(vector);
    camera.setRotationFromMatrix(new THREE.Matrix4().makeBasis(right,down.negate(),forward.negate()));
    if (next && fraction > 0) {
      const {x,y,height} = next.view;
      const [r,d,f] = next.axes.map(vector);
      camera.position.lerp(new THREE.Vector3(x,height,-y),fraction);
      camera.quaternion.slerp(new THREE.Quaternion().setFromRotationMatrix(
        new THREE.Matrix4().makeBasis(r,d.negate(),f.negate())),fraction);
      kart.position.lerp(new THREE.Vector3(next.truth.x,0,-next.truth.y),fraction);
      kart.quaternion.slerp(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),
        next.truth.yaw),fraction);
    }
    for (const [id,mesh] of markers) mesh.visible = frame.tags.some(t => t.id === id);
    renderer.render(scene,camera);
    return canvas;
  };
}
