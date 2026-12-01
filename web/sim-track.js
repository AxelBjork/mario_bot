// The editor uses a few anchors. Sample a closed Catmull–Rom curve for driving.
export function sampleLoop(anchors) {
  const at = i => anchors[(i + anchors.length) % anchors.length];
  return anchors.flatMap((start, i) => {
    const previous = at(i - 1);
    const end = at(i + 1);
    const next = at(i + 2);
    const steps = Math.max(3, Math.min(64, Math.ceil(Math.hypot(end[0] - start[0], end[1] - start[1]) / 0.11)));
    return Array.from({ length: steps }, (_, j) => {
      if (j === 0) return start;
      const t = j / steps;
      return start.map((a, axis) => {
        const b = end[axis];
        const incoming = (b - previous[axis]) / 2;
        const outgoing = (next[axis] - a) / 2;
        return a + t * (incoming + t * (3 * (b - a) - 2 * incoming - outgoing
          + t * (2 * (a - b) + incoming + outgoing)));
      });
    });
  });
}
