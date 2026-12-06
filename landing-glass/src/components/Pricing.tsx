import { useState } from 'react';
import { ChevronRight, ShieldCheck, Zap } from 'lucide-react';
import { BOT_URL } from './Primitives';

interface TermOption {
  months: 1 | 3 | 6 | 12;
  label: string;
  discount: number;
}

const TERMS: TermOption[] = [
  { months: 1, label: '1 месяц', discount: 0 },
  { months: 3, label: '3 месяца', discount: 5 },
  { months: 6, label: '6 месяцев', discount: 10 },
  { months: 12, label: '1 год', discount: 15 },
];

interface Plan {
  tier: string;
  badge: string;
  speedStat: string;
  baseMonthly: number;
  description: string;
  features: string[];
  popular?: boolean;
  ctaLabel: string;
  href: string;
}

const plans: Plan[] = [
  {
    tier: 'Пробный',
    badge: 'Старт · 48 часов',
    speedStat: '2 радара · Опрос 15 сек',
    baseMonthly: 0,
    description:
      'Идеально, чтобы протестировать перехват на своих товарах и увидеть первые выгодные лоты прямо в Telegram.',
    features: [
      'До 2 активных радаров одновременно',
      '48 часов полного доступа при старте',
      'Мгновенные карточки с фото в Telegram',
      'Фильтр минус-слов и бюджета',
      'Работает в облаке 24/7 без вашего ПК',
    ],
    ctaLabel: 'Попробовать бесплатно',
    href: `${BOT_URL}?start=register`,
  },
  {
    tier: 'Pro',
    badge: 'Хит продаж',
    speedStat: '15 радаров · Опрос 5 сек',
    baseMonthly: 1490,
    description:
      'Окупается с первой найденной сделки. Для тех, кто регулярно ловит iPhone, ноутбуки, видеокарты и авто.',
    features: [
      'До 15 активных радаров под разные модели',
      'Ускоренный перехват каждые 5 секунд',
      'Умное отсечение магазинов и ломбардов',
      'Игнорирование рекламных поднятий (VAS)',
      'Выделенный пул RU-прокси и чёрный список',
    ],
    popular: true,
    ctaLabel: 'Подключить Pro в Telegram',
    href: `${BOT_URL}?start=buy_pro`,
  },
  {
    tier: 'Team',
    badge: 'Максимум скорости',
    speedStat: '50 радаров · Опрос 3 сек',
    baseMonthly: 3490,
    description:
      'Для профессиональных реселлеров, скупщиков и команд, работающих по всей России с Авито Доставкой.',
    features: [
      'До 50 активных радаров без пауз',
      'Максимальная скорость перехвата (3 сек)',
      'Мульти-региональный поиск по всей РФ',
      'Приоритетная ротация свежих RU-IP',
      'Персональная поддержка и настройка фильтров',
    ],
    ctaLabel: 'Подключить Team в Telegram',
    href: `${BOT_URL}?start=buy_team`,
  },
];

const formatRub = (n: number) =>
  new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 }).format(Math.round(n)) + ' ₽';

function CheckMark() {
  return (
    <span className="c3-check" aria-hidden="true">
      <svg width="11" height="11" viewBox="0 0 12 12" fill="none">
        <path
          d="M2.2 6.2L4.8 8.8L9.8 3.4"
          stroke="#A4F4FD"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </span>
  );
}

export function Pricing() {
  const [term, setTerm] = useState<TermOption>(TERMS[0]);

  return (
    <section id="pricing" className="c3-pricing-section">
      {/* Pricing fractal noise filter */}
      <svg
        className="absolute w-0 h-0 pointer-events-none"
        aria-hidden="true"
        focusable="false"
      >
        <defs>
          <filter id="c3-noise">
            <feTurbulence
              type="fractalNoise"
              baseFrequency="0.5"
              numOctaves="2"
              stitchTiles="stitch"
            />
            <feComponentTransfer>
              <feFuncA type="linear" slope="0.075" />
            </feComponentTransfer>
            <feComposite in2="SourceGraphic" operator="in" result="noise" />
            <feBlend in="SourceGraphic" in2="noise" mode="overlay" />
          </filter>
        </defs>
      </svg>

      {/* Watermark backdrop */}
      <div className="c3-watermark-container">
        <div className="c3-watermark-main">
          <span className="c3-watermark-line-1">Выбирай скорость.</span>
          <span className="c3-watermark-line-2">Забирай выгоду</span>
        </div>
      </div>

      {/* Term selector: 1 / 3 / 6 / 12 months */}
      <div
        role="radiogroup"
        aria-label="Срок подписки"
        className="relative z-[4] mt-6 grid grid-cols-2 sm:inline-flex items-center justify-center gap-1.5 p-1.5 rounded-2xl sm:rounded-full border border-white/10 bg-black/50 backdrop-blur-md w-full max-w-[340px] sm:w-auto sm:max-w-none"
      >
        {TERMS.map((item) => {
          const active = item.months === term.months;
          return (
            <button
              key={item.months}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => setTerm(item)}
              className={`px-4 py-2 rounded-full text-xs font-medium transition-all flex items-center gap-1.5 ${
                active
                  ? 'bg-white text-black shadow-sm'
                  : 'text-white/70 hover:text-white hover:bg-white/5'
              }`}
            >
              <span>{item.label}</span>
              {item.discount > 0 && (
                <span
                  className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${
                    active
                      ? 'bg-black/10 text-black'
                      : 'bg-[#00d2ff]/15 text-[#A4F4FD]'
                  }`}
                >
                  −{item.discount}%
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Pricing 3-card grid */}
      <div className="c3-grid" aria-live="polite">
        {plans.map((plan) => {
          const discountedMonthly = plan.baseMonthly * (1 - term.discount / 100);
          const total = discountedMonthly * term.months;
          const savings = plan.baseMonthly * term.months - total;

          return (
            <article
              key={plan.tier}
              className={`c3-card ${plan.popular ? 'c3-card-popular' : ''}`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="c3-tier-small">{plan.tier}</div>
                <span
                  className={`px-3 py-1 rounded-full text-[11px] font-semibold tracking-wide ${
                    plan.popular
                      ? 'bg-[#00d2ff]/20 text-[#A4F4FD] border border-[#00d2ff]/40'
                      : 'bg-white/[0.06] text-white/65 border border-white/10'
                  }`}
                >
                  {plan.badge}
                </span>
              </div>

              <div className="c3-tier-large flex items-baseline gap-2">
                <span>{plan.baseMonthly === 0 ? '0 ₽' : formatRub(term.months === 1 ? discountedMonthly : total)}</span>
                {plan.baseMonthly > 0 && (
                  <span className="text-sm font-normal text-white/45">
                    {term.months === 1 ? '/ мес' : `/ ${term.label}`}
                  </span>
                )}
              </div>

              <div className="mt-1.5 text-xs text-white/45 min-h-[1.25rem]">
                {plan.baseMonthly === 0
                  ? 'Бесплатно без привязки карты'
                  : term.months === 1
                    ? 'Помесячная подписка · отмена в 1 клик'
                    : `${formatRub(discountedMonthly)}/мес · экономия ${formatRub(savings)}`}
              </div>

              <div className="mt-5 px-3.5 py-2.5 rounded-xl bg-white/[0.04] border border-white/10 flex items-center gap-2 text-xs font-medium text-[#A4F4FD]">
                <Zap className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                <span>{plan.speedStat}</span>
              </div>

              <p className="c3-desc">{plan.description}</p>

              <ul className="c3-list">
                {plan.features.map((feature) => (
                  <li key={feature}>
                    <CheckMark />
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>

              <a
                href={plan.href}
                target="_blank"
                rel="noopener noreferrer"
                className="c3-btn"
              >
                <span>{plan.ctaLabel}</span>
                <ChevronRight className="w-4 h-4" aria-hidden="true" />
              </a>
            </article>
          );
        })}
      </div>

      {/* Trust bar */}
      <div className="c3-toggle-wrap justify-center">
        <div className="flex items-center gap-2 text-xs text-white/55">
          <ShieldCheck className="w-4 h-4 text-[#A4F4FD] shrink-0" aria-hidden="true" />
          <span>Серверы и RU-прокси уже включены в стоимость</span>
        </div>
      </div>
    </section>
  );
}
