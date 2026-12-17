import { useEffect, useRef, useState } from "react";
import { Icon } from "../components/Icon";
import fragmentSource from "./silk.frag?raw";

const vertexSource = `
attribute vec2 a_position;
void main() {
  gl_Position = vec4(a_position, 0.0, 1.0);
}
`;

function createRenderer(gl: WebGLRenderingContext) {
  const program = gl.createProgram();
  const vertex = gl.createShader(gl.VERTEX_SHADER);
  const fragment = gl.createShader(gl.FRAGMENT_SHADER);
  const triangle = gl.createBuffer();
  const dispose = () => {
    gl.deleteProgram(program);
    gl.deleteBuffer(triangle);
  };

  if (!program || !vertex || !fragment || !triangle) {
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    dispose();
    return;
  }

  gl.shaderSource(vertex, vertexSource);
  gl.compileShader(vertex);
  gl.attachShader(program, vertex);
  gl.shaderSource(fragment, fragmentSource);
  gl.compileShader(fragment);
  gl.attachShader(program, fragment);
  gl.linkProgram(program);
  gl.deleteShader(vertex);
  gl.deleteShader(fragment);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    dispose();
    return;
  }

  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, triangle);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, "a_position");
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);

  const colors = new Float32Array(8 * 3);
  colors.set([0.008, 0.004, 0.039, 0.016, 0.02, 0.18, 0.239, 0.173, 0.553, 0.569, 0.42, 0.749]);
  gl.uniform3fv(gl.getUniformLocation(program, "u_colors[0]"), colors);
  const packedUniforms = {
    u_shape: [1.26, 0.28, 0.5, 0],
    u_surface: [2.4, 1.11, 0, 1],
    u_finish: [0, 0, 0, 0.05],
    u_transform: [1581, 0, 0, 0],
    u_space: [0, 0, 0, 0],
    u_cursor: [0, 2, 0.65, 0.46],
  };
  for (const [name, values] of Object.entries(packedUniforms)) {
    gl.uniform4fv(gl.getUniformLocation(program, name), values);
  }
  const scene = gl.getUniformLocation(program, "u_scene");

  return {
    draw(width: number, height: number, seconds: number) {
      gl.viewport(0, 0, width, height);
      gl.uniform4f(scene, width, height, seconds * 0.76, 4);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    dispose,
  };
}

export function SilkBackdrop() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const setMotion = useRef<(paused: boolean) => void>(null);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    const canvas = canvasRef.current;
    const gl = canvas?.getContext("webgl", { alpha: false, antialias: false });
    if (!canvas || !gl) return;

    let renderer = createRenderer(gl);
    let frame = 0;
    let timer = 0;
    let elapsed = 0;
    let lastTime: number | undefined;
    let onScreen = true;
    let stopped = false;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

    const draw = (now: number) => {
      if (!renderer) return;
      elapsed += now - (lastTime ?? now);
      const ratio = Math.min(window.devicePixelRatio, 2);
      const width = Math.max(1, Math.round(canvas.clientWidth * ratio));
      const height = Math.max(1, Math.round(canvas.clientHeight * ratio));
      if (canvas.width !== width) canvas.width = width;
      if (canvas.height !== height) canvas.height = height;
      renderer.draw(width, height, elapsed / 1000);
      canvas.toggleAttribute("data-rendered", true);
      if (stopped || reducedMotion.matches) return;
      lastTime = now;
      // Leave time for input and map rendering even when WebGL runs in software.
      timer = window.setTimeout(() => {
        frame = requestAnimationFrame(draw);
      }, 1000 / 30);
    };

    const cancel = () => {
      window.clearTimeout(timer);
      cancelAnimationFrame(frame);
      lastTime = undefined;
    };
    const sync = () => {
      cancel();
      if (renderer && !document.hidden && onScreen) frame = requestAnimationFrame(draw);
    };
    setMotion.current = (next) => {
      stopped = next;
      sync();
    };

    const loseContext = (event: Event) => {
      event.preventDefault();
      renderer = undefined;
      canvas.removeAttribute("data-rendered");
      sync();
    };
    const restoreContext = () => {
      renderer = createRenderer(gl);
      sync();
    };
    const resize = new ResizeObserver(sync);
    const intersection = new IntersectionObserver(([entry]) => {
      onScreen = entry?.isIntersecting ?? false;
      sync();
    });
    resize.observe(canvas);
    intersection.observe(canvas);
    document.addEventListener("visibilitychange", sync);
    reducedMotion.addEventListener("change", sync);
    canvas.addEventListener("webglcontextlost", loseContext);
    canvas.addEventListener("webglcontextrestored", restoreContext);
    sync();

    return () => {
      cancel();
      resize.disconnect();
      intersection.disconnect();
      document.removeEventListener("visibilitychange", sync);
      reducedMotion.removeEventListener("change", sync);
      canvas.removeEventListener("webglcontextlost", loseContext);
      canvas.removeEventListener("webglcontextrestored", restoreContext);
      renderer?.dispose();
      setMotion.current = null;
    };
  }, []);

  return (
    <>
      <canvas ref={canvasRef} className="home-silk" aria-hidden="true" />
      <button
        type="button"
        className="home-motion"
        aria-label={paused ? "Play background animation" : "Pause background animation"}
        onClick={() => {
          setMotion.current?.(!paused);
          setPaused(!paused);
        }}
      >
        <Icon name={paused ? "play" : "pause"} />
      </button>
    </>
  );
}
