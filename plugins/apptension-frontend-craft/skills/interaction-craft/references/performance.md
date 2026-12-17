# Motion performance on phones

Rules learned fixing landing-page motion that looked smooth on a laptop and stuttered on a tester's phone. Each rule
carries the number a past project measured and how to check it. Measure a production build (`build` + `preview`, or
the deployed site), never the dev server: it serves unbundled modules and the framework's development build.

The rules a stylesheet's text shows belong in a static test that runs with the project's unit tests, no browser
needed: no `forwards` or `both` fill, no `linear(` or `steps(` easing, no transition on `width`, `height`, `top`,
`left` or `margin`, `html, body { overflow-x: clip }`, and a reduced-motion query that sets `animation: none` on
`*, *::before, *::after`. A declaration that breaks a rule on purpose carries
`/* motion-ok: <reason> */` on its own line, and the test fails a `motion-ok` with no reason.

## What to animate

- **Move SVG parts with `transform` only after a trace shows they stay off the paint path.** On a past project a CSS
  `transform` on SVG `<g>` groups of text got no GPU layer in Chrome, so it laid out and repainted the whole drawing
  every frame: 474 Paints in 4 s at 375px before, 0 after the moving parts became small HTML boxes. A browser may
  composite a simpler SVG; keep the vector artwork as it is when the trace shows Paint and Layout a few times at the
  animation's start, and move the moving part into an HTML box when they appear once a frame. Check: Chrome
  Performance at 375px, CPU 6x slower.
- **A large text box wider than the screen enters with `opacity` alone, unless a trace shows its `transform` stays
  cheap.** Eighteen rings of text, each in its own box, rastered 1084-1205 ms on a phone with `opacity` +
  `scale(1.16)`, 1241-1306 ms with `rotate` or `translateY`, and 17 ms with `opacity` alone (4191-4759 ms against
  52-67 ms at 1440px). A thin line or border may still move: rules drawn in by `scaleX` cost under 20 ms. Check:
  Raster time in a Chrome trace over the entry, with the transform and with `opacity` alone.
- **Uncover with a reveal box, not a clip or a mask.** An SVG `mask` that wrote eight rings of text in painted the
  drawing 233 times in one entry at 375px, CPU 6x slower, with a Layout every frame. With a reveal box each box
  painted 3 times in all and nothing painted per frame. `clip-path` and `stroke-dashoffset` repaint every frame in
  Safari and Firefox too (table below). The reveal box: an outer `div` with `overflow: hidden` slides or turns over
  the content, and an inner `div` moves back by the same amount so the content stands still. Both move by
  `transform`, so nothing repaints. When a clip is the only fit, see
  [When `clip-path` is acceptable](#when-clip-path-is-acceptable).
- **A length that grows animates `transform`, never `width`.** A progress bar grown by a `width` transition lays out
  the page every frame; make the fill full width and slide it in with `translateX`, or `scaleX` with
  `transform-origin: left`. Check: `grep -nE 'transition(-property)?:[^;]*\b(width|height|top|left|margin)\b'` over the styles.

### When `clip-path` is acceptable

Browser support, checked 2026-11:

| Browser | `clip-path` animation | Source |
|---|---|---|
| Chrome | Off the main thread from 152 (runtime flag `CompositeClipPathAnimation` on by default), for basic shapes or `none` on `border-box` only; `url()` and `shape()` with arcs fall back. The clip is still painted every frame, on the compositor thread. | Blink `runtime_enabled_features.json5`, `clip_path_paint_definition.cc` |
| Safari | Main thread, repaints every frame. Even 27.3 beta accelerates only `transform`, `opacity`, `filter`, `backdrop-filter` and `offset` | WebKit bug 185816, open; Safari 27.3 beta release notes |
| Firefox | Main thread, repaints every frame | Mozilla bug 1619465, open |

No browser documents `mask` or `stroke-dashoffset` animations as composited.

So a `clip-path` animation is acceptable on a small area, or on a desktop-only surface, or where only Chrome 152+
matters, and only with a trace at 375px, CPU 6x, showing it does not paint the main thread every frame. Anywhere a
phone sees it over text, use the reveal box.

## Timing and easing

- **Easings are `cubic-bezier()` or the keywords, never `linear(...)` or `steps(...)`, for anything a phone shows.**
  Safari before 27.3 runs an animation with those easings on the main thread, so it stops whenever the page is busy
  (WebKit bug 312407): a turning circle moved about 3 times a second on an iPhone while the page loaded. Safari 27.3
  beta accelerates them; keep `cubic-bezier()` until the phones you target run 27.3 or later. To split one
  curve over two keyframes, cut it with de Casteljau into two exact `cubic-bezier()` halves.
- **Nothing turns forever on a phone.** An endless animation works for as long as the page is open: a composited
  `transform` or `opacity` loop keeps the GPU compositing every frame, which costs battery and heat, and a loop that
  paints (a mask, a clip, an SVG group) repaints every frame on top. Below the desktop breakpoint let it end in its
  rest state.
- **Text that animates in waits for its fonts**: `document.fonts.ready`, 2 s at most. A font landing mid-animation
  lays out and repaints every line once more.
- **A moving light or mark eases into its rest state in the direction it was going.** A highlight that goes out does
  so over a few hundred ms; a unit test can check it never drops more than 5% in one 16 ms frame.

## GPU layers after the entry

- **Fill `backwards` with only a `from` keyframe; never `forwards` or `both`.** A `forwards` or `both` fill keeps the
  animation active after it ends, and Chrome keeps its composited layer for the page's life: 13 big layers,
  28.5 megapixels, at 1440px and 8 at 375px, against 1 and 0 with `backwards`. With `backwards` and only `from`, the
  box ends at its own style, so nothing changes on screen. Check: in a Chrome trace or the Layers panel 6.5 s after
  load, no layer over 500x500 whose reason is "an active accelerated opacity animation";
  `grep -nE 'animation(-fill-mode)?:[^;]*\b(forwards|both)\b'` on big boxes.
- **Boxes that enter one after another drop their layers together**, once the whole entry has ended. Each layer
  dropped makes Chrome raster what it held again: rings dropping theirs one by one gave frames of 50-340 ms over
  1.5 s at 2056px Retina; dropped together while nothing moved, one frame of 42 ms. A second animation holds each box
  at its end state until one shared moment:

  ```css
  .ring {
    animation:
      ring-hold calc(4.2s - var(--k)) var(--k) linear backwards,
      fade-in 1.1s var(--k) ease backwards;
  }
  @keyframes ring-hold { from, to { opacity: 1; } }
  ```

  The animation listed last wins while it runs. The `linear` keyword is not the `linear(...)` function, and `ring-hold`
  holds one value, so nothing moves.
- **After the entry, drop every animation.** Two drawings swapped by `display` at a breakpoint replay their entry
  each time the screen crosses it (a desktop window made narrow, a large phone turned to landscape): 2-4 s of a half
  drawn scene. Set a `played` class once the entry has ended, at or after the moment the layers drop, and remove the
  animations with CSS. Check: load at desktop width, wait for the entry, narrow the window past the breakpoint;
  nothing comes in again.

## Resizing

- **A large text drawing hides while the window resizes.** Every new size laid out and rastered 18 rings of text
  again: frames of 100-370 ms while dragging a window, 400 ms Layout and 1182 ms Raster over 40 resize steps, against
  5 ms and 11 ms with the drawing hidden. `will-change`, px sizes and `contain` did not help.
  - Hide it from the `resize` event until 200 ms after the last change.
  - Set the class on the element inside the event handler; a class from framework state lands one frame late, and
    that frame took 117-133 ms.
  - Count a height-only change only under `(pointer: fine)`: iOS Safari fires `resize` with a new height as its bars
    show and hide on scroll, which would blink the drawing.
  - Start listening after the entry, so a scrollbar appearing mid-entry never touches it.

  Check: a Chrome trace while resizing in 40 steps (CDP `Emulation.setDeviceMetricsOverride`); no frame over 50 ms.

## Canvas and WebGL

- **A canvas draws only until a deadline.** Run `requestAnimationFrame` through the entry, then only after an input
  pushes the deadline (a pointer move on a desktop); a canvas redrawn every frame costs battery and heat for the
  page's life. A sky that kept a slow twinkle on purpose at 12 frames a second made 120 `requestAnimationFrame`
  callbacks and about 0.35 s of GPU work in 10 s idle (375px, CPU 6x), against 600 and about 1.1 s when it drew every
  frame. Check: 10 s idle in Chrome Performance after the entry, pointer still; no `requestAnimationFrame` callbacks
  and no GPU tasks from the canvas, or no more than the rate a motion kept on purpose names in the code.
- **Wake on events, never read the page every frame.** A `MutationObserver` on the root's `class`, `style` and
  `data-theme` and a `ResizeObserver` on the canvas call `wake(ms)`; `getComputedStyle` runs only on the frames that
  follow.
- **Compare the deadline with `performance.now()`**, not the timestamp the frame callback gets. In Chrome a frame's
  time can stand before the `wake` that asked for it, so the loop asked for one frame too many each time and drew
  20 frames a second instead of 12.
- **A loop the root's observer wakes writes a class only when it changes.** `classList.remove` and `toggle` write the
  attribute even when nothing changes, the observer sees the write, and the loop never stops.
- **A motion kept for the look runs at a lower rate through a `setTimeout` that asks for one frame.** Skipping frames
  inside `requestAnimationFrame` still wakes the page 60 times a second.
- Cap `devicePixelRatio` at 2.
- Under reduced motion draw one still frame.
- Without WebGL the canvas stays hidden and a CSS drawing under it shows, so the page looks right either way. Check:
  `HTMLCanvasElement.prototype.getContext = () => null` before the app loads.

## Page width

- **Decoration never widens the page.** A full-bleed pseudo-element held at `scale(2.8)` widened a 390px phone page
  to 1195px. All three fixes:
  - `html, body { overflow-x: clip; }` on both. `body` alone hands its overflow to the viewport; `html` alone still
    left the page 439px wide.
  - A decoration that grows fills `backwards`, so it does not stay scaled.
  - Size it in `vw` or `%` of its box, never a fixed px size larger than a phone.

  Check at 320, 375 and 390px, mid-entry and after it: `document.documentElement.scrollWidth === innerWidth`.

## Reduced motion

A reset that sets only `transition-duration` on `*` misses keyframe animations and `::before`/`::after`:

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; }
}
```

This shows the end state only where every animation fills `backwards` with only a `from` keyframe. Transitions keep
their opacity and colour cross-fades, so state stays legible; a transition that moves or resizes something
drops that property in the same query. A canvas reads `matchMedia('(prefers-reduced-motion: reduce)')` itself. Check: DevTools
Rendering, "Emulate CSS prefers-reduced-motion: reduce"; the end state shows at once, and at any moment
every running animation is an opacity or colour cross-fade:

```js
document.getAnimations().every(a => a instanceof CSSTransition &&
  /^(opacity|color|background-color|border-color|outline-color|fill|stroke)$/.test(a.transitionProperty))
```

## Checks that mislead

- **Headless Chrome looks smooth where a real iPhone lags**, because shipping Safari runs some animations on the main
  thread. Check phone motion in the iOS Simulator with the main thread kept busy (a loop in the console): an
  animation that stops while the thread is busy runs on the main thread. Playwright's WebKit accelerates more than
  shipping Safari and cannot show this.
- **A hidden browser pane throttles `requestAnimationFrame`** to 2-3 frames a second; time frames only in a tab shown
  on screen.
- **Dev server numbers mean nothing**; measure a production build.
- **A pinch-zoomed screenshot looks like a broken phone layout.** Before chasing a layout report, check
  `visualViewport.scale` is 1 and `scrollWidth === innerWidth` at the reported width.

## Before the pull request

For a change that moves something on a user-facing page:

1. Trace the entry at 1440px and at 375px with CPU 6x slower, before and after; put Paint, Raster and big-layer counts
   in the pull request.
2. Resize from 1440px to 375px and back across each breakpoint: no replay, no frame over 50 ms.
3. `scrollWidth === innerWidth` at 320, 375 and 390px.
4. Reduced motion shows the end state at once.
5. iOS Simulator for anything with an easing, a clip or a canvas.
