/** Фон: чёрное небо, сине-голубое свечение и тонкие волны у горизонта. */
export function Aurora({ dimmed = false }: { dimmed?: boolean }) {
  return (
    <div className={dimmed ? "aurora aurora-dimmed" : "aurora"} aria-hidden>
      <div className="aurora-glow aurora-indigo" />
      <div className="aurora-glow aurora-sky" />
      <div className="aurora-glow aurora-horizon" />
      <div className="aurora-rays" />
      <svg
        className="aurora-waves"
        aria-hidden
        viewBox="0 0 960 120"
        preserveAspectRatio="none"
      >
        <path d="M0 58C90 14 170 14 250 60S420 118 520 62 760 26 960 70" />
        <path d="M0 58C80 100 170 116 270 70S400 8 520 54 780 104 960 62" />
      </svg>
    </div>
  );
}
