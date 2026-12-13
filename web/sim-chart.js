// Display the installed trace at the playback clock. Never change its samples.
const el = id => document.getElementById(id);
const selector = el('trace-metric');
const series = [
  { path: el('speed-profile-line'), legend: el('trace-primary') },
  { path: el('trace-other'), legend: el('trace-secondary') },
];
const degrees = 180 / Math.PI;
const metrics = {
  speed: [' m/s', 2, 'Actual', 'Target', s => s.actual_speed_mps, s => s.command?.speed],
  steering: ['°', 1, 'Actual', 'Target', s => s.actual_steering_rad * degrees, s => s.command?.steering * degrees],
  pwm: ['%', 1, 'Applied mean', 'Requested', s => (s.left_pwm + s.right_pwm) * 50, s => s.requested_pwm * 100],
  current: [' A', 2, 'Left', 'Right', s => s.left_current_a, s => s.right_current_a],
  acceleration: [' g', 3, 'Forward', 'Lateral', s => s.longitudinal_accel_g, s => s.lateral_accel_g],
  error: [' mm', 1, 'Distance', null, s => s.cross_track_error_m * 1000],
  age: [' ms', 0, 'Pose age', null, (s, i, run) => i * run.result.step_ms - run.captures[i]],
};
let current;
let selectedTime = 0;

export function installChart(run) {
  current = run;
  const { x, y } = run.result.final_pose;
  run.finalError = Math.min(...run.path.map(([ax, ay], index) => {
    const [bx, by] = run.path[(index + 1) % run.path.length];
    const dx = bx - ax;
    const dy = by - ay;
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)));
    return Math.hypot(x - ax - t * dx, y - ay - t * dy);
  }));
  selectedTime = 0;
  let latest;
  run.captures = run.result.commands.map(frame => {
    latest = frame.detection_captured_ms ?? latest;
    return latest;
  });
  run.captures.push(latest);
  selector.querySelector('[value="age"]').hidden = !run.trial;
  if (!run.trial && selector.value === 'age') selector.value = 'speed';
  selector.disabled = false;
  const markers = el('reversal-markers');
  markers.replaceChildren();
  let previous = 0;
  for (const [index, frame] of run.result.commands.entries()) {
    if (frame.recovery_active && frame.requested_pwm * previous < 0) {
      const marker = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      const x = 300 * index / run.result.commands.length;
      marker.setAttribute('x1', x);
      marker.setAttribute('x2', x);
      marker.setAttribute('y2', 80);
      markers.append(marker);
    }
    previous = frame.requested_pwm;
  }
  el('reversal-legend').hidden = !markers.childElementCount;
  draw();
}

function draw() {
  const { commands, final_state } = current.result;
  const samples = [...commands, { ...final_state, cross_track_error_m: current.finalError }];
  const [unit, precision, first, second, a, b] = metrics[selector.value];
  let low = 0;
  let high = 0;
  for (const [i, read] of [a, b].entries()) {
    const line = series[i];
    line.legend.hidden = !read;
    line.legend.firstElementChild.textContent = i ? second : first;
    line.values = read ? samples.map((s, j) => read(s, j, current)) : [];
    line.hold = i === 1 && ['speed', 'steering', 'pwm'].includes(selector.value);
    for (const value of line.values) {
      if (!Number.isFinite(value)) continue;
      low = Math.min(low, value);
      high = Math.max(high, value);
    }
  }
  const age = selector.value === 'age';
  if (age) {
    for (let i = 1; i < samples.length; i++) {
      const previous = series[0].values[i - 1];
      if (Number.isFinite(previous)) high = Math.max(high, previous + current.result.step_ms);
    }
  }
  const y = value => (4 + 72 * (high - value) / (high - low || 1)).toFixed(2);
  el('speed-profile-zero').setAttribute('d', 'M 0 ' + y(0) + ' H 300');
  el('peak-speed').textContent = 'Peak ' + Math.max(high, -low).toFixed(precision) + unit;
  for (const line of series) {
    // Preserve short current spikes and sign changes even on a long run.
    const path = [];
    let connected = false;
    for (let i = 0; i < line.values.length; i++) {
      const value = line.values[i];
      const x = (300 * i / commands.length).toFixed(2);
      if (line.hold && connected) path.push('H ' + x);
      if (age && connected && value < line.values[i - 1]) {
        path.push('L ' + x + ' ' + y(line.values[i - 1] + current.result.step_ms));
      }
      if (Number.isFinite(value)) path.push((connected ? 'L ' : 'M ') + x + ' ' + y(value));
      connected = Number.isFinite(value);
    }
    const d = path.join(' ');
    line.path.setAttribute('d', d);
    if (line === series[0]) {
      el('trace-area').setAttribute('d', d && !age ? d + ' L 300 ' + y(0) + ' H 0 Z' : '');
    }
  }
  updateChart(selectedTime);
}

export function updateChart(elapsed) {
  selectedTime = elapsed;
  const [unit, precision] = metrics[selector.value];
  const position = elapsed / current.result.step_ms;
  const index = Math.floor(position);
  for (const line of series) {
    if (line.legend.hidden) continue;
    let value = line.values[index];
    const next = line.values[index + 1];
    if (selector.value === 'age') value = elapsed - current.captures[index];
    else if (!line.hold && Number.isFinite(next)) value += (next - value) * (position - index);
    line.legend.lastElementChild.textContent = Number.isFinite(value) ? value.toFixed(precision) + unit : '—';
  }
}

selector.addEventListener('change', draw);
