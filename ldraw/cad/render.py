"""Render actual LDraw triangles with an orthographic EGL camera."""

import moderngl
import numpy as np
from PIL import Image, ImageDraw

from ldraw.cad.geometry import X, Y, Z


class Renderer:
    def __init__(self, library, size=(1260, 900)):
        self.lib = library
        self.size = size
        self.context = moderngl.create_standalone_context(backend="egl")
        self.context.enable(moderngl.DEPTH_TEST)
        self.program = self.context.program(vertex_shader="""
            #version 330
            in vec3 coordinates;
            in vec3 surface_normal;
            in vec3 brick_color;
            out vec3 n;
            out vec3 color;
            void main() {
                gl_Position = vec4(coordinates, 1.0);
                n = surface_normal;
                color = brick_color;
            }
        """, fragment_shader="""
            #version 330
            in vec3 n;
            in vec3 color;
            out vec4 result;
            void main() {
                vec3 normal = normalize(n);
                // Use two-sided lighting for LDraw parts with non-certified surfaces.
                if (!gl_FrontFacing) normal = -normal;
                float key = max(dot(normal, normalize(vec3(-0.55, 0.85, 0.67))), 0.0);
                float fill = max(dot(normal, normalize(vec3(0.90, 0.15, 0.40))), 0.0);
                vec3 rgb = color * (0.63 + 0.33 * key + 0.14 * fill) + 0.10 * key;
                result = vec4(rgb, 1.0);
            }
        """)
        self.frame = self.context.simple_framebuffer(tuple(v * 2 for v in size))

    def scene(self, placements):
        faces, colors = [], []
        for part in placements:
            mesh, vertex_colors = self.lib.mesh(part.part)
            faces.append(mesh @ part.r.T + part.p)
            colors.append(np.where(vertex_colors == 16, part.color, vertex_colors))
        color_codes = np.concatenate(colors)
        palette = {int(code): tuple(self.lib.colors.get(code, ("Current", b"\x86\x91\xa0"))[1])
                   for code in np.unique(color_codes)}
        colors = np.zeros((len(color_codes), 3), dtype=np.float32)
        for code, rgb in palette.items():
            colors[color_codes == code] = np.array(rgb) / 255
        return np.concatenate(faces), colors

    def surface_normals(self, placements, view, camera):
        normals = np.cross(view[:, 1] - view[:, 0], view[:, 2] - view[:, 0])
        normals = np.repeat(normals[:, None, :], 3, axis=1)
        start = 0
        for placement in placements:
            triangles, _ = self.lib.mesh(placement.part)
            end = start + len(triangles)
            smooth = self.lib.smooth_shell_normals(placement.part)
            if smooth is not None:
                normals[start:end] = smooth @ (camera @ placement.r).T
            start = end
        return normals

    def save(self, positions, path, forward, up, title, *, annotate=None):
        positions = list(positions)
        faces, colors = self.scene(positions)
        forward = np.asarray(forward, dtype=float)
        forward /= np.linalg.norm(forward)
        right = np.cross(up, forward)
        right /= np.linalg.norm(right)
        up = np.cross(forward, right)
        camera = np.stack((right, up, forward))
        view = faces @ camera.T
        low, high = view.min(axis=(0, 1)), view.max(axis=(0, 1))
        view -= (high + low) / 2
        width, height = self.size
        aspect = width / height
        scale = 1.10 * max((high[0] - low[0]) / aspect, high[1] - low[1])
        normalized = view * (2 / (aspect * scale), 2 / scale, -1.8 / max(high[2] - low[2], 1))
        normalized[:, :, 1] -= .065
        normals = self.surface_normals(positions, view, camera)
        values = np.concatenate((normalized,
                                 normals,
                                 np.repeat(colors[:, None, :], 3, axis=1)), axis=2)
        buffer = self.context.buffer(values.astype("f4").tobytes())
        vertices = self.context.vertex_array(self.program, [
            (buffer, "3f 3f 3f", "coordinates", "surface_normal", "brick_color")
        ])
        self.frame.use()
        self.frame.clear(0.92, 0.94, 0.96, 1)
        vertices.render(moderngl.TRIANGLES)
        image = Image.frombytes("RGB", self.frame.size, self.frame.read(components=3, alignment=1))
        image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize(self.size, Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, width, 34), fill=(23, 36, 52))
        draw.text((15, 10), title, fill=(255, 255, 255))
        if annotate is not None:
            def project(point):
                x, y, _ = np.asarray(point) @ camera.T - (high + low) / 2
                return width / 2 + x * height / scale, height / 2 + .0325 * height - y * height / scale

            annotate(draw, project)
        image.save(path, optimize=True)
        vertices.release()
        buffer.release()

    def overview(self, kart, output):
        output.mkdir(parents=True, exist_ok=True)
        for file, angle, forward, up, title in (
            ("isometric", 0, (1, -1, 1), -Y, "Front three-quarter"),
            ("rear-isometric", 0, (-1, -1, -1), -Y, "Rear three-quarter"),
            ("top", 0, -Y, Z, "Top orthographic"),
            ("side", 0, X, -Y, "Side orthographic"),
            ("front", 0, Z, -Y, "Front orthographic"),
            ("steering-left", -kart.steer_limit, -Y, Z, "Top orthographic at left command limit"),
            ("steering-right", kart.steer_limit, -Y, Z, "Top orthographic at right command limit"),
        ):
            self.save(kart.flat(angle), output / f"{file}.png", forward, up, f"72037 RC chassis  |  {title}")
