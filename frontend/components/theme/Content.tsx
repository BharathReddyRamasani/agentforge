"use client";

import { ArrowLeft, ArrowRight, ChevronDown } from "lucide-react";
import { useState } from "react";

/** Partner / ecosystem ticker scrolling horizontally */
export function Marquee({ items, className = "" }: { items: string[]; className?: string }) {
  return (
    <div className={`marquee-mask group overflow-hidden ${className}`}>
      <ul
        className="flex w-max animate-marquee gap-14 py-2 group-hover:[animation-play-state:paused] motion-reduce:animate-none"
        aria-label="Supported Ecosystem"
      >
        {[...items, ...items].map((c, i) => (
          <li
            key={`${c}-${i}`}
            aria-hidden={i >= items.length || undefined}
            className="flex items-center gap-14 text-[clamp(1.6rem,1.2rem+1.2vw,2.5rem)] font-medium tracking-[-0.045em] whitespace-nowrap uppercase text-ink"
          >
            {c}
            <svg viewBox="0 0 20 20" className="size-4 text-violet" aria-hidden>
              <circle cx="10" cy="10" r="8" fill="none" stroke="currentColor" strokeWidth="2" />
              <circle cx="10" cy="10" r="3.6" fill="currentColor" />
            </svg>
          </li>
        ))}
      </ul>
    </div>
  );
}

export type Quote = { quote: string; name: string; role: string };

/** Testimonial Slider for reviews and feedback */
export function TestimonialSlider({
  items,
  tone = "violet",
}: {
  items: Quote[];
  tone?: "violet" | "white";
}) {
  const [i, setI] = useState(0);
  const go = (d: number) => {
    setI((n) => (n + d + items.length) % items.length);
  };
  const q = items[i];
  const light = tone === "violet";

  return (
    <div className="flex h-full flex-col justify-between gap-6" aria-label="Testimonials">
      <div className="relative min-h-[14rem] flex-1">
        <figure key={i} className="transition-opacity duration-300">
          <blockquote className="text-[clamp(1.3rem,1rem+1.1vw,2.1rem)] leading-[1.12] font-normal tracking-[-0.035em]">
            “{q.quote}”
          </blockquote>
          <figcaption className="mt-6">
            <span className="block font-semibold text-lg">{q.name}</span>
            <span className={`block text-sm ${light ? "text-white/80" : "text-muted"}`}>{q.role}</span>
          </figcaption>
        </figure>
      </div>

      <div className="flex items-center justify-between border-t border-white/20 pt-4">
        <span className="caps text-xs tracking-wider opacity-80">
          0{i + 1} / 0{items.length}
        </span>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => go(-1)}
            aria-label="Previous quote"
            className="flex h-10 w-10 items-center justify-center rounded-full bg-white/20 text-white hover:bg-white hover:text-ink transition"
          >
            <ArrowLeft className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => go(1)}
            aria-label="Next quote"
            className="flex h-10 w-10 items-center justify-center rounded-full bg-white/20 text-white hover:bg-white hover:text-ink transition"
          >
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

export function Accordion({
  items,
}: {
  items: { title: string; body: string }[];
}) {
  const [openIndex, setOpenIndex] = useState<number | null>(0);

  return (
    <div className="divide-y divide-line border-y border-line">
      {items.map((item, idx) => {
        const isOpen = openIndex === idx;
        return (
          <div key={item.title} className="py-4">
            <button
              type="button"
              onClick={() => setOpenIndex(isOpen ? null : idx)}
              className="flex w-full items-center justify-between text-left font-medium text-lg text-ink hover:text-violet transition"
            >
              <span>{item.title}</span>
              <ChevronDown
                className={`h-5 w-5 transition-transform duration-200 ${isOpen ? "rotate-180 text-violet" : "text-muted"}`}
              />
            </button>
            {isOpen && <p className="mt-3 text-sm text-muted leading-relaxed">{item.body}</p>}
          </div>
        );
      })}
    </div>
  );
}
