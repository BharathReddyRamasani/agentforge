"use client";

import { LoaderCircle } from "lucide-react";
import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";

export type ButtonVariant = "solid" | "violet" | "outline" | "ghost" | "light";
export type ButtonSize = "sm" | "md" | "lg";

const base =
  "relative inline-flex select-none items-center justify-center gap-2 whitespace-nowrap rounded-full font-medium tracking-tight transition-all duration-200 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-45";

const variants: Record<ButtonVariant, string> = {
  solid: "bg-ink text-white hover:bg-neutral-800 active:bg-black shadow-sm",
  violet: "bg-violet text-white hover:bg-violet-deep hover:shadow-violet active:bg-violet-deep",
  outline: "border border-ink text-ink hover:bg-ink hover:text-white active:bg-black active:text-white bg-transparent",
  ghost: "text-ink hover:bg-soft active:bg-line bg-transparent",
  light: "bg-white text-ink hover:bg-violet hover:text-white active:bg-violet-deep active:text-white shadow-sm",
};

const sizes: Record<ButtonSize, string> = {
  sm: "h-10 px-4 text-sm",
  md: "h-12 px-6 text-[15px]",
  lg: "h-14 px-8 text-base font-semibold",
};

export function buttonClass(variant: ButtonVariant = "solid", size: ButtonSize = "md", className = "") {
  return `${base} ${variants[variant]} ${sizes[size]} ${className}`;
}

type Common = {
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: ReactNode;
  iconRight?: ReactNode;
  loading?: boolean;
};

export function Button({
  variant = "solid",
  size = "md",
  loading = false,
  icon,
  iconRight,
  className = "",
  children,
  disabled,
  type = "button",
  ...rest
}: Common & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type={type}
      className={buttonClass(variant, size, className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : icon}
      <span>{children}</span>
      {!loading && iconRight}
    </button>
  );
}

export function ButtonLink({
  variant = "solid",
  size = "md",
  icon,
  iconRight,
  className = "",
  href,
  children,
  onClick,
  ...rest
}: Common & { href: string; className?: string; children: ReactNode; onClick?: () => void }) {
  return (
    <Link href={href} onClick={onClick} className={buttonClass(variant, size, className)} {...rest}>
      {icon}
      <span>{children}</span>
      {iconRight}
    </Link>
  );
}
