"use client";

import { Info } from "lucide-react";
import type { ReactNode } from "react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

export function ContextHelp({ label, children }: { label: string; children: ReactNode }) {
  const name = `About ${label}`;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={name}
          className="inline-flex size-9 shrink-0 items-center justify-center rounded-full text-brand-link hover:bg-brand-cta-tint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring print:hidden"
        >
          <Info className="size-4" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent
        aria-label={name}
        collisionPadding={12}
        className="p-4 text-sm leading-relaxed"
      >
        {children}
      </PopoverContent>
    </Popover>
  );
}
