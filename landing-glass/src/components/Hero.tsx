import { motion } from 'motion/react';
import { PrimaryPillButton, gradientStyle } from './Primitives';

const ease = [0.22, 1, 0.36, 1] as const;

export function Hero() {
  return (
    <section
      id="top"
      className="relative z-10 max-w-[1360px] mx-auto px-6 md:px-10 pt-10 md:pt-28 pb-12 md:pb-20 text-center flex flex-col items-center"
    >
      <motion.h1
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.8, ease, delay: 0.3 }}
        className="text-4xl md:text-7xl lg:text-[5.25rem] font-semibold tracking-tight leading-[0.92]"
      >
        <span className="block text-white">Выгода на Авито.</span>
        <span
          className="inline-block animate-shiny pb-3 pt-1"
          style={gradientStyle}
        >
          Мгновенно
        </span>
      </motion.h1>

      <motion.p
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.7, ease, delay: 0.5 }}
        className="mt-8 text-white/65 max-w-lg text-base leading-[1.55]"
      >
        YarScout — AI-радар выгодных объявлений Avito. Находит товары ниже рынка, отсекает перекупщиков и присылает карточки в Telegram за секунды.
      </motion.p>

      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.7, ease, delay: 0.7 }}
        className="mt-8 flex flex-col items-center gap-3"
      >
        <PrimaryPillButton label="Запустить в Telegram" />
        <span className="text-xs text-white/45">
          2 радара бесплатно на 48 часов · Прокси и сервер уже включены
        </span>
      </motion.div>
    </section>
  );
}
