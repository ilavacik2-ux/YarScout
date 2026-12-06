import { motion } from 'motion/react';
import { ChevronRight } from 'lucide-react';
import { BOT_URL, LogoMark, PrimaryPillButton } from './Primitives';

export function FinalCTA() {
  return (
    <>
      <section className="relative z-10 max-w-[1360px] mx-auto px-6 md:px-10 py-20 md:py-28">
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.25 }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
          className="liquid-glass relative overflow-hidden rounded-3xl px-8 py-16 md:py-24 text-center"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 opacity-30"
            style={{
              background:
                'radial-gradient(600px circle at 50% 0%, rgba(255,255,255,0.15), transparent 70%)',
            }}
          />

          <div className="relative z-10">
            <h2 className="text-4xl md:text-6xl font-semibold tracking-tight leading-[1.02]">
              Закройте вкладки.
              <br />
              Включите радар.
            </h2>

            <p className="mt-6 text-white/60 max-w-md mx-auto text-sm leading-[1.6]">
              Запустите первый поиск прямо в Telegram-боте за 30 секунд — без установки программ и покупки отдельных прокси.
            </p>

            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <PrimaryPillButton label="Запустить в Telegram" />
              <a
                href="#pricing"
                className="inline-flex items-center justify-center gap-2 rounded-full border border-white/15 text-white text-sm font-medium px-5 py-3 hover:bg-white/5 transition-colors"
              >
                <span>Сравнить тарифы</span>
                <ChevronRight className="w-4 h-4" />
              </a>
            </div>
          </div>
        </motion.div>
      </section>

      <footer className="relative z-10 max-w-[1360px] mx-auto px-6 md:px-10 pb-10 pt-8 border-t border-white/10 flex flex-wrap items-center justify-between gap-4 text-xs text-white/40">
        <div className="flex items-center gap-2.5 text-white/70">
          <LogoMark className="w-4 h-4" />
          <span>YarScout · Мониторинг Avito в реальном времени</span>
        </div>

        <div className="flex items-center gap-6">
          <a href="#radar-demo" className="hover:text-white transition-colors">
            Демо радара
          </a>
          <a href="#pricing" className="hover:text-white transition-colors">
            Тарифы
          </a>
          <a
            href={BOT_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-white transition-colors"
          >
            Telegram-бот
          </a>
        </div>
      </footer>
    </>
  );
}
