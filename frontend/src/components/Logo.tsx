export function Logo({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="6" fill="var(--color-accent)" />
      <path
        d="M16 6l8 3v6c0 5-3.4 9-8 11-4.6-2-8-6-8-11V9z"
        fill="none"
        stroke="var(--color-sheet)"
        strokeWidth="2.2"
        strokeLinejoin="round"
      />
      <path
        d="M12.5 16l2.5 2.5 4.5-5"
        fill="none"
        stroke="var(--color-sheet)"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
