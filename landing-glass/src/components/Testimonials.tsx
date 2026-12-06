import { motion } from 'motion/react';
import { Star } from 'lucide-react';
import { SectionEyebrow } from './Primitives';

const testimonials = [
  {
    initials: 'АС',
    name: 'Артём Соколов',
    role: 'Частный покупатель',
    city: 'Москва',
    catchBadge: 'MacBook M3 · −35 000 ₽',
    quote:
      '«Спасибо YarScout! Искал себе макбук почти две недели, но всё хорошее забирали за пару минут. Благодаря боту поймал отличный вариант на 35 тысяч дешевле рынка — написал продавцу первым через 20 секунд после выхода.»',
  },
  {
    initials: 'КВ',
    name: 'Кирилл Воронов',
    role: 'Сборка ПК на заказ',
    city: 'Санкт-Петербург',
    catchBadge: 'RTX 4070 · −16 100 ₽',
    quote:
      '«Раньше тратил по два часа в день на обновление поиска и всё равно натыкался на ломбарды. Настроил в YarScout минус-слова и фильтр магазинов — теперь в Telegram приходят только живые объявления от обычных людей.»',
  },
  {
    initials: 'ДМ',
    name: 'Денис Мельников',
    role: 'Перепродажа электроники',
    city: 'Казань',
    catchBadge: 'PS5 Slim · −12 500 ₽',
    quote:
      '«Спасибо ребятам за стабильную работу! Держим несколько радаров по разным городам под Авито Доставку. Бот присылает уведомления быстрее всех конкурентов, подписка отбилась буквально в первый же день.»',
  },
];

export function Testimonials() {
  return (
    <section
      id="testimonials"
      className="relative z-10 max-w-[1360px] mx-auto px-6 md:px-10 py-20 md:py-28 border-t border-white/10"
    >
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-6 mb-12">
        <div>
          <SectionEyebrow label="Отзывы" tag="Реальные уловы" />
          <h2 className="mt-4 text-3xl md:text-5xl font-semibold tracking-tight leading-[1.04]">
            Забирают лоты раньше
            <br />
            остальных перекупщиков.
          </h2>
        </div>
        <p className="text-sm text-white/55 max-w-sm leading-[1.6]">
          Средний пользователь YarScout окупает подписку уже на первой удачной сделке.
        </p>
      </div>

      <div className="flex md:grid md:grid-cols-3 gap-4 md:gap-6 overflow-x-auto snap-x snap-mandatory pb-2 -mx-6 px-6 md:mx-0 md:px-0 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {testimonials.map((item, i) => (
          <motion.figure
            key={item.name}
            initial={{ opacity: 0, y: 18 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.2 }}
            transition={{ duration: 0.6, delay: i * 0.08 }}
            className="liquid-glass rounded-3xl p-6 md:p-7 flex flex-col justify-between bg-[#0e1218]/65 shrink-0 w-[84vw] max-w-[340px] md:w-auto md:max-w-none snap-center"
          >
            <div>
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-full bg-gradient-to-br from-[#00d2ff]/80 to-[#0B2551] border border-white/15 flex items-center justify-center text-xs font-bold text-white shrink-0">
                    {item.initials}
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-white">{item.name}</div>
                    <div className="text-xs text-white/50">
                      {item.role} · {item.city}
                    </div>
                  </div>
                </div>
              </div>

              <div className="mt-4 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1 text-[#A4F4FD]" aria-label="Оценка 5 из 5">
                  {Array.from({ length: 5 }).map((_, idx) => (
                    <Star key={idx} className="w-3.5 h-3.5 fill-current" />
                  ))}
                </div>
                <span className="px-2.5 py-1 rounded-full bg-emerald-500/10 border border-emerald-400/20 text-[11px] font-medium text-emerald-300 tabular-nums">
                  {item.catchBadge}
                </span>
              </div>

              <blockquote className="mt-5 text-sm text-white/80 leading-[1.65]">
                {item.quote}
              </blockquote>
            </div>

            <figcaption className="mt-6 pt-4 border-t border-white/10 flex items-center justify-between text-[11px] text-white/45">
              <span>Отзыв из Telegram</span>
              <span className="uppercase tracking-wider text-white/70 font-medium">
                {item.city}
              </span>
            </figcaption>
          </motion.figure>
        ))}
      </div>
    </section>
  );
}
