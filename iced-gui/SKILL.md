---
name: iced-gui
description: GUI development with iced (Rust): Elm/TEA architecture, running the application, Task and async, Subscription, widgets and layout, themes and styling, feature flags, wgpu/tiny-skia renderers and Linux pitfalls (llvmpipe, Wayland), version differences 0.12/0.13/0.14. Use for any contact with iced: writing or editing GUI code, review, debugging "it lags or the window won't start", updating the iced version, choosing widgets, styles, subscriptions, tokio integration.
---

# GUI with iced

The first action is to open the project's `Cargo.toml` and pin down the iced
version: this is a 0.x framework, the API breaks between minor versions, so
the version is pinned exactly (`=0.14.0`) and everything below is checked
against it.

API era: from 0.13 — the functional style (`iced::run`, `iced::application`,
`Task`). The `Sandbox`/`Application` traits (≤0.12) were removed in 0.14 —
old code in that style will not compile. Migration details:
[references/versions.md](references/versions.md).

Fact-checking discipline (signatures change between versions):

- Context7: the `/iced-rs/iced` library (0.13.1 and 0.14.0 available).
- docs.rs of the **release** version (`docs.rs/iced/0.14.0`);
  `docs.iced.rs` is master, do not confuse it with the stable API.
- The `examples/` of the iced-rs/iced monorepo — the main practical source
  of patterns; book.iced.rs is raw (half the chapters are placeholders).
- The repo's CHANGELOG.md — mandatory reading when moving between versions.

## Architecture: Elm (TEA)

The application is four parts:

1. **State** — the struct with ALL of the application's mutable state.
2. **Message** — an enum covering every interaction/event.
3. **update(state, message) -> Task** — the only place for mutations.
4. **view(state) -> Element** — a pure function: reads the state, returns
   widgets. No side effects, no interior mutability (`RefCell`/`Cell`) to
   work around it — only messages through `update`.

Message rules:

- `#[derive(Debug, Clone)]` (+ `Copy` where the data allows);
- data in variants is owned (`String`, not `&str`/`&'static str`): messages
  outlive the frame and go into queues;
- the enum can be split into per-page sub-enums with delegated handling.

## Running the application

```rust
// Minimum: State must implement Default
fn main() -> iced::Result {
    iced::run(update, view)
}

// Full builder: theme, subscriptions, window, boot
fn main() -> iced::Result {
    iced::application("My App", update, view)
        .theme(theme)                 // fn(&State) -> Theme
        .subscription(subscription)   // fn(&State) -> Subscription<Message>
        .window_size((800.0, 600.0))
        .run()
}

// Async initialization instead of Default: boot returns (State, Task)
fn boot() -> (State, Task<Message>) { /* ... */ }
// iced::application(boot, update, view)...
```

- `update` may return `()` or `Task<Message>` — both variants are valid;
  `Task` is needed when there are effects.
- `iced::daemon(...)` — applications without a window (menu bars,
  background indicators).

## Task: async and effects

`Task` (called `Command` in 0.12) — the way to order an effect: a future,
focus, clipboard, exit.

```rust
fn update(state: &mut State, message: Message) -> Task<Message> {
    match message {
        Message::Fetch => {
            state.loading = true;
            Task::perform(fetch_data(), |res| match res {
                Ok(items) => Message::Loaded(items),
                Err(e) => Message::Failed(e.to_string()),
            })
        }
        Message::Loaded(items) => {
            state.loading = false;
            state.items = items;
            Task::none()
        }
        _ => Task::none(),
    }
}
```

Tools: `Task::none()`, `Task::perform(fut, map)`,
`Task::batch([t1, t2])` (concurrently), `iced::exit()`,
`text_input::focus(id)`, `iced::clipboard::write(text)`;
`task::Handle` + `abort_on_drop` — cancellation of long operations upon
the next message.

**The executor trap (a frequent killer):** the default executor on native
is a thread-pool, NOT tokio. There is no `tokio` flag in the default
features — it switches `executor::Default` to tokio. If a future inside
`Task::perform` uses reqwest/sqlx/any tokio crate — without
`features = ["tokio"]` you get a "no reactor running" panic. The docs.rs
page `iced::executor` lies here ("A tokio executor") — it is built with
all-features. A project on tokio ⇒ the `tokio` feature is always enabled.

A 0.14 nuance: `Task` execution is synchronized with redraw (#3084) and
`Task::perform` was relaxed to `FnOnce` — do not rely on async timings
between update and drawing.

## Subscription: events in time

`subscription(&State) -> Subscription<Message>` is called by the shell
based on state: describe subscriptions declaratively and turn them on/off
with a condition.

```rust
fn subscription(state: &State) -> Subscription<Message> {
    let mut subs = vec![];
    if state.running {
        subs.push(time::every(Duration::from_secs(1)).map(Message::Tick));
    }
    subs.push(keyboard::on_key_press(|key, mods| match key {
        keyboard::Key::Named(keyboard::key::Named::Space) => Some(Message::Toggle),
        _ => None,
    }));
    Subscription::batch(subs)
}
```

Sources: `time::every`, `keyboard::on_key_press`, `event::listen()` /
`listen_with` (all events), `Subscription::run` — your own stream.
`Subscription::run` is the bridge to the external world: a background task
(daemon, socket, producer) writes into a channel, and the subscription
turns the channel's elements into Messages. This is the canonical way to
hook up non-GUI sources.

## Widgets: quick reference (0.13/0.14)

Layout: `column![]`/`Column`, `row![]`/`Row`, `container()`
(alignment/style of a single child), `scrollable()`, `stack![]`
(Z-ordered layers), `space()`/`Space`, `responsive()` (a closure of the
available size), `pane_grid()` (splittable panes), `grid`/`table` (0.14).

Interactive: `button`, `text_input`, `text_editor` (multiline),
`checkbox`, `toggler`, `radio`, `pick_list`, `combo_box` (a searchable
dropdown, requires `combo_box::State` in the state), `slider`,
`tooltip` (a wrapper), `float` (0.14, on top of the content).

Display: `text`, `rich_text` (spans/links), `markdown` (the
`markdown` feature), `image` (the `image` feature), `svg` (the `svg`
feature), `canvas` (your own 2D drawing), `progress_bar`,
`rule::horizontal/vertical`.

Key methods: `button.on_press(msg)` / `.on_press_maybe(Option<msg>)`
(disable), `text_input.on_input(Fn(String) -> Message)` /
`.on_submit(msg)` / `.password()`, for lists
`pick_list(options, selected, on_select)`.

## Length and layout

| Strategy | Meaning | Usage |
|-----------|-------|---------------|
| `Shrink` | by content (the default for most widgets) | simply omit it |
| `Fill` | take up the available space | `.width(Fill)`, `.height(Fill)` |
| `FillPortion(n)` | Fill with weight n against neighbors | `.width(FillPortion(2))` |
| `Fixed`/a number | an exact size | `.width(300)` |

- `.spacing(n)` — the gaps BETWEEN children; `.padding(n)` — the inner
  padding of the container. Not interchangeable.
- `Space::with_width(Fill)` / `with_height(Fill)` — a spacer to spread
  out or squeeze elements.
- Centering: `container(x).center_x(Fill).center_y(Fill)`.
- Columns align with `.align_x(Center)`, rows with `.align_y(Center)`.
- Different view branches return DIFFERENT widget types — finish every
  branch with `.into()` into `Element<'_, Message>` (note the lifetimes).

## Themes and styling

Built-in themes: `Theme::Light`, `Dark`, `Dracula`, `Nord`, `TokyoNight`,
`GruvboxDark`, `CatppuccinMocha`, `Ferra`, etc. Your own:
`Theme::custom(name, Palette { background, text, primary, success,
danger, warning })`.

Widget styling is a closure (the old `Stylesheet` traits ≤0.12
are gone):

```rust
button("Save")
    .on_press(Message::Save)
    .style(|theme: &Theme, status| {
        let p = theme.extended_palette();
        match status {
            button::Status::Active => button::Style {
                background: Some(p.primary.strong.color.into()),
                text_color: Color::WHITE,
                border: Border::default().rounded(8),
                ..button::Style::default()
            },
            other => button::primary(theme, other), // fall back to a ready-made style
        }
    })
```

- `extended_palette()` — the theme's colors: `background`/`primary`/
  `secondary`/`success`/`danger`, each with `.base`/`.weak`/`.strong`,
  containing `.color` and `.text`. Use the palette, not hardcoded hex —
  otherwise styles do not follow the user's theme (on Linux, light/dark
  auto-detection works, the `linux-theme-detection` feature is in the
  defaults).
- Ready-made styles: `button::primary/secondary/success/danger/text`,
  `container::rounded_box/bordered_box`, `text::primary/secondary/
  success/danger`.
- Hover must differ by background/color, not only by the cursor.

## Patterns

- **Splitting the view**: break large screens into functions
  `fn xxx_view(state) -> Element<'_, Message>`.
- **Navigation**: `enum Screen { #[default] Home, Settings, ... }` in
  State; `view` matches on the screen, `update` delegates to the active
  one.
- **Lists**: `items.iter().map(|i| row_view(i)).collect::<Vec<_>>()` into
  `Column::with_children` + `scrollable`; when shuffling/reordering —
  `keyed_column` with stable keys, otherwise widget state is lost
  (scroll, focus).
- **Forms**: compute validity in the view from state; the submit button —
  `.on_press_maybe(valid.then_some(Message::Submit))`. Disable is
  `on_press_maybe(None)`; do NOT hide the button: the user must see that
  the action exists but is unavailable, and why.
- **Canvas**: `impl canvas::Program<Message>` with `fn draw(&self, state,
  renderer, theme, bounds, cursor) -> Vec<Geometry>`; cache heavy drawing
  in `canvas::Cache`.

## Anti-patterns

- `impl Application`/`Sandbox` (≤0.12) — does not exist in 0.13+.
- Storing widgets in State — they are ephemeral and recreated every frame;
  State holds the data from which the view builds them.
- Mutations outside `update` (in the view, via `Cell`/`RefCell`).
- `&str`/`&'static str` in Message data — only owned `String`.
- A forgotten `.into()` in one of the view branches (different widget
  types).
- `Command` in code targeting 0.13+ — it is `Task`.
- Disabling by hiding the button or with `if` instead of
  `on_press_maybe(None)`.

## Testing

- `update` is a pure function of "state × message": covered by unit tests
  without a GUI (create a State, run messages through, asserts).
- The logic of view helpers (filtering, formatting, validity computation)
  — pure functions, tested directly.
- 0.14 added headless testing and e2e — check against the CHANGELOG of
  your version.
- GUI observability: log decision points (which branch rendered, which
  messages were sent, IPC results) — structural verification instead of
  pixel/screenshot-based.

## Cargo: features and profile

Default 0.14 features: `wgpu`, `tiny-skia`, `crisp`, `web-colors`,
`thread-pool`, `linux-theme-detection`, `x11`, `wayland`.

Commonly added: `tokio` (executor — see the trap above), `image`,
`svg`, `markdown`, `advanced` (the low-level API for custom widgets),
`debug` (the F12 overlay), `sysinfo` (`iced::system::information()` for
logging the environment/adapter).

Profile for development (rendering noticeably faster):

```toml
[profile.dev]
opt-level = 1
[profile.dev.package."*"]
opt-level = 3
```

## Linux: renderers and pitfalls

Two backends, both in the default features: `iced_wgpu` (GPU: Vulkan/Metal/
DX12/GL) and `iced_tiny_skia` (CPU). Runtime selection: env
`ICED_BACKEND=tiny-skia`; with flaky wgpu drivers — the lever
`WGPU_BACKEND=gl`/`vulkan`; `ICED_PRESENT_MODE` — the presentation mode.

- **llvmpipe/lavapipe** — software GL/Vulkan. wgpu auto-selection can land
  on llvmpipe (no GPU / a broken driver, NVIDIA+Wayland gets caught here
  too) — the application "lags" with no visible cause.
  Practice: the `auto` mode checks the adapter and falls back to
  tiny-skia on software rendering; log the decision (the `sysinfo`
  feature).
- There is no full damage tracking — the window may redraw constantly;
  on weak machines this is a CPU/GPU load. In 0.14, reactive rendering
  (#2662) reduces unnecessary redraws.
- Both Wayland and X11 are supported (winit 0.30+), the features are in
  the defaults.

## UI design

Minimum in the body: content does not touch the window edges (padding ≥ 24);
the spacing between groups is always larger than the spacing inside a
group; one primary action per screen, the rest secondary/text; empty and
loading states are mandatory. The full discipline (the spacing scale,
typography, colors, layout patterns, states, anti-patterns):
[references/design-system.md](references/design-system.md).

## Checklist before delivery

- [ ] The iced version is checked against the project's Cargo.toml
      (pin `=X.Y.Z`).
- [ ] Message: `Debug + Clone`, owned data; the match in update is
      exhaustive.
- [ ] view is pure; all mutations are in update; every view branch ends
      with `.into()`.
- [ ] tokio crates in `Task::perform` ⇒ the `tokio` feature on iced.
- [ ] Colors from the theme/palette, not hardcoded; hover is
      distinguishable.
- [ ] Disable via `on_press_maybe(None)`; empty/loading states are
      rendered.
- [ ] Large lists in `scrollable`; reorderable ones in `keyed_column`.
- [ ] Rendering: auto mode/fallback to tiny-skia + adapter logging.
- [ ] update logic covered by unit tests as a pure function.
- [ ] `cargo clippy --all-targets -- -D warnings`, `cargo test`,
      `cargo fmt --check` — clean.
