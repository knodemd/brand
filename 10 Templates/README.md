# Templates

Editable SVG sources (open in Figma, Affinity or Illustrator) and finished PNGs.
Headlines are outlined Knode Block / Knode Line so they render anywhere; body copy is live
Geist / Geist Mono text, so install the fonts from `04 Typography` before editing.

| Folder | Template | Size |
|---|---|---|
| `Posts & Stories` | post, post-stat | 1080 × 1080 |
| `Posts & Stories` | story | 1080 × 1920 |
| `Presentation` | slide-cover, slide-content, slide-end | 1920 × 1080 |
| `Stationery` | business-card front and back (print PDFs, no bleed) | 85 × 55 mm |
| `App Store` | iphone, five screenshots | 1320 × 2868 |
| `App Store` | iphone-duo-outer and iphone-duo-inner, five each | 1398 × 2034, 2007 × 2853 |
| `App Store` | ipad, five screenshots | 2064 × 2752 |

## App Store screenshots

App Store Connect scales the iPhone ones for every smaller iPhone, and the iPad ones for every
smaller iPad. From April 2027 an app built with the iOS 27.1 SDK or later needs those of iPhone Duo too.

1. Capture each screen in a simulator of that device (Command-S), upright, in English and with
   made-up notes. Save it as `<device>/<name>.png`, such as `iphone/2-write.png`.
2. Run `KNODE_SCREENS=<folder> python3 Source/kit.py app_store`. The images to upload are in `store`
   inside that folder, without transparency, as App Store Connect asks.

The captions are in `SHOTS`, in `Source/kit.py`. Say only what the app in the store does.

Banners are in `../09 Banners`.

To change a headline, set it in Knode Block in your design tool or regenerate with `Source/kit.py`.
