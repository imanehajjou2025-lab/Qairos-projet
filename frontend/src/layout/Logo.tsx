/**
 * Logo QAIROS officiel (variantes générées par `scripts/make_logo.ps1` à partir de `Logo.png`).
 * - `full` : avec le slogan (connexion) ;
 * - `compact` : sans slogan, illisible en petit (menu déplié) ;
 * - `icon` : bouclier seul (menu replié).
 * Les deux thèmes sont rendus, la feuille de style n'en affiche qu'un.
 */
import compactDark from '../assets/logo/compact-dark.png';
import compactLight from '../assets/logo/compact-light.png';
import fullDark from '../assets/logo/full-dark.png';
import fullLight from '../assets/logo/full-light.png';
import icon from '../assets/logo/icon.png';

const SOURCES = { full: [fullLight, fullDark], compact: [compactLight, compactDark] } as const;

export function Logo({
  variant = 'compact',
  className = '',
}: {
  variant?: 'full' | 'compact' | 'icon';
  className?: string;
}) {
  if (variant === 'icon') return <img src={icon} alt="QAIROS" className={`fx-pop ${className}`} />;
  const [light, dark] = SOURCES[variant];
  return (
    <span className={`fx-pop block ${className}`}>
      <img src={light} alt="QAIROS" className="logo-light h-auto w-full" />
      <img src={dark} alt="QAIROS" className="logo-dark h-auto w-full" />
    </span>
  );
}
