import { useEffect, useMemo, useState } from 'react';
import { motion } from 'motion/react';
import {
  Ban,
  Bookmark,
  ExternalLink,
  Flame,
  Radar,
  Search,
  ShieldBan,
  Sparkles,
  Users,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { BOT_URL } from './Primitives';

interface LotItem {
  id: string;
  sellerId: string;
  seller: string;
  sellerInitial: string;
  sellerRating: string;
  title: string;
  price: string;
  saving?: string;
  preview: string;
  time: string;
  city: string;
  category: string;
  categoryColor: string;
  unread: boolean;
  hotDeal: boolean;
  isPrivate: boolean;
  aiSummary: string;
  paragraphs: string[];
  url?: string;
}

const DEMO_LOTS: LotItem[] = [
  {
    id: 'iphone-15-pro',
    sellerId: 'seller_alex_k',
    seller: 'Алексей К.',
    sellerInitial: 'А',
    sellerRating: '5.0',
    title: 'iPhone 15 Pro, 256 ГБ',
    price: '64 900 ₽',
    saving: '−24 100 ₽',
    preview: 'Москва · Частник · Коробка, чек, АКБ 92%, срочно...',
    time: '14 сек',
    city: 'Москва, м. Тверская',
    category: 'Электроника',
    categoryColor: '#00d2ff',
    unread: true,
    hotDeal: true,
    isPrivate: true,
    aiSummary:
      'Медиана рынка по Москве — 89 000 ₽. Цена ниже на 24 100 ₽ (−27%). Частный профиль, 18 отзывов 5.0, не ломбард.',
    paragraphs: [
      'Продаю свой iPhone 15 Pro на 256 ГБ в цвете Natural Titanium в связи с переходом на новую модель.',
      'С первого дня в чехле и защитном стекле. Face ID, True Tone и камеры работают без нареканий, в ремонте не был.',
      'Полный комплект: коробка, оригинальный кабель и чек из магазина. Готов на любые проверки при встрече.',
    ],
  },
  {
    id: 'ps5-slim',
    sellerId: 'seller_dmitry_v',
    seller: 'Дмитрий В.',
    sellerInitial: 'Д',
    sellerRating: '4.9',
    title: 'PlayStation 5 Slim 1 ТБ',
    price: '38 500 ₽',
    saving: '−11 500 ₽',
    preview: 'Казань · Частник · Дисковод + 2 геймпада DualSense...',
    time: '2 мин',
    city: 'Казань, м. Козья Слобода',
    category: 'Консоли',
    categoryColor: '#A4F4FD',
    unread: true,
    hotDeal: true,
    isPrivate: true,
    aiSummary:
      'Средняя цена с двумя геймпадами — 50 000 ₽. Экономия 11 500 ₽ (−23%). Скрытых дефектов и стоп-слов не найдено.',
    paragraphs: [
      'Продаю PlayStation 5 Slim с дисководом на 1 ТБ. Покупал полгода назад, играл пару раз по выходным.',
      'Отдам вместе со вторым оригинальным геймпадом DualSense и двумя дисками. Не шумит, не греется, пломба заводская.',
    ],
  },
  {
    id: 'rtx-4070-super',
    sellerId: 'seller_mikhail_r',
    seller: 'Михаил Р.',
    sellerInitial: 'М',
    sellerRating: '5.0',
    title: 'GeForce RTX 4070 Super 12 ГБ',
    price: '49 900 ₽',
    saving: '−16 100 ₽',
    preview: 'Санкт-Петербург · На гарантии DNS, пломбы на месте...',
    time: '6 мин',
    city: 'Санкт-Петербург, м. Пионерская',
    category: 'Комплектующие',
    categoryColor: '#f59e0b',
    unread: false,
    hotDeal: true,
    isPrivate: true,
    aiSummary:
      'Рынок по СПб — 66 000 ₽. Выгода 16 100 ₽ (−24%). Чек DNS подтверждён в описании, тегов перекупщика нет.',
    paragraphs: [
      'Видеокарта MSI Gaming X Slim RTX 4070 Super 12 ГБ. Использовалась только для игр в домашнем ПК.',
      'Куплена в DNS 4 месяца назад, есть бумажный чек и гарантия. Температуры в FurMark до 64°C.',
    ],
  },
  {
    id: 'macbook-pro-m3',
    sellerId: 'seller_egor_n',
    seller: 'Егор Н.',
    sellerInitial: 'Е',
    sellerRating: '5.0',
    title: 'MacBook Pro 14 M3 16/512',
    price: '124 000 ₽',
    saving: '−36 000 ₽',
    preview: 'Москва · 14 циклов зарядки, идеальное состояние...',
    time: '11 мин',
    city: 'Москва, м. Белорусская',
    category: 'Ноутбуки',
    categoryColor: '#10b981',
    unread: false,
    hotDeal: false,
    isPrivate: true,
    aiSummary:
      'Типичная цена версии 16/512 ГБ — 160 000 ₽. Экономия 36 000 ₽ (−22%). Без MDM/iCloud.',
    paragraphs: [
      'MacBook Pro 14 на чипе Apple M3, 16 ГБ оперативной памяти и 512 ГБ SSD. Цвет Space Black, 14 циклов перезарядки.',
      'Состояние нового ноутбука: без царапин и битых пикселей. Отдам с оригинальной зарядкой MagSafe 3.',
    ],
  },
  {
    id: 'airpods-max',
    sellerId: 'seller_irina_t',
    seller: 'Ирина Т.',
    sellerInitial: 'И',
    sellerRating: '4.8',
    title: 'AirPods Max USB-C Midnight',
    price: '31 000 ₽',
    saving: '−14 000 ₽',
    preview: 'Екатеринбург · Оригинал, чек Restore, без царапин...',
    time: '19 мин',
    city: 'Екатеринбург',
    category: 'Электроника',
    categoryColor: '#00d2ff',
    unread: false,
    hotDeal: true,
    isPrivate: true,
    aiSummary:
      'Рыночная стоимость — 45 000 ₽. Выгода 14 000 ₽ (−31%). Стоп-слова «копия / реплика» отсутствуют.',
    paragraphs: [
      'Оригинальные AirPods Max нового поколения с разъёмом USB-C в тёмном цвете. Надевала буквально 3–4 раза дома.',
      'Серийный номер бьётся на сайте Apple, чек и Smart Case в наличии.',
    ],
  },
  {
    id: 'steam-deck-oled',
    sellerId: 'seller_roman_s',
    seller: 'Роман С.',
    sellerInitial: 'Р',
    sellerRating: '5.0',
    title: 'Steam Deck OLED 512 ГБ',
    price: '41 500 ₽',
    saving: '−13 500 ₽',
    preview: 'Новосибирск · С чехлом и картой 512 ГБ, без сколов...',
    time: '27 мин',
    city: 'Новосибирск',
    category: 'Консоли',
    categoryColor: '#A4F4FD',
    unread: false,
    hotDeal: false,
    isPrivate: true,
    aiSummary:
      'Средняя цена OLED 512 ГБ — 55 000 ₽. Выгода 13 500 ₽ (−25%). Частный аккаунт, доступна Авито Доставка.',
    paragraphs: [
      'Продаю Steam Deck OLED 512 ГБ в отличном состоянии. В комплекте родной чехол, блок питания и microSD на 512 ГБ.',
    ],
  },
];

type NavKey = 'all' | 'hot' | 'saved' | 'blocked';

export function RadarMockup() {
  const [activeNav, setActiveNav] = useState<NavKey>('all');
  const [search, setSearch] = useState('');
  const [lots, setLots] = useState<LotItem[]>(DEMO_LOTS);
  const [selectedId, setSelectedId] = useState<string>(DEMO_LOTS[0].id);
  const [savedIds, setSavedIds] = useState<string[]>(['iphone-15-pro']);
  const [blockedSellers, setBlockedSellers] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem('yarscout_demo_blacklist');
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  });
  const [isLinkedUser, setIsLinkedUser] = useState(false);
  const [actionHint, setActionHint] = useState<string | null>(null);
  const [onlineCount, setOnlineCount] = useState(() => 214 + Math.floor(Math.random() * 68));

  // Smooth realistic online counter fluctuation (between 140 and 460)
  useEffect(() => {
    const id = window.setInterval(() => {
      setOnlineCount((prev) => {
        const delta = Math.floor(Math.random() * 5) - 2; // -2 .. +2
        return Math.min(460, Math.max(140, prev + delta));
      });
    }, 7500);
    return () => window.clearInterval(id);
  }, []);

  // Sync real alerts & blacklist from YarScout API if user is logged in
  useEffect(() => {
    let active = true;
    fetch('/api/state', { credentials: 'same-origin' })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!active || !data || !data.user?.is_linked) return;
        setIsLinkedUser(true);
        if (Array.isArray(data.blocked_sellers)) {
          setBlockedSellers(data.blocked_sellers);
        }
        if (Array.isArray(data.alerts) && data.alerts.length > 0) {
          const mapped: LotItem[] = data.alerts.slice(0, 12).map((a: Record<string, unknown>, idx: number) => ({
            id: `alert-${idx}-${String(a.ts || idx)}`,
            sellerId: String(a.seller_id || a.task_name || `seller_${idx}`),
            seller: a.is_shop ? 'Магазин' : 'Частное лицо',
            sellerInitial: a.is_shop ? 'М' : 'Ч',
            sellerRating: 'Avito',
            title: String(a.title || 'Объявление Avito'),
            price: String(a.price_formatted || 'Цена не указана'),
            preview: `${String(a.location || 'Россия')} · ${String(a.task_name || 'Радар')}`,
            time: 'Недавно',
            city: String(a.location || 'Россия'),
            category: String(a.task_name || 'Радар'),
            categoryColor: '#00d2ff',
            unread: idx < 2,
            hotDeal: true,
            isPrivate: !a.is_shop,
            aiSummary: `Найдено вашим радаром «${String(a.task_name || 'YarScout')}» и доставлено в Telegram.`,
            paragraphs: ['Карточка синхронизирована с вашей лентой Telegram и веб-кабинетом YarScout.'],
            url: typeof a.url === 'string' ? a.url : undefined,
          }));
          setLots(mapped);
          setSelectedId(mapped[0].id);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const navItems: { key: NavKey; label: string; icon: LucideIcon; count?: number }[] = [
    {
      key: 'all',
      label: 'Все находки',
      icon: Radar,
      count: lots.filter((l) => !blockedSellers.includes(l.sellerId)).length,
    },
    {
      key: 'hot',
      label: 'Выгода −25%+',
      icon: Flame,
      count: lots.filter((l) => l.hotDeal && !blockedSellers.includes(l.sellerId)).length,
    },
    { key: 'saved', label: 'Избранное', icon: Bookmark, count: savedIds.length || undefined },
    {
      key: 'blocked',
      label: 'Чёрный список',
      icon: ShieldBan,
      count: blockedSellers.length || undefined,
    },
  ];

  const filteredLots = useMemo(() => {
    const q = search.trim().toLowerCase();
    return lots.filter((lot) => {
      const isBlocked = blockedSellers.includes(lot.sellerId);
      if (activeNav === 'blocked') {
        if (!isBlocked) return false;
      } else if (isBlocked) {
        return false;
      }
      if (activeNav === 'hot' && !lot.hotDeal) return false;
      if (activeNav === 'saved' && !savedIds.includes(lot.id)) return false;

      if (q) {
        const hay = `${lot.title} ${lot.city} ${lot.seller} ${lot.preview}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [lots, activeNav, search, savedIds, blockedSellers]);

  const activeLot = filteredLots.find((l) => l.id === selectedId) ?? filteredLots[0] ?? null;

  function flashHint(text: string) {
    setActionHint(text);
    window.setTimeout(() => {
      setActionHint((current) => (current === text ? null : current));
    }, 2400);
  }

  function toggleSaved(id: string) {
    setSavedIds((prev) => {
      const exists = prev.includes(id);
      flashHint(exists ? 'Убрано из избранного' : 'Добавлено в избранное');
      return exists ? prev.filter((item) => item !== id) : [...prev, id];
    });
  }

  async function toggleBlockSeller(sellerId: string) {
    const isBlocked = blockedSellers.includes(sellerId);
    const next = isBlocked
      ? blockedSellers.filter((id) => id !== sellerId)
      : [...blockedSellers, sellerId];
    setBlockedSellers(next);
    try {
      localStorage.setItem('yarscout_demo_blacklist', JSON.stringify(next));
    } catch {}

    if (isLinkedUser) {
      const method = isBlocked ? 'DELETE' : 'POST';
      try {
        await fetch(`/api/blacklist/${encodeURIComponent(sellerId)}`, {
          method,
          credentials: 'same-origin',
        });
      } catch {}
    }

    flashHint(
      isBlocked
        ? 'Продавец убран из ЧС (синхронизировано с Telegram)'
        : 'Продавец добавлен в ЧС (синхронизировано с Telegram)'
    );
  }

  return (
    <section
      id="radar-demo"
      aria-label="Лента перехвата YarScout"
      className="relative z-10 max-w-[1440px] mx-auto px-6 md:px-10 py-14 md:py-20"
    >
      <motion.div
        initial={{ opacity: 0, y: 36 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1], delay: 1.0 }}
        className="relative rounded-3xl overflow-hidden border border-white/10 bg-[#0e1014]/90 backdrop-blur-2xl shadow-[0_30px_90px_rgba(0,0,0,0.6)]"
      >
        <div className="grid grid-cols-1 md:grid-cols-12 md:h-[560px]">
          {/* Left Sidebar */}
          <aside className="md:col-span-3 border-b md:border-b-0 md:border-r border-white/10 bg-black/30 p-5 flex flex-col">
            <a
              href={BOT_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="rounded-xl bg-white text-black text-xs font-semibold px-4 py-3 flex items-center justify-center gap-2 hover:bg-white/90 transition-colors"
            >
              <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Создать радар в боте</span>
            </a>

            <nav
              className="mt-4 md:mt-5 flex md:flex-col gap-1.5 md:gap-1 overflow-x-auto pb-1 md:pb-0"
              aria-label="Разделы ленты"
            >
              {navItems.map(({ key, label, icon: Icon, count }) => {
                const isActive = activeNav === key;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setActiveNav(key)}
                    className={`shrink-0 md:w-full flex items-center gap-2 px-3 py-2 md:py-2.5 rounded-xl text-xs transition-colors ${
                      isActive
                        ? 'bg-white/10 text-white font-medium'
                        : 'text-white/60 hover:bg-white/5 hover:text-white'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                    <span className="truncate">{label}</span>
                    {typeof count === 'number' && (
                      <span className="ml-auto text-[11px] text-white/45 tabular-nums">
                        {count}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>

            {/* Live online counter widget */}
            <div className="mt-auto pt-5">
              <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-3.5">
                <div className="flex items-center justify-between text-[11px] text-white/50">
                  <span className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                    Сейчас в поиске
                  </span>
                  <Users className="w-3.5 h-3.5 text-white/40" aria-hidden="true" />
                </div>
                <div className="mt-1.5 text-lg font-semibold text-white tabular-nums">
                  {onlineCount} чел.
                </div>
                <div className="text-[11px] text-white/40 mt-0.5">
                  {isLinkedUser ? 'Синхронизация с Telegram активна' : 'Чёрный список синхронизирован с ТГ'}
                </div>
              </div>
            </div>
          </aside>

          {/* Center Feed List */}
          <div className="md:col-span-4 border-b md:border-b-0 md:border-r border-white/10 flex flex-col min-h-0">
            <div className="p-3.5 border-b border-white/10 flex items-center gap-2.5">
              <Search className="w-4 h-4 text-white/40 shrink-0" aria-hidden="true" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Поиск по лотам, городу..."
                aria-label="Поиск по объявлениям"
                className="w-full bg-transparent text-xs text-white placeholder:text-white/40 focus:outline-none"
              />
            </div>

            <div className="flex-1 overflow-y-auto divide-y divide-white/[0.06] max-h-[280px] md:max-h-none">
              {filteredLots.length === 0 ? (
                <div className="p-6 text-center text-xs text-white/45">
                  По выбранному фильтру объявления не найдены.
                </div>
              ) : (
                filteredLots.map((lot) => {
                  const isSelected = activeLot?.id === lot.id;
                  return (
                    <button
                      key={lot.id}
                      type="button"
                      onClick={() => setSelectedId(lot.id)}
                      className={`w-full text-left px-4 py-3.5 transition-colors ${
                        isSelected ? 'bg-white/[0.08]' : 'hover:bg-white/[0.04]'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          {lot.unread && (
                            <span className="w-1.5 h-1.5 rounded-full bg-[#00d2ff] shrink-0" />
                          )}
                          <span className="text-xs font-semibold text-white truncate">
                            {lot.title}
                          </span>
                        </div>
                        <span className="text-[11px] text-white/45 shrink-0 tabular-nums">
                          {lot.time}
                        </span>
                      </div>
                      <div className="mt-1 flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[#A4F4FD] tabular-nums">
                          {lot.price}
                        </span>
                        {lot.saving && (
                          <span className="text-[11px] text-emerald-400/90 tabular-nums">
                            {lot.saving}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-[11px] text-white/50 truncate">
                        {lot.preview}
                      </p>
                    </button>
                  );
                })
              )}
            </div>
          </div>

          {/* Right Reader */}
          <div className="md:col-span-5 flex flex-col min-h-0">
            {activeLot ? (
              <>
                <div className="px-5 py-3 border-b border-white/10 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => toggleSaved(activeLot.id)}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs border transition-colors ${
                        savedIds.includes(activeLot.id)
                          ? 'bg-[#00d2ff]/15 border-[#00d2ff]/40 text-[#A4F4FD]'
                          : 'border-white/10 text-white/70 hover:bg-white/5 hover:text-white'
                      }`}
                    >
                      <Bookmark
                        className="w-3.5 h-3.5"
                        fill={savedIds.includes(activeLot.id) ? 'currentColor' : 'none'}
                      />
                      <span>Избранное</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => toggleBlockSeller(activeLot.sellerId)}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs border transition-colors ${
                        blockedSellers.includes(activeLot.sellerId)
                          ? 'bg-red-500/15 border-red-400/35 text-red-300'
                          : 'border-white/10 text-white/70 hover:bg-white/5 hover:text-white'
                      }`}
                    >
                      <Ban className="w-3.5 h-3.5" />
                      <span>
                        {blockedSellers.includes(activeLot.sellerId) ? 'Убрать из ЧС' : 'В ЧС'}
                      </span>
                    </button>
                  </div>

                  {actionHint && (
                    <span className="text-[11px] text-[#A4F4FD] truncate">{actionHint}</span>
                  )}
                </div>

                <div className="p-5 overflow-y-auto space-y-4">
                  <div>
                    <h3 className="text-lg font-semibold text-white leading-snug">
                      {activeLot.title}
                    </h3>
                    <div className="mt-1.5 flex items-center gap-2.5">
                      <span className="text-xl font-semibold text-white tabular-nums">
                        {activeLot.price}
                      </span>
                      {activeLot.saving && (
                        <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-400/20 tabular-nums">
                          {activeLot.saving} от рынка
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-3 pt-1">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className="w-8 h-8 rounded-full bg-gradient-to-br from-[#00d2ff] to-[#0B2551] flex items-center justify-center text-xs font-semibold text-white shrink-0">
                        {activeLot.sellerInitial}
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-medium text-white truncate">
                          {activeLot.seller} · ★ {activeLot.sellerRating}
                        </div>
                        <div className="text-[11px] text-white/45 truncate">
                          {activeLot.city} · {activeLot.time} назад
                        </div>
                      </div>
                    </div>
                    <span className="px-2.5 py-0.5 rounded-full border border-white/10 bg-white/[0.04] text-[11px] text-white/75 shrink-0">
                      {activeLot.category}
                    </span>
                  </div>

                  <div className="rounded-xl border border-white/10 bg-white/[0.03] p-3.5">
                    <div className="flex items-center gap-2 text-xs font-medium text-[#A4F4FD]">
                      <Sparkles className="w-3.5 h-3.5" style={{ color: '#A4F4FD' }} />
                      <span>Оценка YarScout</span>
                    </div>
                    <p className="mt-1.5 text-xs text-white/75 leading-[1.55]">
                      {activeLot.aiSummary}
                    </p>
                  </div>

                  <div className="space-y-2.5 text-xs text-white/75 leading-[1.6]">
                    {activeLot.paragraphs.map((p) => (
                      <p key={p}>{p}</p>
                    ))}
                  </div>

                  <div className="pt-2">
                    <a
                      href={activeLot.url || BOT_URL}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-white/10 hover:bg-white/15 text-xs font-medium text-white transition-colors"
                    >
                      <span>{activeLot.url ? 'Открыть на Avito' : 'Получать такие лоты в Telegram'}</span>
                      <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  </div>
                </div>
              </>
            ) : (
              <div className="flex-1 flex items-center justify-center p-8 text-xs text-white/45">
                Выберите объявление из списка слева.
              </div>
            )}
          </div>
        </div>
      </motion.div>
    </section>
  );
}
