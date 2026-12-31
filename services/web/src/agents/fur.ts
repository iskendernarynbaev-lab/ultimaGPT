/** Шерсть персонажа: облако точек, которое двигает и красит видеокарта. */

const STRANDS = 140_000;
const RIM_POINTS = 96;
const FLOATS = 6;

/** Сторона холста, под которую подобран размер ворсинок. */
const DESIGN_PIXELS = 860;

/** Доля стороны холста, которую занимает радиус тела. Остальное – запас на прыжок. */
export const BODY_RADIUS = 0.34;

export interface Pose {
  time: number;
  /** Поворот головы, от -1 до 1. */
  look: { x: number; y: number };
  /** Курсор относительно центра тела, в радиусах, ось y вверх. */
  pointer: { x: number; y: number };
  /** Насколько курсор раздвигает шерсть, от 0 до 1. */
  touch: number;
  /** Сжатие по вертикали: больше нуля – приплюснут, меньше – вытянут. */
  squash: number;
  /** Высота прыжка в радиусах. */
  lift: number;
  color: Color;
}

export type Color = [number, number, number];

export interface Fur {
  resize: (pixels: number) => void;
  draw: (pose: Pose) => void;
  dispose: () => void;
}

const VERTEX = `
attribute vec3 aDirection;
attribute vec3 aSeed;
uniform float uTime, uTouch, uSquash, uLift, uScale, uCore;
uniform vec2 uLook, uPointer;
varying vec3 vShade; // край, свечение глаз, зерно
varying float vHeight;

vec2 body(vec3 d) {
  // Округлый квадрат вместо круга: бока полнее, низ приплюснут.
  vec2 n = abs(normalize(d.xy + 0.0001));
  vec2 p = d.xy / pow(pow(n.x, 2.35) + pow(n.y, 2.35), 0.4255);
  return vec2(p.x * (1.0 - 0.05 * d.y), p.y * (d.y > 0.0 ? 1.0 : 0.86));
}

void main() {
  vec3 d = aDirection;
  if (uCore < 0.5) {
    float a = uLook.x * 0.5, b = -uLook.y * 0.35;
    d = vec3(d.x * cos(a) + d.z * sin(a), d.y, d.z * cos(a) - d.x * sin(a));
    d = vec3(d.x, d.y * cos(b) - d.z * sin(b), d.z * cos(b) + d.y * sin(b));
  }

  // Большинство ворсинок короткие, редкие торчат далеко.
  float tuft = sin(aDirection.x * 11.0 + aDirection.z * 7.0) * sin(aDirection.y * 13.0);
  float strand = aSeed.x * aSeed.x * aSeed.x * 0.17 + tuft * 0.025 - 0.1 * aSeed.y;
  vec2 p = body(d) * (1.0 + (uCore < 0.5 ? strand : -0.1));

  float phase = aSeed.y * 6.283;
  p += vec2(sin(uTime * 1.7 + phase), cos(uTime * 1.3 + phase)) * aSeed.x * 0.012;
  p *= 1.0 + 0.012 * sin(uTime * 1.6);

  vec2 away = p - uPointer;
  float near = exp(-dot(away, away) * 11.0) * uTouch;
  if (uCore < 0.5) p += normalize(away + 0.0001) * near * (0.03 + 0.2 * aSeed.x);

  p.y = (p.y + 0.8) * (1.0 - uSquash) - 0.8 + uLift;
  p.x *= 1.0 + uSquash * 0.6;

  vec2 face = vec2(uLook.x * 0.24, 0.13 + uLook.y * 0.14 + uLift);
  vec2 eye = vec2(abs(p.x - face.x) - 0.36, p.y - face.y);
  float rim = pow(1.0 - clamp(d.z, 0.0, 1.0), 1.7);
  vShade = vec3(rim, exp(-dot(eye, eye) * 16.0) + near * 0.8, aSeed.z);
  vHeight = d.y;

  gl_Position = vec4(p * ${(BODY_RADIUS * 2).toFixed(2)}, 0.0, 1.0);
  // Ворсинки с обратной стороны не видны: убираем их за край.
  if (d.z < -0.3) gl_Position = vec4(2.0, 2.0, 0.0, 1.0);
  gl_PointSize = (2.0 + 2.4 * aSeed.z * aSeed.z) * uScale;
}`;

const FRAGMENT = `
precision highp float;
uniform float uCore;
uniform vec3 uColor;
varying vec3 vShade;
varying float vHeight;

void main() {
  if (uCore > 0.5) {
    gl_FragColor = vec4(uColor * 0.035, 1.0);
    return;
  }
  float grain = vShade.z;
  float light = 0.5 + 0.5 * vHeight;
  vec3 color = uColor * (0.06 + 0.5 * grain * grain);
  color += uColor * vShade.x * (0.35 + 0.9 * light);
  color += uColor * vShade.y * 0.9;
  // Светлые искры: чем выше, тем больше.
  float spark = smoothstep(0.7, 1.0, grain) * (0.25 + 0.75 * light);
  color = mix(color, mix(uColor, vec3(1.0), 0.78), spark);
  gl_FragColor = vec4(color, 1.0);
}`;

/** null, если браузер не даёт WebGL. */
export function createFur(canvas: HTMLCanvasElement): Fur | null {
  const gl = canvas.getContext("webgl", { antialias: true });
  if (!gl) return null;
  const program = link(gl);
  if (!program) return null;

  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, vertices(), gl.STATIC_DRAW);
  // Программа и точки одни на весь холст: привязываем один раз.
  // biome-ignore lint/correctness/useHookAtTopLevel: метод WebGL, а не хук React
  gl.useProgram(program);
  for (const [index, name] of ["aDirection", "aSeed"].entries()) {
    const place = gl.getAttribLocation(program, name);
    gl.enableVertexAttribArray(place);
    gl.vertexAttribPointer(place, 3, gl.FLOAT, false, FLOATS * 4, index * 12);
  }

  const at = (name: string) => gl.getUniformLocation(program, name);
  const uniforms = {
    time: at("uTime"),
    touch: at("uTouch"),
    squash: at("uSquash"),
    lift: at("uLift"),
    scale: at("uScale"),
    core: at("uCore"),
    look: at("uLook"),
    pointer: at("uPointer"),
    color: at("uColor"),
  };

  return {
    resize(pixels) {
      canvas.width = pixels;
      canvas.height = pixels;
      gl.viewport(0, 0, pixels, pixels);
      gl.uniform1f(uniforms.scale, pixels / DESIGN_PIXELS);
    },
    draw(pose) {
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform1f(uniforms.time, pose.time);
      gl.uniform1f(uniforms.touch, pose.touch);
      gl.uniform1f(uniforms.squash, pose.squash);
      gl.uniform1f(uniforms.lift, pose.lift);
      gl.uniform2f(uniforms.look, pose.look.x, pose.look.y);
      gl.uniform2f(uniforms.pointer, pose.pointer.x, pose.pointer.y);
      gl.uniform3f(uniforms.color, ...pose.color);
      // Сначала тёмное тело, чтобы сквозь шерсть не просвечивал фон.
      gl.uniform1f(uniforms.core, 1);
      gl.drawArrays(gl.TRIANGLE_FAN, 0, RIM_POINTS);
      gl.uniform1f(uniforms.core, 0);
      gl.drawArrays(gl.POINTS, RIM_POINTS, STRANDS);
    },
    dispose() {
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
    },
  };
}

function vertices(): Float32Array {
  const data = new Float32Array((RIM_POINTS + STRANDS) * FLOATS);
  for (let i = 0; i < RIM_POINTS; i++) {
    const angle = (i / RIM_POINTS) * Math.PI * 2;
    data.set([Math.cos(angle), Math.sin(angle), 0, 0, 0, 0], i * FLOATS);
  }
  for (let i = RIM_POINTS; i < RIM_POINTS + STRANDS; i++) {
    // Корень раскладывает точки поровну по видимому кругу, иначе они слипнутся
    // в линию у края. Меньше нуля – запас, который открывает поворот головы.
    const z = Math.sqrt(Math.random()) * 1.3 - 0.3;
    const angle = Math.random() * Math.PI * 2;
    const ring = Math.sqrt(1 - z * z);
    data.set(
      [
        ring * Math.cos(angle),
        ring * Math.sin(angle),
        z,
        Math.random(),
        Math.random(),
        Math.random(),
      ],
      i * FLOATS,
    );
  }
  return data;
}

function link(gl: WebGLRenderingContext): WebGLProgram | null {
  const program = gl.createProgram();
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (gl.getProgramParameter(program, gl.LINK_STATUS)) return program;
  console.error("Fur shader failed", gl.getProgramInfoLog(program));
  return null;
}
