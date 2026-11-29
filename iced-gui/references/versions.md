# iced versions: map and migrations

Status as of 2026-11: the stable release is **0.14.0** (2025-12-07); 1.0 has
not been announced, the README still says "experimental". About 14 months
passed between 0.13.1 and 0.14.0.

| Version | Date | API era | Key points |
|--------|------|---------|----------|
| ≤0.12 | 2024-02 (0.12.1) | `Sandbox`/`Application` traits, `Command`, `Stylesheet` | the skill does not apply directly |
| 0.13.0 | 2024-09-18 | functional API | see below |
| 0.13.1 | 2024-09-19 | — | fixes only |
| 0.14.0 | 2025-12-07 | the same | mostly additive |

## 0.12 → 0.13 (the main break)

- `Command` → **`Task`**; tasks became abortable
  (`task::Handle`, `abort_on_drop`).
- The `Sandbox`/`Application` traits were replaced by the functional API:
  `iced::run(update, view)`, `iced::application(title_or_boot, update,
  view)`; the `Program` trait and the `Daemon` API (no window) appeared.
- Class-based theming + **closure styling** of widgets (`.style(|
  theme, status| ...)`) instead of `Stylesheet` traits.
- The new renderer architecture `iced_wgpu`/`iced_tiny_skia`,
  type-driven fallback, winit 0.30.
- The internals of `Task` and `Subscription` are hidden (less leakage).
- New widgets: `rich_text`, `markdown`, `stack`, `hover`, `center`;
  the `Ferra` theme.

Migration: rewrite `impl Application` to `iced::application(...)`,
`Command` → `Task`, style traits → closures. Mechanical, but it touches
every file of the application.

## 0.13 → 0.14 (mostly painless)

Additive: reactive rendering (#2662, fewer redundant redraws),
hot reloading (#3000), time-travel debugging (#2910), `Animation` API
(#2757), headless testing (#2698), e2e tests (#3059), IME (#2777);
widgets `table`, `grid`, `sensor`, `float`.

Behavioral changes that may bite:

- `Task::perform` relaxed to `FnOnce` (#2827);
- synchronous `Task` execution and `RedrawRequested` consistency
  (#3084) — re-check the code that relied on asynchronous batching of
  redraws;
- the `crisp` feature (quad snapping) is now among the defaults — shape
  edges look different (sharper).

The default features of 0.14: `wgpu`, `tiny-skia`, `crisp`, `web-colors`,
`thread-pool`, `linux-theme-detection`, `x11`, `wayland`. The default
executor is thread-pool; `tokio`/`smol` are optional feature toggles that
switch `executor::Default`.

## Checklist for an upgrade

1. Read the CHANGELOG.md section of the target version (repo iced-rs/iced).
2. Bump the pin, `cargo build`, sort the errors by the categories above.
3. Check the default features of your version: docs.rs
   `crate/iced/<version>/features`.
4. Run visually: renderer fallback, fonts, corner radii
   (crisp), Task timing.
