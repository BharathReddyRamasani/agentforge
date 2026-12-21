"use client";

import { useEffect, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";

// A twisted ribbon sampled on its surface. Rendering a fixed point cloud keeps
// the artwork independent of external models, shaders and animation libraries.
function makeRibbon() {
  const points = [];
  for (let i = 0; i < 420; i++) {
    const t = i * Math.PI / 210;
    for (let j = 0; j < 32; j++) {
      const u = (j / 31 - .5) * .62;
      const twist = t * 1.5 + .35;
      const radius = .71 + u * Math.cos(twist) + .10 * Math.cos(t * 3);
      points.push([radius * Math.cos(t), radius * Math.sin(t), u * Math.sin(twist) + .22 * Math.sin(t * 2), j]);
    }
  }
  return points;
}

export function OrbitalField() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [paused, setPaused] = useState(false);
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const media = matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setReduced(media.matches);
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, []);
  const angle = useRef(.22);
  useEffect(() => {
    const surface = canvas.current;
    if (!surface) return;
    const ctx = surface.getContext("2d");
    if (!ctx) return;
    const points = makeRibbon();
    let width = 0, height = 0, frame = 0, last = 0, visible = false;
    const draw = () => {
      ctx.clearRect(0, 0, width, height);
      const scale = Math.min(width * .455, height * .48);
      const c = Math.cos(angle.current), s = Math.sin(angle.current);
      for (const [x,y,z,j] of points) {
        const xx = x*c - z*s, zz = x*s + z*c;
        const depth = y*.72 + zz*.69;
        const yy = y*.69 - zz*.72;
        const perspective = scale / (1.03 - depth*.12);
        const px = width*.5 + (xx*.89 + yy*.45)*perspective;
        const py = height*.5 + (yy*.89 - xx*.45)*perspective;
        ctx.globalAlpha = Math.min(1, .41 + depth*.27 + (j % 7 === 0 ? .21 : 0));
        ctx.fillStyle = depth > .28 ? "#ffd6a2" : depth > -.16 ? "#ff9655" : "#be5b39";
        const dot = Math.max(1, scale*.004 + depth*.48);
        ctx.fillRect(px, py, dot, dot);
      }
      ctx.globalAlpha = 1;
    };
    const tick = (now: number) => {
      if (!last || now-last >= 40) {
        angle.current += Math.min((now-(last || now))/1000,.1)*.12;
        draw();
        last = now;
      }
      frame = requestAnimationFrame(tick);
    };
    const sync = () => {
      cancelAnimationFrame(frame);
      last = 0;
      if (visible && !document.hidden && !reduced && !paused) frame = requestAnimationFrame(tick);
    };
    const resize = new ResizeObserver(() => {
      width = surface.clientWidth;
      height = surface.clientHeight;
      const dpi = Math.min(devicePixelRatio, 1.5);
      surface.width = Math.round(width*dpi);
      surface.height = Math.round(height*dpi);
      ctx.setTransform(dpi,0,0,dpi,0,0);
      draw();
    });
    resize.observe(surface);
    const intersection = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; sync(); });
    intersection.observe(surface);
    document.addEventListener("visibilitychange", sync);
    return () => { cancelAnimationFrame(frame); resize.disconnect(); intersection.disconnect(); document.removeEventListener("visibilitychange",sync); };
  }, [paused, reduced]);
  return <div className="orbital-field">
    <canvas ref={canvas} aria-hidden="true"/>
    {!reduced && <button type="button" onClick={() => setPaused(!paused)} aria-label={paused ? "Play orbital animation" : "Pause orbital animation"}>{paused ? <Play size={15}/> : <Pause size={15}/>}</button>}
  </div>;
}
