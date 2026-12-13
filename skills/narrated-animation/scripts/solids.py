"""Bevelled solid geometry for the technical director. All coordinates are in world units."""

import os
import sys
from functools import lru_cache
from itertools import product
from math import cos, radians, sin, sqrt

import art
import numpy as np

VERT = """#version 330
in vec3 corner,normal,center,extent,color;
in vec2 rr;
out vec3 wp,norm,albedo;
uniform vec3 rightdir,updir,eye,sun,lightX,lightY;
uniform vec3 cam;
uniform int phase;
void main(){
  vec3 pp = corner * (extent - rr.x) + normal * rr.x;
  vec3 nn=normal;
  if (rr.x<0.0){pp=normal*extent; nn=normalize(normal/extent);}
  float c=cos(rr.y),s=sin(rr.y);
  mat3 rot=mat3(c,0,-s, 0,1,0, s,0,c);
  vec3 p=center+rot*pp;
  norm=rot*nn;wp=p;albedo=color;
  if (phase==0){
    gl_Position=vec4(dot(lightX,p)/12.,dot(lightY,p)/12.,-dot(sun,p)/32.,1.);
  }else{
    vec2 xy=cam.xy+cam.z*vec2(dot(rightdir,p),-dot(updir,p));
    gl_Position=vec4(xy/vec2(800.,450.)-vec2(1.),-dot(p,eye)/124.,1.);
  }
}
"""
FS = """#version 330
in vec3 wp,norm,albedo;
uniform vec3 sun,lightX,lightY,eye;
uniform sampler2D depthMap;
uniform vec2 size;
uniform int phase;
out vec4 frag;
void main(){
  if (phase==0){frag=vec4(1);return;}
  bool ground=albedo.r<0.;
  vec3 n=normalize(norm);
  vec2 uv=gl_FragCoord.xy/size;
  vec3 base=ground?mix(vec3(.89,.926,.932),vec3(.993,.981,.947),.66*uv.y+.13*(1.-uv.x)):albedo;
  vec3 samplept=wp+n*.008;
  vec2 q=vec2(dot(samplept,lightX),dot(samplept,lightY))/24.+.5;
  float depth=-dot(samplept,sun)/64.+.5;
  float sh=0.;
  if (all(lessThan(abs(q-vec2(.5)),vec2(.486)))){
    float r=(ground?.205:.052);
    float theta=6.283185*fract(52.982*fract(dot(gl_FragCoord.xy,vec2(0.06711056,0.00583715))));
    vec2 ray=vec2(cos(theta),sin(theta));
    float start=dot(n,lightX), finish=dot(n,lightY), nk=dot(n,sun);
    vec2 slope=vec2(start,finish)/max(.31,nk);
    float occ=0.;
    for(int j=0;j<16;j++){
      vec2 d=ray*(r*sqrt((float(j)+.5)/16.));
      float z=texture(depthMap,q+d/24.).r;
      float ddepth=64.*(depth-z)+dot(d,slope);
      occ+=smoothstep(.01,.06,ddepth);
      ray=mat2(-.73737,.67549,-.67549,-.73737)*ray;
    }
    sh=occ/16.;
  }
  vec3 col;
  if(ground){
    col=base*(1.-vec3(.178,.143,.127)*sh);
  }else{
    float lx=dot(n,normalize(vec3(-.45,.82,.32)));
    float sky=n.y*.5+.5;
    float fres=pow(1.-max(0.,dot(n,eye)),3.);
    vec3 h=normalize(sun+eye);
    float shine=pow(max(0.,dot(h,n)),35.)*.19;
    vec3 refl=reflect(-eye,n);
    float rim=smoothstep(.36,.61,refl.y)*.067;
    float shade=.69+.15*sky+.215*max(lx,0.)-.10*max(-lx,0.);
    float ao=.88+.12*smoothstep(-.03,.54,wp.y);
    col=base*shade*ao*(1.-.215*sh)+vec3(.93,.982,1.)*(rim+.10*fres+shine)*(1.-sh*.76);
    col+=vec3(.015,.025,.031)*max(n.x,0.);
  }
  frag=vec4(col.bgr,1);
}
"""


def basis(yaw, pitch):
    y, p = map(radians, (yaw, pitch))
    return (
        (cos(y), 0, -sin(y)),
        (-sin(y) * sin(p), cos(p), -cos(y) * sin(p)),
        (sin(y) * cos(p), sin(p), cos(y) * cos(p)),
    )


def mesh():
    points = []
    indices = []
    steps = 3
    corners = [
        (s, k / steps * s)
        for s in (-1, 1)
        for k in (range(steps, -1, -1) if s == -1 else range(steps + 1))
    ]
    dim = len(corners)
    for axis, dir in product(range(3), [-1, 1]):
        start = len(points)
        for j, (js, jv) in enumerate(corners):
            for i, (isg, iv) in enumerate(corners):
                c = [dir, isg, js]
                n = [dir, iv, jv]
                r = sqrt(1 + iv * iv + jv * jv)
                points.append([*c[axis:], *c[:axis], *[v / r for v in n[axis:] + n[:axis]]])
                if i and j:
                    k = start + j * dim + i
                    indices += [k - 1, k - dim - 1, k, k - dim - 1, k - dim, k]
    return np.array(points, "f4"), np.array(indices, "i4")


@lru_cache(128)
def to_rgb(h):
    return tuple(int(h[i : i + 2], 16) / 255 for i in (1, 3, 5))


class Geometry:
    def start(self, cx=800, cy=525, s=120, yaw=28, pitch=29):
        self.cx = cx
        self.cy = cy
        self.s = s
        self.right, self.up, self.eye = basis(yaw, pitch)
        self.els = []

    def xy(self, x, y, z):
        def dot(a):
            return a[0] * x + a[1] * y + a[2] * z

        return (self.cx + self.s * dot(self.right), self.cy - self.s * dot(self.up))

    def brick(self, x, y, z, w, h, d, col, r=0.025, rot=0):
        if min(h, w, d) < 0.0001:
            return
        c = to_rgb(col) if isinstance(col, str) else col
        self.els.append([x, y, z, w / 2, h / 2, d / 2, *c, min(r, w * 0.49, d * 0.49, h * 0.49), rot])

    def part(self, x, y, z, s=1, angle=0):
        co = cos(angle)
        si = sin(angle)

        def g(a, b, c, w, h, d, col, r=0.025, rot=0):
            self.brick(
                x + (co * a + si * c) * s,
                y + b * s,
                z + (-si * a + co * c) * s,
                w * s,
                h * s,
                d * s,
                col,
                r * s,
                angle + rot,
            )

        return g


@lru_cache(1)
def context():
    import moderngl as gl

    options = {"backend": "egl"} if sys.platform.startswith("linux") else {}
    return gl.create_standalone_context(require=330, **options)


class Studio(Geometry):
    def __init__(self, pixels):
        self.pixels = pixels
        self.h, self.w = pixels.shape[:2]
        import moderngl as gl

        self.ctx = ctx = context()
        self.prog = pg = ctx.program(vertex_shader=VERT, fragment_shader=FS)
        v, idx = mesh()
        self.inst = ctx.buffer(reserve=4097 * 11 * 4, dynamic=True)
        self.vao = ctx.vertex_array(
            pg,
            [
                (ctx.buffer(v.tobytes()), "3f 3f", "corner", "normal"),
                (self.inst, "3f 3f 3f 2f /i", "center", "extent", "color", "rr"),
            ],
            ctx.buffer(idx.tobytes()),
        )
        self.depth = ctx.depth_texture((1760, 1760))
        self.depth.compare_func = ""
        self.depth.filter = (gl.NEAREST, gl.NEAREST)
        self.shadow = ctx.framebuffer(depth_attachment=self.depth)
        self.r = ctx.simple_framebuffer((self.w, self.h), components=4, samples=min(4, ctx.max_samples))
        self.result = ctx.simple_framebuffer((self.w, self.h), components=4)
        pg["size"].value = (self.w, self.h)
        pg["depthMap"].value = 0
        for key, v in zip(["lightX", "lightY", "sun"], basis(-39, 62)):
            pg[key].value = v
        ctx.enable(gl.DEPTH_TEST)
        self.els = []

    def finish(self):
        for key, v in zip(["rightdir", "updir", "eye"], [self.right, self.up, self.eye]):
            self.prog[key].value = v
        self.prog["cam"].value = (self.cx, self.cy, self.s)
        count = len(self.els)
        self.brick(0, -0.55, 0, 220, 1, 220, (-1, -1, -1), 0)
        self.inst.write(np.array(self.els, "f4").tobytes())
        self.shadow.use()
        self.shadow.clear(depth=1.0)
        self.prog["phase"].value = 0
        if count:
            self.vao.render(instances=count)
        self.r.use()
        self.r.clear(0.925, 0.947, 0.945, 1.0, depth=1.0)
        self.depth.use(0)
        self.prog["phase"].value = 1
        self.vao.render(instances=count + 1)
        self.ctx.copy_framebuffer(self.result, self.r)
        self.result.read_into(self.pixels, components=4, alignment=4)


class Software(Geometry):
    """Orthographic fallback for machines without GL. Uses the same transforms and part data."""

    def __init__(self, pixels):
        self.pixels = pixels

    def finish(self):
        art.C.clear(art.col("#EEF1EF"))

        def rgb(c, k):
            return "#" + "".join(f"{int(255 * art.clamp(v * k)):02x}" for v in c)

        def depth(part):
            return sum(a * b for a, b in zip(part[:3], self.eye))

        for part in sorted(self.els, key=depth):
            x, y, z, w, h, d, r, g, b, rad, angle = part
            co, si = cos(angle), sin(angle)
            c = (r, g, b)
            if rad < 0:
                px, py = self.xy(x, y, z)
                art.oval(px, py, 2 * w * self.s, 2 * h * self.s, rgb(c, 0.97))
                continue
            pts = [
                self.xy(x + co * u + si * v, y + height, z - si * u + co * v)
                for height in [-h, h]
                for u, v in [(-w, -d), (w, -d), (w, d), (-w, d)]
            ]
            for i, (nx, nz) in enumerate([(-si, -co), (co, -si), (si, co), (-co, si)]):
                if nx * self.eye[0] + nz * self.eye[2] > 0:
                    j = (i + 1) % 4
                    art.shape(
                        [pts[i], pts[j], pts[j + 4], pts[i + 4]],
                        rgb(c, 0.74 + 0.09 * nz - 0.04 * nx),
                        None,
                    )
            art.shape(pts[4:], rgb(c, 1.03), None)


@lru_cache(1)
def backend():
    if os.environ.get("NARRATED_SOFTWARE_3D") == "1":
        return Software, "software requested"
    try:
        # Check shader compilation before any speech service is called.
        Studio(np.empty((36, 64, 4), np.uint8))
    # Context providers raise platform-specific exceptions, including plain Exception.
    except Exception as exc:  # noqa: BLE001
        return Software, str(exc)
    return Studio, ""
