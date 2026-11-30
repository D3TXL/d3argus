// The Command Center's centrepiece. The strands and particles are decoration (an hourglass of
// light that turns faster while an audit runs); what sits on it is data: each glowing node is one
// of the audit's findings in its severity color, and each tick on the outer ring is a route,
// amber when nothing guards it.

import { useEffect, useRef } from "react";

export interface EyeSignal {
  key: string;
  color: string;
  weight: number;
}

interface Props {
  signals: EyeSignal[];
  routes: { key: string; guarded: boolean }[];
  active: boolean;
}

function seeded(text: string): number {
  let value = 2166136261;
  for (let i = 0; i < text.length; i++) {
    value ^= text.charCodeAt(i);
    value = Math.imul(value, 16777619);
  }
  return (value >>> 0) / 4294967295;
}

export function ArgusEye({ signals, routes, active }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const state = useRef({ active, signals, routes });
  state.current = { active, signals, routes };

  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const context = element.getContext("2d");
    if (!context) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    let width = 0;
    let height = 0;
    let spin = 0;
    let scan = 0;
    let last = performance.now();

    // A ruled surface: straight strands from a top rim to a bottom rim, each twisted by the same
    // angle, which draws a hyperboloid (an hourglass) that turns in 3D. Particles run along them.
    const lanes = 420;
    const twist = 2.35;
    const count = 3200;
    const particles = Array.from({ length: count }, () => ({
      lane: Math.floor(Math.random() * lanes),
      t: Math.random(),
      speed: (0.04 + Math.random() * 0.08) * (Math.random() < 0.5 ? 1 : -1),
      size: Math.random() < 0.06 ? 1.7 : 0.95,
    }));

    function resize() {
      const rect = element!.getBoundingClientRect();
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      width = rect.width;
      height = rect.height;
      element!.width = Math.max(1, Math.floor(width * ratio));
      element!.height = Math.max(1, Math.floor(height * ratio));
      context!.setTransform(ratio, 0, 0, ratio, 0, 0);
    }
    const observer = new ResizeObserver(resize);
    observer.observe(element);
    resize();

    function draw(now: number) {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      const { active: busy, signals: lit, routes: ticks } = state.current;
      spin += dt * (busy ? 0.6 : 0.16);
      scan += dt * (busy ? 1.8 : 0.5);
      const cx = width / 2;
      const cy = height / 2;
      const half = Math.min(height * 0.4, width * 0.42);
      const radius = half * 0.52;
      const tilt = 0.26;

      const project = (phi: number, t: number) => {
        const a = phi + spin;
        const b = a + twist;
        const x = radius * ((1 - t) * Math.cos(a) + t * Math.cos(b));
        const z = radius * ((1 - t) * Math.sin(a) + t * Math.sin(b));
        const y = half * (2 * t - 1);
        return { x: cx + x, y: cy + y * 0.97 + z * tilt, depth: z / radius };
      };

      context!.globalCompositeOperation = "source-over";
      context!.fillStyle = "rgba(5, 7, 10, 0.34)";
      context!.fillRect(0, 0, width, height);

      const glow = context!.createRadialGradient(cx, cy, 0, cx, cy, half * 1.1);
      glow.addColorStop(0, busy ? "rgba(62,230,160,0.07)" : "rgba(120,140,255,0.06)");
      glow.addColorStop(1, "rgba(0,0,0,0)");
      context!.fillStyle = glow;
      context!.fillRect(0, 0, width, height);

      context!.globalCompositeOperation = "lighter";
      // faint strands: straight lines that together draw the hourglass
      context!.lineWidth = 0.6;
      for (let i = 0; i < 160; i++) {
        const phi = (i / 160) * Math.PI * 2;
        const top = project(phi, 0);
        const bottom = project(phi, 1);
        const front = (top.depth + bottom.depth) / 2;
        context!.strokeStyle = `rgba(${busy ? "140,255,210" : "170,185,255"},${(0.025 + 0.03 * (front + 1)).toFixed(3)})`;
        context!.beginPath();
        context!.moveTo(top.x, top.y);
        context!.lineTo(bottom.x, bottom.y);
        context!.stroke();
      }
      for (const p of particles) {
        p.t += p.speed * dt * (busy ? 2.4 : 1);
        if (p.t > 1) p.t -= 1;
        if (p.t < 0) p.t += 1;
        const point = project((p.lane / lanes) * Math.PI * 2, p.t);
        const alpha =
          (0.18 + 0.32 * (point.depth + 1)) * (busy ? 1.2 : 0.9) * Math.pow(Math.sin(Math.PI * p.t), 0.35);
        context!.fillStyle = `rgba(${busy ? "175,255,228" : "205,214,255"},${Math.min(alpha, 0.9).toFixed(3)})`;
        context!.fillRect(point.x, point.y, p.size, p.size);
      }

      // the waist: a bright iris where every strand passes closest to the axis
      const core = context!.createRadialGradient(cx, cy, 0, cx, cy, radius * 0.55);
      core.addColorStop(0, "rgba(255,255,255,0.32)");
      core.addColorStop(0.3, busy ? "rgba(62,230,160,0.18)" : "rgba(168,151,255,0.16)");
      core.addColorStop(1, "rgba(0,0,0,0)");
      context!.fillStyle = core;
      context!.beginPath();
      context!.ellipse(cx, cy, radius * 0.55, radius * 0.4, 0, 0, Math.PI * 2);
      context!.fill();

      if (busy) {
        const y = cy + Math.sin(scan) * half * 0.95;
        const beam = context!.createLinearGradient(cx - radius * 1.3, y, cx + radius * 1.3, y);
        beam.addColorStop(0, "rgba(62,230,160,0)");
        beam.addColorStop(0.5, "rgba(62,230,160,0.35)");
        beam.addColorStop(1, "rgba(62,230,160,0)");
        context!.fillStyle = beam;
        context!.fillRect(cx - radius * 1.3, y - 1, radius * 2.6, 2);
      }

      context!.globalCompositeOperation = "source-over";
      // routes: ticks on an outer ring
      const ringX = radius * 1.32;
      const ringY = half * 1.02;
      for (const route of ticks) {
        const angle = seeded(route.key) * Math.PI * 2;
        const inner = 1;
        const outer = route.guarded ? 1.05 : 1.1;
        context!.strokeStyle = route.guarded ? "rgba(62,230,160,0.6)" : "rgba(245,196,81,0.95)";
        context!.lineWidth = route.guarded ? 1.2 : 2.2;
        context!.beginPath();
        context!.moveTo(cx + Math.cos(angle) * ringX * inner, cy + Math.sin(angle) * ringY * inner);
        context!.lineTo(cx + Math.cos(angle) * ringX * outer, cy + Math.sin(angle) * ringY * outer);
        context!.stroke();
      }

      // findings: glowing nodes riding on the surface
      for (const signal of lit) {
        const point = project(seeded(signal.key) * Math.PI * 2, 0.08 + seeded(signal.key + "t") * 0.84);
        const front = 0.55 + 0.45 * (point.depth + 1) * 0.5;
        const pulse = 1 + 0.25 * Math.sin(now / 420 + seeded(signal.key) * 6);
        const size = 11 * signal.weight * pulse * front;
        const halo = context!.createRadialGradient(point.x, point.y, 0, point.x, point.y, size);
        halo.addColorStop(0, `${signal.color}cc`);
        halo.addColorStop(1, `${signal.color}00`);
        context!.globalAlpha = front;
        context!.fillStyle = halo;
        context!.beginPath();
        context!.arc(point.x, point.y, size, 0, Math.PI * 2);
        context!.fill();
        context!.fillStyle = signal.color;
        context!.beginPath();
        context!.arc(point.x, point.y, 2.4, 0, Math.PI * 2);
        context!.fill();
        context!.globalAlpha = 1;
      }

      if (!reduced) frame = requestAnimationFrame(draw);
    }
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, []);

  return <canvas ref={canvas} aria-hidden="true" className="absolute inset-0 size-full" />;
}
