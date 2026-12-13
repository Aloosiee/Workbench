# Interface redesign

Goal from the owner: make Workbench simpler and cleaner, and stop it looking AI-generated.

## What is wrong with the current interface

Based on screenshots of version 0.4.0 (home screen and Compress PDF). Those screenshots were rendered on Linux with Inter. `theme.py` lists Segoe UI Variable first, so Windows probably shows Segoe UI, but nobody has checked the Windows rendering yet. Do that first.

1. The home screen is a four-column grid of about 40 identical rounded white cards, each with a colored dot, a bold title and a one-line description. Grids of rounded cards with icons are among the most cited AI defaults (sources 1 to 3). Every tool has equal weight, so frequently used tools don't stand out.
2. Six category colors (red, blue, purple, teal, amber, pink) mark categories that the sidebar already names. The color adds decoration, not information. Microsoft's Windows 11 guidance says color should give a calm foundation and emphasize significant items only when necessary (source 6).
3. The accent `#2f6fed` (hue about 220°) sits in the blue-purple band where one analysis found 95.4% of AI-generated UI colors, with 0% outside 210° to 270° (source 4).
4. Every surface is the same white panel with a 1 px border and rounded corners, sometimes nested inside another. There is no hierarchy.
5. Tool descriptions mostly repeat the tool name ("Merge PDF: Combine PDFs in the order you set").
6. It looks like a web page inside a desktop app. Qt's Fusion style doesn't match Windows controls. Microsoft notes that apps which follow Windows styles and behaviors don't make users relearn interaction patterns (source 7). PowerToys, the closest comparable app (a collection of utilities), moved its settings to the Windows 11 Settings look for that familiarity (sources 8 and 9).
7. Small uppercase letter-spaced section labels ("SAVE TO", "RECENT") are a common template habit. This one is the author's opinion; there's no source for it.

The underlying cause: the interface was built from common defaults without explicit design decisions. Anthropic describes this as distributional convergence: without direction, a model samples from the most common choices (source 5).

## Directions

- A. Native Windows 11, like PowerToys and the Settings app: Segoe UI Variable, Windows-style controls and spacing, left navigation, plain lists instead of cards, possibly the Mica backdrop. Hard to read as AI-made. Gives up a distinct identity. Applying Mica to a Qt window through the DWM API is untested.
- B. Restrained custom: hierarchy from type and spacing, neutral colors, one accent outside the blue-purple band, denser lists, few borders. More identity, and more risk of getting it wrong.

## Open questions for the owner

Ask these before building, and ask for screenshots.

1. Direction A, B, or clickable mockups of both (home and Compress PDF) first?
2. Does he use a few tools often or many tools occasionally? This decides between a search-first home, a favorites list or the full catalog.
3. Two or three screenshots of desktop apps he finds clean, and one he finds cheap-looking.
4. Light, dark, or follow Windows? Any color to use or avoid?
5. What must stay: the sidebar, Ctrl+K search, tool descriptions?

## Working method

- Make each decision explicitly (type scale, spacing scale, color roles, corner radius, one primary action per screen) and write it down here before coding.
- Check every change on Windows with real screenshots at 100% and 150% scaling, in light and dark.
- Keep all existing behavior and tests passing. The UI tests in `tests/test_compress_page.py` drive the Compress PDF page through its widgets, so update them alongside any layout change.

## Sources

1. dev.to, "Why every AI-built website looks the same: blame Tailwind's indigo-500": https://dev.to/alanwest/why-every-ai-built-website-looks-the-same-blame-tailwinds-indigo-500-3h2p
2. dev.to, "Why every AI-generated template looks the same": https://dev.to/binbreeze/why-every-ai-generated-template-looks-the-same-and-how-im-fighting-it-3lo2
3. UX Collective, "AI design isn't ugly, it's fluent, and that's the problem": https://uxdesign.cc/ai-design-isnt-ugly-it-s-fluent-and-that-s-the-problem-131b2f4eb78c
4. dev.to, "Why AI-generated UIs are all the same color, and the data to prove it": https://dev.to/kenimo49/why-ai-generated-uis-are-all-the-same-color-and-the-data-to-prove-it-12oe
5. Anthropic, "Improving frontend design through Skills": https://claude.com/blog/improving-frontend-design-through-skills
6. Microsoft, Windows 11 design principles: https://learn.microsoft.com/windows/apps/design/signature-experiences/design-principles
7. Microsoft, Windows app development best practices: https://learn.microsoft.com/windows/apps/get-started/best-practices
8. Niels Laute, "Redesigning PowerToys for Windows 11": https://medium.com/@Niels9001/redesigning-powertoys-for-windows-11-6d718eb89f9c
9. Windows Central, "PowerToys prepares for Windows 11 with fresh new look for settings": https://www.windowscentral.com/powertoys-prepares-windows-11-fresh-new-look-settings
10. Microsoft, Mica material: https://learn.microsoft.com/windows/apps/design/style/mica
