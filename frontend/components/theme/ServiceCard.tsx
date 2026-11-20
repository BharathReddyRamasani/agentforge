"use client";

import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { Holo, type HoloKind } from "./Holo";

export type ServiceItem = {
  slug: string;
  title: string;
  short: string;
  art: HoloKind;
  intro: string;
  deliverables: string[];
};

export function ServiceCard({
  service,
  active = false,
  onActivate,
  className = "",
}: {
  service: ServiceItem;
  active?: boolean;
  onActivate?: () => void;
  className?: string;
}) {
  const words = service.title.split(" ");
  const first = words.slice(0, Math.ceil(words.length / 2)).join(" ");
  const rest = words.slice(Math.ceil(words.length / 2)).join(" ");

  return (
    <div
      onMouseEnter={onActivate}
      onFocus={onActivate}
      data-active={active ? "true" : undefined}
      className={`group relative flex min-h-[190px] flex-col justify-between overflow-hidden rounded-[30px] p-6 transition-colors duration-300 sm:p-7 border border-line ${
        active
          ? "bg-violet text-white shadow-violet"
          : "bg-white text-ink hover:bg-violet hover:text-white"
      } ${className}`}
    >
      <h3 className="relative z-10 text-[clamp(1.35rem,1.05rem+0.8vw,1.75rem)] leading-[1.05] font-semibold tracking-[-0.03em] uppercase">
        <span className="block">{first}</span>
        {rest && <span className="block">{rest}</span>}
      </h3>

      <div
        aria-hidden
        className={`pointer-events-none absolute bottom-[-55%] left-[20%] w-[45%] max-w-[240px] transition-all duration-500 ease-out ${
          active
            ? "translate-y-0 opacity-100"
            : "translate-y-10 opacity-0 group-hover:translate-y-0 group-hover:opacity-100"
        }`}
      >
        <Holo kind={service.art} />
      </div>

      <div className="relative z-10 mt-6 flex items-end justify-between gap-4">
        <div className="flex flex-wrap gap-1.5">
          {service.deliverables.slice(0, 2).map((d) => (
            <span
              key={d}
              className={`text-[11px] font-medium px-2 py-0.5 rounded-full ${
                active ? "bg-white/20 text-white" : "bg-soft text-muted group-hover:bg-white/20 group-hover:text-white"
              }`}
            >
              {d}
            </span>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <p className="caps max-w-[13rem] text-right text-[11px] sm:text-xs opacity-90">
            {service.short}
          </p>
          <ArrowUpRight
            className="size-6 shrink-0 transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
            strokeWidth={2}
          />
        </div>
      </div>
    </div>
  );
}
