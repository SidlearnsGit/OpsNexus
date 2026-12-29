import { useId } from "react";

export function OpsNexusLogo({ size = 36 }: { size?: number }) {
  const id = useId();
  const grad1 = `opsnexus-orbital-1-${id}`;
  const grad2 = `opsnexus-orbital-2-${id}`;

  return (
    <svg
      viewBox="0 0 64 64"
      width={size}
      height={size}
      aria-hidden="true"
      className="opsnexus-logo-svg"
    >
      <defs>
        <linearGradient id={grad1} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#38e0c4" />
          <stop offset="100%" stopColor="#38bdf8" />
        </linearGradient>
        <linearGradient id={grad2} x1="100%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#818cf8" />
          <stop offset="100%" stopColor="#38bdf8" />
        </linearGradient>
      </defs>
      <path
        d="M11 32 A21 21 0 0 1 46 16"
        fill="none"
        stroke={`url(#${grad1})`}
        strokeWidth="4.6"
        strokeLinecap="round"
      />
      <path
        d="M53 32 A21 21 0 0 1 18 48"
        fill="none"
        stroke={`url(#${grad2})`}
        strokeWidth="4.6"
        strokeLinecap="round"
      />
      <polygon points="32,20 44,32 32,44 20,32" fill={`url(#${grad1})`} />
      <polygon points="32,26 38,32 32,38 26,32" fill="#04111f" />
      <circle cx="46" cy="16" r="3.2" fill="#38e0c4" />
      <circle cx="18" cy="48" r="3.2" fill="#818cf8" />
    </svg>
  );
}
