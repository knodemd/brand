# Press kit

What someone needs to write about Knode, and what we need to announce it.

| | What | In the download |
|---|---|---|
| `knode-press-kit.zip` | The download of [knode.md/press](https://knode.md/press) | |
| `Fact Sheet.md` | What Knode is, who makes it, what is ready | Yes |
| `Descriptions.md` | Descriptions to copy, by length | Yes |
| `Screenshots` | The Mac and iPhone apps, with invented notes | Yes |
| `Social` | Images for launch day, in English and Spanish, SVG and PNG | No |
| `Announcement Drafts` | Drafts of the posts, in English and Spanish. Not published | No |

The logos and the app icons in the download come from `02 Logo` and `07 App Icon`.

## Social images

Three images, `memory`, `access` and `app`, in six sizes each. They carry no version and no date.

| Size | For |
|---|---|
| `wide-1600x900` | X, Bluesky, Mastodon |
| `link-1200x627` | LinkedIn |
| `gallery-1270x760` | The gallery of Product Hunt |
| `square-1080x1080` | Any feed |
| `portrait-1080x1350` | Instagram, Threads |
| `story-1080x1920` | Stories, with room at the top and the bottom for the buttons of the network |
| `thumbnail-240x240` | The thumbnail of Product Hunt |

The screen of the app in the Spanish ones is in English.

## Screenshots

They are pictures of the real apps, with the notes of an invented person. Never use the notes of a
real one.

- **Mac:** drawn by the app itself on 2 January 2027, from the code of knodemd/knode at `d96d1e63`, the
  way its `ScreensTests` draws every screen: over a store in memory, here with these notes in place of
  the examples. They have no window buttons.
- **iPhone:** the simulator of an iPhone 18 Pro, started with the example notes of `DebugLibrary`
  (`-knode-test-library press -knode-demo -knode-welcomed`).

## Change it

```sh
python3 Source/kit.py social      # the images, from SOCIAL in Source/kit.py
python3 Source/kit.py press_kit   # the zip, after changing a text, a screenshot, a logo or an icon
```

Then copy the zip to `public/assets/press/` in [knodemd/web](https://github.com/knodemd/web), which serves it.
If you change `Descriptions.md` or `Fact Sheet.md`, change `src/pages/PressPage.tsx` there too.
