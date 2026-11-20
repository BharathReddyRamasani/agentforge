"use client";

import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { Badge, Photo } from "./Bits";

export type ProjectItem = {
  slug: string;
  client: string;
  year: string;
  title: string;
  description: string;
  cover: string;
  disciplines: string[];
  stack: string;
};

export function ProjectCard({
  project,
  size = "md",
  className = "",
}: {
  project: ProjectItem;
  size?: "md" | "lg";
  className?: string;
}) {
  return (
    <Link
      href={`/templates`}
      className={`group flex flex-col rounded-[30px] bg-white p-2.5 pb-6 border border-line transition-all duration-300 hover:shadow-card hover:-translate-y-1 ${className}`}
    >
      <div className="relative overflow-hidden rounded-[22px]">
        <Photo
          src={project.cover}
          ratio={size === "lg" ? "16/10" : "4/3"}
          zoom
          className="rounded-[22px]"
          alt={project.title}
        />
        <span className="absolute top-3 right-3 flex size-11 items-center justify-center rounded-full bg-white text-ink opacity-0 transition-all duration-200 group-hover:opacity-100 group-hover:bg-violet group-hover:text-white shadow-md">
          <ArrowUpRight className="size-5" strokeWidth={2} />
        </span>
      </div>

      <div className="flex flex-1 flex-col px-3 pt-5">
        <div className="flex items-baseline justify-between gap-3">
          <p className="caps text-muted text-xs font-semibold">{project.client}</p>
          <span className="text-xs text-muted font-mono">{project.stack}</span>
        </div>
        <h3
          className={`mt-2 font-semibold tracking-tight text-ink transition-colors group-hover:text-violet ${
            size === "lg" ? "text-[clamp(1.4rem,1.1rem+0.8vw,1.9rem)]" : "text-xl"
          }`}
        >
          {project.title}
        </h3>
        <p className="mt-2 text-sm text-muted line-clamp-2">{project.description}</p>
        <div className="mt-4 flex flex-wrap gap-1.5">
          {project.disciplines.map((d) => (
            <Badge key={d} tone="neutral">
              {d}
            </Badge>
          ))}
        </div>
      </div>
    </Link>
  );
}
