import Link from "next/link";

export function LogoMark({ size = 28, className = "" }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 256 256" aria-hidden="true" className={className}>
      <defs>
        <linearGradient id="dl-mark" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#FFCA89" />
          <stop offset=".48" stopColor="#FF793E" />
          <stop offset="1" stopColor="#C44816" />
        </linearGradient>
      </defs>
      <path d="M45 42 Q45 28 61 37 L202 111 Q224 124 202 139 L61 219 Q45 228 45 212 Z" fill="url(#dl-mark)" />
      <path d="M93 91 L157 128 L93 165 Z" fill="#0B0F1A" />
      <path d="M109 76 L177 115 Q195 127 177 139 L109 179" fill="none" stroke="#F9FAFB" strokeWidth="13" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Logo({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-ink" aria-label="DemoLens home">
      <LogoMark />
      <span>DemoLens</span>
    </Link>
  );
}
