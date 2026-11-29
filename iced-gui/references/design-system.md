# iced UI design discipline

A model without explicit design constraints reliably produces a cramped,
flat interface: identical spacing everywhere, no hierarchy, crooked buttons.
The rules below are the minimum "looks finished" bar. This is a discipline
of values, not tastes: the scales are fixed by constants, arbitrary pixels
are a review finding.

## Spacing scale

All spacing comes from the scale, no arbitrary values:

```rust
mod spacing {
    pub const XXS: u16 = 2;   // icon ↔ label in a compact element
    pub const XS: u16 = 4;    // inner gaps of checkbox/radio
    pub const SM: u16 = 8;    // related elements: a label and its field
    pub const MD: u16 = 12;   // siblings within a group: list items, form fields
    pub const BASE: u16 = 16; // standard padding, distance between groups
    pub const LG: u16 = 24;   // between view sections
    pub const XL: u16 = 32;   // large dividers, panel padding
    pub const XXL: u16 = 48;  // page margins
}
```

Minimums not to go below:

- window/page padding ≥ 32 (24 in extreme cases); content never touches
  the window edges;
- between sections ≥ 24; inside a group 8–12;
- buttons ≥ 12 vertical / 24 horizontal;
- between form fields ≥ 12; cards/panels — padding 24–32.

## Proximity rule

The gap BETWEEN groups is always larger than the gap WITHIN a group — that
is how a person reads the grouping. Card items at 8 means the cards
themselves at least at 16. The same spacing everywhere destroys hierarchy:
vary it deliberately.

## Typography

| Role | Size | Use |
|------|--------|------------|
| Display | 36–48 | counters, splash screen |
| H1 | 28–32 | screen title |
| H2 | 22–24 | section |
| H3 | 18–20 | card title |
| Body | 14–16 | main text (iced default ≈ 16) |
| Caption | 12–13 | secondary: timestamps, hints |
| Micro | 10–11 | badges, statuses |

```rust
mod font_size {
    pub const H1: f32 = 28.0;
    pub const H2: f32 = 22.0;
    pub const H3: f32 = 18.0;
    pub const BODY: f32 = 15.0;
    pub const CAPTION: f32 = 12.0;
}
```

- ≤ 3–4 sizes per screen. Hierarchy = size + weight + color, not size
  alone.
- Headings — full opacity; captions — muted color (`text::secondary`),
  secondary ~60–70%, muted ~40%.

## Colors

- The source is the theme palette (`theme.extended_palette()`), not hard-coded
  values: the style must follow the user's theme. Raw constants — only for
  what the palette lacks (a brand accent), and in a single semantic module
  (`colors::ACCENT`, not `red`/`blue`).
- Do not use pure `#000`/`#FFF` — the contrast is too harsh.
- One accent + semantics (`success`/`danger`/`warning`) + neutrals.
  A "rainbow" of five colors is an anti-pattern.
- Interactive elements must differ from static text by color, background or
  border; hover — a visible background/color change.

## The five questions of a screen

Every view must answer them without prompting:

1. What is this screen? — an explicit heading (H1/H2).
2. What sections are here? — grouping by spacing/containers/rules.
3. What is interactive? — buttons and fields look different from text.
4. What to do first? — one primary action, accent-colored and prominent.
5. What is secondary? — caption size and muted color.

## Layout patterns

Sidebar + content:

```rust
row![
    container(column![ /* navigation */ ].spacing(spacing::SM))
        .width(240).height(Fill).padding(spacing::LG),
    rule::vertical(1),
    container(scrollable(column![ /* content */ ].spacing(spacing::LG)))
        .width(Fill).padding(spacing::XL),
]
```

A card — a container with a weak background, rounded corners and a border:

```rust
fn card_style(theme: &Theme) -> container::Style {
    let p = theme.extended_palette();
    container::Style {
        background: Some(p.background.weak.color.into()),
        border: Border::default().rounded(12).width(1)
            .color(p.background.strong.color),
        ..container::Style::default()
    }
}
```

Corner radii: buttons 6–8, cards 8–12, modals 12–16, fields 4–8.

A field with a label — a factory, not copy-paste:

```rust
fn labeled_field<'a>(
    label: &str,
    field: impl Into<Element<'a, Message>>,
) -> Element<'a, Message> {
    column![
        text(label).size(font_size::CAPTION).style(text::secondary),
        field.into(),
    ].spacing(spacing::XS).into()
}
```

Forms: `max_width(400)` + `center_x(Fill)` — a narrow column in the center,
not stretched across the whole window.

## Button hierarchy

At most ONE primary button per screen (`button::primary`) — the main action.
The rest: `button::secondary` (an alternative), `button::danger`
(destructive), `button::text` (minimal emphasis). A button's horizontal
padding ≥ 2× its vertical (10/20, 12/28) — otherwise it turns out "square".

## States

- **Disabled**: `on_press_maybe(None)` — the element is visible but dimmed.
  Never hide it: the user must see that the action exists.
- **Empty**: an empty list is not an empty area but a hint ("nothing here
  yet → what to click") in the center of the zone, in caption color.
- **Loading**: explicit indication while async work runs (text/`progress_bar`),
  ideally one that blocks a repeated submit.

## Design anti-patterns

- no padding on the outer container (content against the window edge);
- the same spacing everywhere — no grouping;
- ≥ 2 primary buttons on a screen;
- small text in a huge button (or vice versa) — proportions;
- walls of text without headings/spacing/size differences;
- cramped input fields: both inner padding and spacing between them are needed;
- invisible clickable elements (no color/background/border);
- misaligned: in a column one left edge, in a row one vertical center.
