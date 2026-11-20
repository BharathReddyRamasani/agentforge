"use client";

import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ImgHTMLAttributes, type ReactNode } from "react";
import { animate } from "motion";

/** The violet "Launch Foundry ↗" link: caps text with an arrow that nudges on hover */
export function ArrowLink({
  className = "",
  tone = "violet",
  size = "md",
  href,
  children,
  ...rest
}: {
  href: string;
  tone?: "violet" | "ink" | "light";
  size?: "sm" | "md" | "lg";
  className?: string;
  children: ReactNode;
}) {
  const sizeClass =
    size === "sm"
      ? "text-sm"
      : size === "md"
      ? "text-[clamp(1.1rem,0.9rem+0.6vw,1.6rem)]"
      : "text-[clamp(1.4rem,1rem+1.2vw,2.25rem)]";

  const toneClass =
    tone === "violet"
      ? "text-violet hover:text-violet-deep"
      : tone === "ink"
      ? "text-ink hover:text-violet"
      : "text-white hover:text-violet-light";

  return (
    <Link
      href={href}
      className={`group inline-flex min-h-10 items-center gap-1.5 font-medium uppercase tracking-[-0.02em] transition-colors duration-200 ${sizeClass} ${toneClass} ${className}`}
      {...rest}
    >
      <span>{children}</span>
      <ArrowUpRight
        className="size-[1.15em] shrink-0 transition-transform duration-300 ease-out group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
        strokeWidth={2}
        aria-hidden
      />
    </Link>
  );
}

/** The signature circle-in-a-ring mark and wordmark */
export function Logo({
  wordmark = true,
  className = "",
  light = false,
}: {
  wordmark?: boolean;
  className?: string;
  light?: boolean;
}) {
  return (
    <Link href="/" className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <circle
          cx="16"
          cy="16"
          r="13"
          fill="none"
          stroke={light ? "#fff" : "var(--color-violet, #5b14f5)"}
          strokeWidth="2.4"
        />
        <circle cx="16" cy="16" r="6.5" fill={light ? "#fff" : "var(--color-violet, #5b14f5)"} />
      </svg>
      {wordmark && (
        <span
          className={`text-lg font-bold tracking-tight ${
            light ? "text-white" : "text-ink"
          }`}
        >
          Agent<span className={light ? "text-violet-light" : "text-violet"}>Forge</span>
        </span>
      )}
    </Link>
  );
}

/** Counts up to `value` the first time it is mounted / viewed */
export function CountUp({
  value,
  prefix = "",
  suffix = "",
}: {
  value: number;
  prefix?: string;
  suffix?: string;
}) {
  const [n, setN] = useState(0);

  useEffect(() => {
    const controls = animate(0, value, {
      duration: 1.5,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: (v) => setN(Math.round(v)),
    });
    return () => controls.stop();
  }, [value]);

  return (
    <span className="tabular-nums">
      {prefix}
      {n}
      {suffix}
    </span>
  );
}

/** "+14 / Specialized Agents": Stat figure with violet plus and uppercase labels */
export function Stat({
  value,
  label,
  prefix = "+",
  suffix = "",
  align = "center",
  tone = "ink",
}: {
  value: number;
  label: string[];
  prefix?: string;
  suffix?: string;
  align?: "center" | "left";
  tone?: "ink" | "light";
}) {
  return (
    <div
      className={`flex flex-col ${
        align === "center" ? "items-center text-center" : "items-start text-left"
      }`}
    >
      <p
        className={`flex items-start text-[clamp(2rem,1.4rem+1.6vw,3rem)] leading-none font-medium tracking-[-0.05em] ${
          tone === "ink" ? "text-ink" : "text-white"
        }`}
      >
        <span
          className={`mt-[0.08em] mr-0.5 text-[0.45em] leading-none ${
            tone === "ink" ? "text-violet" : "text-violet-light"
          }`}
          aria-hidden
        >
          {prefix}
        </span>
        <CountUp value={value} suffix={suffix} />
      </p>
      <p className={`caps mt-2 text-xs font-semibold tracking-wider ${tone === "light" ? "text-neutral-400" : "text-muted"}`}>
        {label.map((l) => (
          <span key={l} className="block">
            {l}
          </span>
        ))}
      </p>
    </div>
  );
}

/** Big uppercase display title, one line per entry */
export function Title({
  lines,
  as: Tag = "h2",
  align = "right",
  size = "md",
  className = "",
  id,
}: {
  lines: string[];
  as?: "h1" | "h2" | "h3" | "p";
  align?: "left" | "right";
  size?: "sm" | "md" | "lg" | "xl";
  className?: string;
  id?: string;
}) {
  const sizeClass =
    size === "sm"
      ? "text-[clamp(1.5rem,1.1rem+1.2vw,2.25rem)] leading-[0.95]"
      : size === "md"
      ? "text-[clamp(2rem,1.2rem+2.4vw,3.25rem)] leading-[0.92] tracking-[-0.05em]"
      : size === "lg"
      ? "text-[clamp(2.8rem,1.4rem+4.6vw,6.5rem)] leading-[0.88] tracking-[-0.055em]"
      : "text-[clamp(3.4rem,0.6rem+9.6vw,10.5rem)] leading-[0.84] tracking-[-0.06em]";

  return (
    <Tag
      id={id}
      className={`display ${align === "right" ? "text-right" : "text-left"} ${sizeClass} ${className}`}
    >
      {lines.map((l) => (
        <span key={l} className="block">
          {l}
        </span>
      ))}
    </Tag>
  );
}

export type BadgeTone = "neutral" | "violet" | "outline" | "success" | "light";

export function Badge({
  tone = "neutral",
  children,
  className = "",
}: {
  tone?: BadgeTone;
  children: ReactNode;
  className?: string;
}) {
  const toneClasses: Record<BadgeTone, string> = {
    neutral: "bg-soft text-ink border border-line",
    violet: "bg-violet-soft text-violet-deep border border-violet-light/30",
    outline: "border border-line-strong text-ink bg-white",
    success: "bg-emerald-50 text-emerald-700 border border-emerald-200",
    light: "bg-white/10 text-white border border-white/20",
  };

  return (
    <span
      className={`inline-flex h-7 items-center rounded-full px-3 text-[13px] font-medium whitespace-nowrap ${toneClasses[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export function Chip({
  selected = false,
  className = "",
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { selected?: boolean }) {
  return (
    <button
      type="button"
      className={`inline-flex h-11 items-center gap-2 rounded-full border px-5 text-[15px] font-medium transition-all active:scale-[0.98] ${
        selected
          ? "border-violet bg-violet text-white hover:bg-violet-deep"
          : "border-line-strong bg-white text-ink hover:border-ink hover:bg-soft"
      } ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

export function Photo({
  src,
  alt = "",
  ratio,
  zoom = false,
  className = "",
}: {
  src: string;
  alt?: string;
  ratio?: string;
  zoom?: boolean;
  className?: string;
}) {
  return (
    <div
      className={`relative overflow-hidden bg-soft ${className}`}
      style={ratio ? { aspectRatio: ratio } : undefined}
    >
      <img
        src={src}
        alt={alt}
        loading="lazy"
        decoding="async"
        className={`absolute inset-0 size-full object-cover ${
          zoom ? "transition-transform duration-700 ease-out hover:scale-105" : ""
        }`}
      />
    </div>
  );
}
