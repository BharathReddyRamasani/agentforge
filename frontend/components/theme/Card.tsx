"use client";

import type { HTMLAttributes } from "react";

export type CardTone = "white" | "violet" | "night" | "soft";

const tones: Record<CardTone, string> = {
  white: "bg-white text-ink border border-line shadow-card",
  violet: "bg-violet text-white shadow-violet",
  night: "bg-night text-white border border-white/10 shadow-float",
  soft: "bg-soft text-ink border border-line",
};

export function Card({
  tone = "white",
  size = "lg",
  as: Tag = "div",
  className = "",
  children,
  ...rest
}: HTMLAttributes<HTMLElement> & {
  tone?: CardTone;
  size?: "sm" | "lg";
  as?: "div" | "section" | "article" | "header" | "aside" | "figure";
}) {
  const radius = size === "lg" ? "rounded-[30px]" : "rounded-[22px]";

  return (
    <Tag className={`relative overflow-hidden ${radius} ${tones[tone]} ${className}`} {...rest}>
      {children}
    </Tag>
  );
}

export function Grid({ className = "", children, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={`grid gap-2.5 ${className}`} {...rest}>
      {children}
    </div>
  );
}
