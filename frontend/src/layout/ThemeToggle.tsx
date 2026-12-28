import { Moon, Sun } from 'lucide-react';
import { useTheme } from '../features/theme/ThemeContext';

export function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const dark = theme === 'dark';
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={dark ? 'Passer au mode jour' : 'Passer au mode nuit'}
      title={dark ? 'Mode jour' : 'Mode nuit'}
      className="flex size-9 items-center justify-center rounded-full text-fg-muted transition hover:scale-110 hover:bg-accent/10 hover:text-accent"
    >
      {dark ? <Sun className="size-[18px]" /> : <Moon className="size-[18px]" />}
    </button>
  );
}
