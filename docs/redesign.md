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

## Owner's answers (2026-12-13)

1. Direction: clickable mockups of both A and B first (home and Compress PDF), then pick one.
2. Uses a few tools often. Home leads with pinned and recent tools; the full catalog comes second.
3. Screenshots of apps he finds clean or cheap-looking: not yet provided.
4. Theme: follow Windows, with a manual light/dark override. The existing Theme: System/Light/Dark setting covers this.
5. Must stay: the category sidebar. Ctrl+K search and tool descriptions were not marked as required.

Windows rendering of 0.4.0 checked at 100%: Qt picks Segoe UI Variable, and the layout matches the problems listed above.

Mockups: https://claude.ai/artifact/XkYD7xhVwWns8asYTw1ddL

After seeing the mockups: leaning towards A, but not all the way. He likes A's side panel and wants Pinned and Recent sections. Mockup C puts Pinned and Recent in the side panel above the categories and makes home the full tool list with a pin button on each tool.

Decision (2026-12-13): build C.

## Design decisions for C

- Structure: a left side panel with search, Home, Pinned, Recent (tools used lately that aren't pinned) and Tools (the six categories), plus Updates and Theme at the bottom. Home lists every tool by category as plain rows, three columns, with a pin button that shows on hover and stays visible when pinned. The tool description becomes the row's tooltip.
- Tool pages: a breadcrumb title ("PDF › Compress PDF"; the category part opens that category), then a single column of settings cards, max 1000 px wide. The one primary button sits bottom right. Files can be dropped anywhere on the page.
- Type, from the Windows 11 ramp: caption 12 px, body 14 px, body strong 14 px semibold, subtitle 20 px semibold, title 28 px semibold. Segoe UI Variable Text for body, Display for titles. Section headings use sentence case, not uppercase.
- Spacing on a 4 px grid: 4 px between cards in a group, 24 to 32 px between groups, 16 px padding inside a card, content padded 32 px top and 48 px at the sides.
- Corners: 4 px on controls and cards, 8 px on the top-left corner of the content area.
- Color roles: window/panel background, a slightly lighter content layer, white cards with a 1 px stroke, text and secondary text, and one accent. The accent is the Windows default blue (#005fb8 light, #60cdff dark), used only for the primary button, the selected-item indicator, focus, sliders and checkboxes. No category colors.
- Icons: 16 px line icons, in the text color, for the side panel and home rows only.
- Theme: System, Light or Dark, as before.

## Progress

First pass, built and checked on Windows (light and dark at 100%, light at 150%):

- New theme in `workbench/ui/theme.py`, line icons in `workbench/ui/icons.py`.
- Window: side panel with search, Home, Pinned, Recent and Tools; home lists all tools with pin buttons. Pins are stored in the `pinned` setting.
- Tool pages: breadcrumb header; files can be dropped anywhere on the page. Generic tools (`ToolPage`) and Compress PDF use the card column.
- Compress PDF: the Target size / Advanced tabs are replaced by a Target size card and an "Image settings" card that expands. The preset picks the mode: "From target size" uses the target, any other preset or a hand edit uses the image settings. While on "From target size", the image settings follow the target.

Second pass: the custom pages.

- Updates, Color, EXIF viewer, password, hash: the card column. Updates' status line is the version card's subtitle.
- QR: settings cards on the left, the preview in its own card on the right, so the code stays visible while editing.
- Redact: an options card above the two text panes, which keep the full width.
- Organize PDF: a command bar of flat buttons with icons, and the thumbnails in a card. It stays a full-width workspace.
- Single-file lists offer "Choose another" instead of "Add files" and "Clear".

Third pass: preview panes. The owner asked for a preview on every page that needs one and chose a live result (the file with the current settings applied), placed right of the settings, for the PDF, image and media tools.

- `workbench/engines/preview.py` renders a result for each generic tool and returns PNG bytes, captions and notes. It reuses the engines' own helpers (`stamp_watermark`, `stamp_number`, `split_groups`, `reorder_sequence`, `add_image_page`), so the preview can't drift from what the job does. Image tools run the real engine on the one selected file in a temporary folder and report the real size and file size. Media previews are ffmpeg frames and `showwavespic` waveforms.
- `workbench/ui/preview_pane.py` debounces changes by 250 ms, renders on a thread and drops stale results. A single page or image fills the pane; page lists, frames and waveforms are tiles. Paged results get page arrows and a file picker when several files are added.
- `ToolFrame.cards(side=...)` puts the pane right of a 520 px settings column. Below 860 px of page width it moves into the column under the file list.
- Office to PDF has no preview. Compress PDF keeps its size estimate instead of a picture.
- Checked: light and dark at 100%, dark at 150%, and a 960 px window.

Released as 0.5.0.

Alignment fixes after 0.5.1:

- The settings column next to a preview pane can no longer be squeezed below its content's width. It used to clip the file-list buttons, the Save to box and the primary button at the default window size.
- The stylesheet no longer sets `min-width: 0` on flat buttons or `min-height` on multi-line text boxes. Those values overrode the sizes set in code and let layouts crush the widgets.
- The Updates and Theme entries line up with the nav items above them. Table headers are left-aligned over their columns.
- QR uses the shared side-pane layout, so its preview moves under the Content card in narrow windows. Organize PDF's command bar shows only icons when the labels don't fit. The Hash algorithm checkboxes wrap.
- `test_every_tool_fits_without_clipping` opens every tool at 900 and 1180 px and fails if any layout or scroll area is narrower than its content. `tests/conftest.py` points offscreen Qt at the Windows fonts so these measurements match the real app.

Still to do:

- Possibly follow the Windows accent color instead of the fixed default blue, and try Mica.
- Compress PDF could show one page at the chosen image settings.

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
