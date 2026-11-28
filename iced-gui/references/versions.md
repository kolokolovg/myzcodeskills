# Версии iced: карта и миграции

Статус на 2026-11: стабильная — **0.14.0** (2025-12-07); 1.0 не
анонсирован, README по-прежнему «experimental». Между 0.13.1 и 0.14.0
прошло ~14 месяцев.

| Версия | Дата | API-эра | Ключевое |
|--------|------|---------|----------|
| ≤0.12 | 2024-02 (0.12.1) | трейты `Sandbox`/`Application`, `Command`, `Stylesheet` | скилл не применяется напрямую |
| 0.13.0 | 2024-09-18 | функциональный API | см. ниже |
| 0.13.1 | 2024-09-19 | — | только фиксы |
| 0.14.0 | 2025-12-07 | та же | в основном аддитивно |

## 0.12 → 0.13 (главный разрыв)

- `Command` → **`Task`**; таски стали абортабельными
  (`task::Handle`, `abort_on_drop`).
- Трейты `Sandbox`/`Application` заменены на функциональный API:
  `iced::run(update, view)`, `iced::application(title_or_boot, update,
  view)`; появился `Program`-трейт и `Daemon` API (без окна).
- Классовая темизация + **closure-стилизация** виджетов (`.style(|
  theme, status| ...)`) вместо `Stylesheet`-трейтов.
- Новая архитектура рендереров `iced_wgpu`/`iced_tiny_skia`,
  type-driven fallback, winit 0.30.
- Внутренности `Task` и `Subscription` скрыты (меньше leakage).
- Новые виджеты: `rich_text`, `markdown`, `stack`, `hover`, `center`;
  тема `Ferra`.

Миграция: переписать `impl Application` на `iced::application(...)`,
`Command` → `Task`, стилевые трейты → closures. Механически, но
затрагивает каждый файл приложения.

## 0.13 → 0.14 (в основном безболезненно)

Аддитивно: reactive rendering (#2662, меньше лишних перерисовок),
hot reloading (#3000), time-travel debugging (#2910), `Animation` API
(#2757), headless-тестирование (#2698), e2e-тесты (#3059), IME (#2777);
виджеты `table`, `grid`, `sensor`, `float`.

Поведенческие изменения, которые могут задеть:

- `Task::perform` ослаблен до `FnOnce` (#2827);
- синхронное исполнение `Task` и консистентность `RedrawRequested`
  (#3084) — код, рассчитанный на асинхронный батчинг отрисовки,
  перепроверить;
- фича `crisp` (quad snapping) теперь в дефолтных — рёбра фигур
  выглядят иначе (резче).

Дефолтные фичи 0.14: `wgpu`, `tiny-skia`, `crisp`, `web-colors`,
`thread-pool`, `linux-theme-detection`, `x11`, `wayland`. Executor
по умолчанию — thread-pool; `tokio`/`smol` — опциональные флаги
переключения `executor::Default`.

## Проверка при переходе

1. Прочитать CHANGELOG.md раздел нужной версии (репо iced-rs/iced).
2. Поднять пин, `cargo build`, разбор ошибок по категориям выше.
3. Сверить дефолтные фичи своей версии: docs.rs
   `crate/iced/<версия>/features`.
4. Прогнать визуально: renderer-fallback, шрифты, скругления
   (crisp), тайминги Task.
