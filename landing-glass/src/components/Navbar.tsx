import { useState } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { Menu, X } from 'lucide-react';
import { LogoMark, PrimaryPillButton } from './Primitives';

const navLinks = [
  { label: 'Радар', href: '#radar-demo' },
  { label: 'Фильтры', href: '#triage' },
  { label: 'Категории', href: '#categories' },
  { label: 'Отзывы', href: '#testimonials' },
  { label: 'Тарифы', href: '#pricing' },
];

export function Navbar() {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <header className="relative z-30">
      <motion.nav
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, ease: 'easeOut' }}
        aria-label="Основная навигация"
        className="max-w-[1360px] mx-auto px-6 md:px-10 py-5 flex items-center justify-between"
      >
        <a
          href="#top"
          aria-label="YarScout — наверх"
          className="text-white hover:opacity-85 transition-opacity"
        >
          <LogoMark className="w-8 h-8" />
        </a>

        <div className="hidden md:flex items-center gap-8">
          {navLinks.map((item, i) => (
            <motion.a
              key={item.href}
              href={item.href}
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, ease: 'easeOut', delay: 0.1 + i * 0.05 }}
              className="text-white/70 text-sm font-medium hover:text-white transition-colors"
            >
              {item.label}
            </motion.a>
          ))}
        </div>

        <div className="hidden md:block">
          <PrimaryPillButton label="Открыть в Telegram" />
        </div>

        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-expanded={mobileOpen}
          aria-controls="mobile-nav"
          aria-label={mobileOpen ? 'Закрыть меню' : 'Открыть меню'}
          className="md:hidden w-10 h-10 rounded-full border border-white/10 bg-white/5 flex items-center justify-center text-white hover:bg-white/10 transition-colors"
        >
          {mobileOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
        </button>
      </motion.nav>

      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            id="mobile-nav"
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.2 }}
            className="md:hidden absolute inset-x-6 top-[76px] liquid-glass rounded-2xl p-4 bg-[#0e1014]/95 border border-white/10 flex flex-col gap-2 z-40"
          >
            {navLinks.map((item) => (
              <a
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className="px-3 py-2.5 rounded-xl text-sm font-medium text-white/80 hover:text-white hover:bg-white/5 transition-colors"
              >
                {item.label}
              </a>
            ))}
            <div className="pt-2">
              <PrimaryPillButton label="Открыть в Telegram" full />
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
