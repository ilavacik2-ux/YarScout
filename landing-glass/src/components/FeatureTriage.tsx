import { motion } from 'motion/react';
import { ArrowDown, CheckCircle2, Filter, ShieldX } from 'lucide-react';
import { SectionEyebrow } from './Primitives';

const chips = [
  'Минус-слова',
  'Только частники',
  'Без поднятий (VAS)',
  'Чёрный список',
];

const rejectedTags = [
  'Ломбарды и скупки',
  'Коммерческие магазины',
  'На запчасти / под восстановление',
  'Рекламные поднятия (VAS)',
];

const passedDeals = [
  { title: 'iPhone 15 Pro 256 ГБ', meta: 'Москва · Частник', price: '64 900 ₽', diff: '−27%' },
  { title: 'PlayStation 5 Slim + 2 пада', meta: 'Казань · Частник', price: '38 500 ₽', diff: '−23%' },
];

export function FeatureTriage() {
  return (
    <section
      id="triage"
      className="relative z-10 max-w-[1360px] mx-auto px-6 md:px-10 py-20 md:py-28"
    >
      <div className="grid md:grid-cols-2 gap-10 md:gap-20 items-center">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.25 }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
        >
          <SectionEyebrow label="Как работает фильтр" tag="Без спама" />

          <h2 className="mt-5 text-3xl md:text-5xl font-semibold tracking-tight leading-[1.04]">
            Отсекаем хлам.
            <br />
            Оставляем выгоду.
          </h2>

          <p className="mt-6 text-white/60 text-base leading-[1.6] max-w-lg">
            Из сотен новых объявлений на Avito 90% — это перекупы, магазины и битая техника. YarScout автоматически фильтрует поток и присылает в Telegram только реальные выгодные лоты от владельцев.
          </p>

          <div className="mt-8 flex flex-wrap gap-2">
            {chips.map((chip) => (
              <span
                key={chip}
                className="text-xs text-white/75 px-3.5 py-1.5 rounded-full border border-white/10 bg-white/[0.03]"
              >
                {chip}
              </span>
            ))}
          </div>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.2 }}
          transition={{ duration: 0.7, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
          className="liquid-glass rounded-3xl p-6 space-y-4"
        >
          {/* Step 1: Incoming */}
          <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-4 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-white/[0.06] flex items-center justify-center text-white/75">
                <Filter className="w-4 h-4" />
              </div>
              <div>
                <div className="text-xs font-semibold text-white">1. Входящий поток Avito</div>
                <div className="text-[11px] text-white/50">Все новые объявления по вашим запросам</div>
              </div>
            </div>
            <span className="text-sm font-semibold text-white tabular-nums">148</span>
          </div>

          <div className="flex justify-center text-white/25">
            <ArrowDown className="w-4 h-4" />
          </div>

          {/* Step 2: Filtered out */}
          <div className="rounded-2xl border border-red-400/20 bg-red-500/[0.05] p-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5 text-xs font-semibold text-red-300">
                <ShieldX className="w-4 h-4" />
                <span>2. Автоматически отсеяно</span>
              </div>
              <span className="text-xs font-semibold text-red-300 tabular-nums">−142</span>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {rejectedTags.map((tag) => (
                <span
                  key={tag}
                  className="text-[11px] px-2.5 py-1 rounded-full bg-black/30 border border-white/10 text-white/55"
                >
                  {tag}
                </span>
              ))}
            </div>
          </div>

          <div className="flex justify-center text-[#A4F4FD]/50">
            <ArrowDown className="w-4 h-4" />
          </div>

          {/* Step 3: Clean Telegram feed */}
          <div className="rounded-2xl border border-[#00d2ff]/40 bg-[#00d2ff]/[0.07] p-4">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#A4F4FD]">
                <CheckCircle2 className="w-4 h-4" />
                <span>3. Отправлено вам в Telegram</span>
              </div>
              <span className="text-xs font-semibold text-[#A4F4FD] tabular-nums">6 лотов</span>
            </div>
            <div className="space-y-2">
              {passedDeals.map((deal) => (
                <div
                  key={deal.title}
                  className="rounded-xl bg-black/40 border border-white/10 px-3.5 py-2.5 flex items-center justify-between gap-2"
                >
                  <div>
                    <div className="text-xs font-medium text-white">{deal.title}</div>
                    <div className="text-[11px] text-white/45">{deal.meta}</div>
                  </div>
                  <div className="text-right">
                    <div className="text-xs font-semibold text-white tabular-nums">{deal.price}</div>
                    <div className="text-[11px] text-emerald-300 tabular-nums">{deal.diff}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
}
