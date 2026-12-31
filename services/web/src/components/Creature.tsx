import { useEffect, useRef } from "react";
import { type AgentColor, toRgb } from "../agents/colors";
import { BODY_RADIUS, createFur } from "../agents/fur";

interface Props {
  color: AgentColor;
  /** Каждое увеличение – прыжок от радости. */
  cheers: number;
}

const GRAVITY = 11;
const BLINK_SECONDS = 0.16;

/**
 * Персонаж агента. Следит за курсором и за полем, в которое печатают,
 * подпрыгивает от ввода и щурится, если его ткнуть.
 */
export function Creature({ color, cheers }: Props) {
  const root = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const face = useRef<HTMLDivElement>(null);
  const latest = useRef({ color, cheers });
  const repaint = useRef<() => void>(() => {});

  useEffect(() => {
    latest.current = { color, cheers };
    repaint.current();
  }, [color, cheers]);

  useEffect(() => {
    if (!root.current || !canvas.current || !face.current) return;
    return animate(root.current, canvas.current, face.current, latest, repaint);
  }, []);

  return (
    <div className="creature" ref={root} aria-hidden>
      <canvas ref={canvas} />
      <div className="creature-face" ref={face}>
        <span className="creature-eye">
          <span className="creature-pupil" />
        </span>
        <span className="creature-eye">
          <span className="creature-pupil" />
        </span>
      </div>
    </div>
  );
}

/** Кадры идут мимо React: 60 обновлений состояния в секунду ему не нужны. */
function animate(
  root: HTMLElement,
  canvas: HTMLCanvasElement,
  face: HTMLElement,
  latest: { current: Props },
  repaint: { current: () => void },
): () => void {
  const fur = createFur(canvas);
  root.classList.toggle("creature-plain", fur === null);
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  let size = 0;
  let target: { x: number; y: number } | null = null;
  let touching = false;
  let cheered = latest.current.cheers;
  const look = { x: 0, y: 0 };
  const pointer = { x: 0, y: 0 };
  let touch = 0;
  let squash = 0;
  let squashSpeed = 0;
  let lift = 0;
  let liftSpeed = 0;
  let squintUntil = 0;
  let blinkAt = 2;
  let before = 0;
  let frame = 0;

  /** Точка экрана относительно центра тела, в радиусах, ось y вверх. */
  function toBody(x: number, y: number) {
    const box = root.getBoundingClientRect();
    const radius = Math.max(1, box.width * BODY_RADIUS);
    return {
      x: (x - box.left - box.width / 2) / radius,
      y: (box.top + box.height / 2 - y) / radius,
    };
  }

  function draw(time: number, lid: number) {
    fur?.draw({
      time,
      look,
      pointer,
      touch,
      squash,
      lift,
      color: toRgb(latest.current.color),
    });
    const radius = size * BODY_RADIUS;
    const x = look.x * 0.24 * radius;
    const y = -(0.13 + look.y * 0.14 + lift - squash * 0.9) * radius;
    face.style.transform = `translate(${x}px, ${y}px)`;
    face.style.setProperty("--lid", lid.toFixed(3));
    face.style.setProperty("--look-x", look.x.toFixed(3));
    face.style.setProperty("--look-y", (-look.y).toFixed(3));
  }

  function step(now: number) {
    frame = requestAnimationFrame(step);
    const time = now / 1000;
    // После возврата на вкладку прошло много времени: не даём пружине взорваться.
    const dt = Math.min(0.04, time - before);
    before = time;

    const goal = target ?? { x: 0, y: 0 };
    const distance = Math.hypot(goal.x, goal.y);
    const turn = Math.min(1, distance / 1.6) / Math.max(distance, 0.001);
    const ease = 1 - Math.exp(-dt * 7);
    look.x += (goal.x * turn - look.x) * ease;
    look.y += (goal.y * turn - look.y) * ease;
    if (touching) {
      pointer.x += (goal.x - pointer.x) * (1 - Math.exp(-dt * 16));
      pointer.y += (goal.y - pointer.y) * (1 - Math.exp(-dt * 16));
    }
    touch += ((touching && distance < 1.5 ? 1 : 0) - touch) * ease;

    if (latest.current.cheers > cheered) {
      liftSpeed = 2.7;
      squintUntil = time + 1;
    }
    cheered = latest.current.cheers;
    if (liftSpeed !== 0 || lift > 0) {
      lift += liftSpeed * dt;
      liftSpeed -= GRAVITY * dt;
      if (lift <= 0) {
        lift = 0;
        liftSpeed = 0;
        squashSpeed += 2.6;
      }
    }
    squashSpeed += (-190 * squash - 11 * squashSpeed) * dt;
    squash += squashSpeed * dt;

    if (time > blinkAt + BLINK_SECONDS) blinkAt = time + 2 + Math.random() * 4;
    const blink = Math.max(0, (time - blinkAt) / BLINK_SECONDS);
    let lid = 1 - 0.94 * Math.sin(Math.PI * Math.min(1, blink));
    if (time < squintUntil) lid = Math.min(lid, 0.34);
    draw(time, lid);
  }

  function onPointer(event: PointerEvent) {
    const next = toBody(event.clientX, event.clientY);
    // Курсор пришёл издалека: шерсть не должна тянуться за ним через всё тело.
    if (!touching || touch < 0.05) Object.assign(pointer, next);
    target = next;
    touching = true;
  }

  function onPress(event: PointerEvent) {
    onPointer(event);
    if (target && Math.hypot(target.x, target.y) < 1) {
      squashSpeed += 3.4;
      squintUntil = performance.now() / 1000 + 0.6;
    }
  }

  function onInput(event: Event) {
    if (!(event.target instanceof HTMLElement)) return;
    const box = event.target.getBoundingClientRect();
    target = toBody(box.left + box.width / 2, box.top + box.height / 2);
    touching = false;
    squashSpeed += 0.55;
  }

  function onLeave() {
    target = null;
    touching = false;
  }

  function resize() {
    size = root.clientWidth;
    const density = Math.min(2, window.devicePixelRatio);
    fur?.resize(Math.round(size * density));
    draw(before, 1);
  }

  const observer = new ResizeObserver(resize);
  observer.observe(root);
  resize();

  // Просили меньше движения: рисуем один раз и только меняем цвет.
  if (still) repaint.current = () => draw(before, 1);
  else {
    frame = requestAnimationFrame(step);
    window.addEventListener("pointermove", onPointer);
    window.addEventListener("pointerdown", onPress);
    window.addEventListener("input", onInput);
    document.documentElement.addEventListener("pointerleave", onLeave);
  }

  return () => {
    cancelAnimationFrame(frame);
    observer.disconnect();
    window.removeEventListener("pointermove", onPointer);
    window.removeEventListener("pointerdown", onPress);
    window.removeEventListener("input", onInput);
    document.documentElement.removeEventListener("pointerleave", onLeave);
    repaint.current = () => {};
    fur?.dispose();
  };
}
