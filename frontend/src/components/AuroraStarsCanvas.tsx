import { useEffect, useRef } from "react";

interface Star {
  x: number;
  y: number;
  radius: number;
  baseAlpha: number;
  speed: number;
  phase: number;
  color: string;
  glow: boolean;
}

interface Comet {
  x: number;
  y: number;
  vx: number;
  vy: number;
  length: number;
  life: number;
  maxLife: number;
  headRadius: number;
}

const STAR_COLORS = ["#ffffff", "#e6f9ff", "#99f6e4", "#bae6fd", "#67e8f9"];

export function AuroraStarsCanvas({ paused }: { paused: boolean }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const pausedRef = useRef(paused);
  pausedRef.current = paused;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return;
    }

    let width = window.innerWidth;
    let height = window.innerHeight;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    const resize = () => {
      width = window.innerWidth;
      height = window.innerHeight;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    const starCount = Math.min(210, Math.max(120, Math.floor((width * height) / 7200)));
    const stars: Star[] = Array.from({ length: starCount }, () => {
      const radius = Math.random() * 1.7 + 0.5;
      return {
        x: Math.random() * width,
        y: Math.random() * height,
        radius,
        baseAlpha: Math.random() * 0.52 + 0.45,
        speed: Math.random() * 1.6 + 0.45,
        phase: Math.random() * Math.PI * 2,
        color: STAR_COLORS[Math.floor(Math.random() * STAR_COLORS.length)],
        glow: radius > 1.45 || Math.random() < 0.24,
      };
    });

    const comets: Comet[] = [];
    let nextCometAt = 0.65;
    let elapsed = 0;
    let lastTime = performance.now();
    let rafId = 0;

    const spawnComet = () => {
      // Spawn across the upper & side sky so comets visibly streak past the card
      const fromRight = Math.random() < 0.72;
      const startX = fromRight
        ? width * (0.28 + Math.random() * 0.7)
        : width * (0.05 + Math.random() * 0.35);
      const startY = height * (0.02 + Math.random() * 0.44);
      const angle = fromRight
        ? Math.PI * (0.72 + Math.random() * 0.14) // glides down-left
        : Math.PI * (0.16 + Math.random() * 0.12); // occasional down-right for depth
      const speed = 290 + Math.random() * 180;
      comets.push({
        x: startX,
        y: startY,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        length: 130 + Math.random() * 85,
        life: 0,
        maxLife: 0.95 + Math.random() * 0.5,
        headRadius: 2 + Math.random() * 1.1,
      });
    };

    const drawFrame = (dt: number) => {
      ctx.clearRect(0, 0, width, height);

      for (const s of stars) {
        const twinkle = 0.6 + 0.4 * Math.sin(elapsed * s.speed + s.phase);
        const alpha = Math.min(1, s.baseAlpha * twinkle);

        if (s.glow) {
          const haloRadius = s.radius * 3.8;
          const glow = ctx.createRadialGradient(s.x, s.y, 0, s.x, s.y, haloRadius);
          glow.addColorStop(0, `rgba(224, 249, 255, ${0.55 * alpha})`);
          glow.addColorStop(0.45, `rgba(56, 224, 196, ${0.2 * alpha})`);
          glow.addColorStop(1, "rgba(56, 189, 248, 0)");
          ctx.globalAlpha = 1;
          ctx.fillStyle = glow;
          ctx.beginPath();
          ctx.arc(s.x, s.y, haloRadius, 0, Math.PI * 2);
          ctx.fill();
        }

        ctx.globalAlpha = alpha;
        ctx.fillStyle = s.color;
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.radius, 0, Math.PI * 2);
        ctx.fill();
      }

      // Spawn a new comet every ~2.0 to 2.9 seconds
      if (!pausedRef.current && elapsed >= nextCometAt) {
        spawnComet();
        nextCometAt = elapsed + 2.0 + Math.random() * 0.9;
      }

      for (let i = comets.length - 1; i >= 0; i -= 1) {
        const c = comets[i];
        if (!pausedRef.current) {
          c.x += c.vx * dt;
          c.y += c.vy * dt;
          c.life += dt;
        }
        const progress = c.life / c.maxLife;
        if (progress >= 1) {
          comets.splice(i, 1);
          continue;
        }
        const fade = progress < 0.16 ? progress / 0.16 : 1 - (progress - 0.16) / 0.84;
        const speedLen = Math.hypot(c.vx, c.vy) || 1;
        const tailX = c.x - (c.vx / speedLen) * c.length;
        const tailY = c.y - (c.vy / speedLen) * c.length;

        const tailGrad = ctx.createLinearGradient(c.x, c.y, tailX, tailY);
        tailGrad.addColorStop(0, `rgba(255, 255, 255, ${0.98 * fade})`);
        tailGrad.addColorStop(0.18, `rgba(94, 234, 212, ${0.8 * fade})`);
        tailGrad.addColorStop(0.55, `rgba(56, 189, 248, ${0.32 * fade})`);
        tailGrad.addColorStop(1, "rgba(56, 189, 248, 0)");

        ctx.globalAlpha = 1;
        ctx.strokeStyle = tailGrad;
        ctx.lineWidth = 2.0;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(c.x, c.y);
        ctx.lineTo(tailX, tailY);
        ctx.stroke();

        // Soft glowing head flare
        const headGlow = ctx.createRadialGradient(c.x, c.y, 0, c.x, c.y, c.headRadius * 4.2);
        headGlow.addColorStop(0, `rgba(255, 255, 255, ${0.98 * fade})`);
        headGlow.addColorStop(0.35, `rgba(125, 249, 255, ${0.58 * fade})`);
        headGlow.addColorStop(1, "rgba(56, 189, 248, 0)");
        ctx.fillStyle = headGlow;
        ctx.beginPath();
        ctx.arc(c.x, c.y, c.headRadius * 4.2, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = `rgba(255, 255, 255, ${fade})`;
        ctx.beginPath();
        ctx.arc(c.x, c.y, c.headRadius, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    };

    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - lastTime) / 1000);
      lastTime = now;
      if (!pausedRef.current) {
        elapsed += dt;
      }
      drawFrame(dt);
      rafId = window.requestAnimationFrame(tick);
    };

    drawFrame(0);
    rafId = window.requestAnimationFrame(tick);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return <canvas ref={canvasRef} className="auth-stars-canvas" aria-hidden="true" />;
}
