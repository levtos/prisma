/** The Kaleido mark: one petal, turned six times. */
export function KaleidoLogo() {
  return <svg viewBox="-16 -16 32 32" width={28} height={28} aria-hidden="true" className="shrink-0 fill-accent">
    {Array.from({ length: 6 }, (_, index) => <path key={index} transform={`rotate(${60 * index})`} d="M0 -15 7 -8 2 -2 -1 -6Z" />)}
  </svg>;
}
