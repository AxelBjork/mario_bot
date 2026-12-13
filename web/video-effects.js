// Reconstructible perturbations in sensor space. The detector never sees annotations.
export function sensor(width, height, effects) {
  const surface = new OffscreenCanvas(width, height);
  const ctx = surface.getContext('2d', { willReadFrequently: true });
  const scratch = new OffscreenCanvas(width, height);
  const raw = scratch.getContext('2d');
  const { noise, blur, exposure, barrel, occlusion, compression } = effects;
  return async (input, frame, seed) => {
    if (input instanceof ImageData) raw.putImageData(input, 0, 0);
    else raw.drawImage(input, 0, 0);
    ctx.drawImage(scratch, 0, 0);
    if (blur) {
      // Approximate uniform horizontal camera motion over one exposure.
      for (let n = 1; n <= 6; n++) {
        ctx.globalAlpha = 1 / (n + 1);
        ctx.drawImage(scratch, ((n % 2 ? 1 : -1) * Math.ceil(n / 2) * blur) / 6, 0);
      }
      ctx.globalAlpha = 1;
    }
    if (occlusion) {
      ctx.fillStyle = '#464b51';
      ctx.fillRect(width * (0.5 - occlusion / 200), 0, (width * occlusion) / 100, height);
    }
    if (noise || barrel || exposure !== 1) {
      const pixels = ctx.getImageData(0, 0, width, height);
      const data = pixels.data;
      const source = barrel ? data.slice() : data;
      let state = (seed ^ Math.imul(Math.round(frame.at_ms) + 1, 2654435761)) >>> 0;
      for (let y = 0, i = 0; y < height; y++) {
        const dy = y - height / 2;
        for (let x = 0; x < width; x++, i += 4) {
          const dx = x - width / 2;
          const k = (barrel * (dx * dx + dy * dy)) / (width * width);
          const u = Math.round(x + dx * k),
            v = Math.round(y + dy * k);
          const j = barrel ? (u + width * v) * 4 : i;
          state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
          const change = noise * (state / 2147483648 - 1);
          for (let c = 0; c < 3; c++)
            data[i + c] = u < 0 || v < 0 || u >= width || v >= height ? 0 : source[j + c] * exposure + change;
        }
      }
      ctx.putImageData(pixels, 0, 0);
    }
    if (compression) {
      const blob = await surface.convertToBlob({ type: 'image/jpeg', quality: 1 - compression / 100 });
      const bitmap = await createImageBitmap(blob);
      ctx.drawImage(bitmap, 0, 0);
      bitmap.close();
    }
    return ctx.getImageData(0, 0, width, height);
  };
}
