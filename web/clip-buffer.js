// WebCodecs timestamps are microseconds. Only evict complete keyframe groups,
// so every retained interval is independently decodable.
export class ClipBuffer {
  constructor(maxBytes = 48 * 1024 ** 2) {
    this.maxBytes = maxBytes;
    this.packets = [];
    this.bytes = 0;
  }
  push(packet) {
    const packets = this.packets;
    if (!packets.length && packet.type !== 'key') return;
    packets.push(packet);
    this.bytes += packet.data.byteLength;
    while (packets.length && (this.bytes > this.maxBytes || this.duration > 120)) {
      do {
        this.bytes -= packets.shift().data.byteLength;
      } while (packets.length && packets[0].type !== 'key');
    }
  }
  get duration() {
    const last = this.packets.at(-1);
    return last ? (last.timestamp + last.duration - this.packets[0].timestamp) / 1e6 : 0;
  }
  select(seconds) {
    if (this.duration <= seconds) return this.packets;
    const cutoff = this.packets[0].timestamp + (this.duration - seconds) * 1e6;
    const first = this.packets.findIndex((p) => p.timestamp >= cutoff && p.type === 'key');
    if (first < 0) throw Error('No keyframe for this interval.');
    return this.packets.slice(first);
  }
}

// Keep recording pressure separate from the detector's own dropped frames.
export class ClipHealth {
  constructor(now) {
    this.start = now;
    this.fps = 15;
    this.slow = 0;
    this.ages = [];
    this.attempts = this.skipped = 0;
  }
  check(now) {
    if (now - this.start < 3000) return;
    const ages = this.ages.sort((a, b) => a - b);
    const stale = ages[Math.ceil(ages.length * 0.95) - 1] > 150;
    this.slow = stale ? this.slow + 1 : 0;
    const overloaded = this.skipped > this.attempts * 0.2;
    this.start = now;
    this.attempts = this.skipped = 0;
    this.ages = [];
    if (this.slow >= 2 || (overloaded && this.fps === 10)) return 'suspend';
    if (stale || overloaded) this.fps = 10;
  }
}
