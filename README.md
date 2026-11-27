# Memory Forest

**A forest and a study heatmap that grow from your Anki study history.** Every day you learn new
cards plants a tree below your deck list, and the heatmap under it shows the days you studied,
your streak and the reviews ahead. There is nothing to click and nothing to manage: just study,
and watch it grow.

<p align="center"><img src="docs/panel.png" alt="The forest by the lake at golden hour, with its study heatmap under it: days studied in green, a silver streak trophy, a goal flag, and cards coming due in brown"></p>

**[Get it on AnkiWeb](https://ankiweb.net/shared/info/1255432496)** · add-on code `1255432496`

## How the forest grows

<p align="center"><img src="docs/growth.png" width="600" alt="The same forest after a week, a month, four months and four years"><br>
<i>After a week, a month, four months and four years.</i></p>

A tree starts as a seedling and grows as you come to know its day's cards, and the days you
know best keep growing for years, into ancient giants. Forget some of a day's cards and its tree
gets a few yellow leaves, which turn green again once you relearn them. Trees never die. Days
when you only review don't plant a tree, but they keep the ones you have healthy.

So its size is how much you have learned, and its colour is how well you remember it. Point at a
tree to see its day. Take a week off and a pond appears where the missing days would be; keep
studying and animals move in, and after a year of study a little cabin appears at the edge of the woods.

## Animals and the field guide

Each animal comes for a milestone of its own: trees planted, a streak, reviews, cards you know
well, the days you have studied. A few are surprises that turn up when you study in a certain way,
and the cabin changes as the years go by. Click the visitors count under the forest to open the
field guide: every animal you have, how close the next ones are, and a click on any of them hides
it from your forest or shows it again.

## Your study heatmap

Your study days, streaks and upcoming reviews, in your scenery's colours. Hover for details;
click a day to open its cards.

<p align="center"><img src="docs/heatmap_features.png" width="640" alt="Six parts of the heatmap: days selected with Shift-click and their trees lit up in the forest, Streak view with one streak across three years, the days shaded by pace, the day a rabbit came, the flag for the next goal, and an exam's tooltip counting down the days to it"></p>

- **Views**: a rolling timeline, a full year, or your whole streak at once.
- **Select days**: Shift-click or Ctrl/Cmd-click days to light up their trees, then click one to open all their cards.
- **Reviews, time or pace**: shade days by review count, study time or seconds per answer.
- **Per deck**: each deck has its own heatmap and streak.
- **Fair streaks**: days with nothing due don't break your streak; or choose a 5- or 6-day study week.
- **Trophies**: medals for your three longest streaks, and a flag for your next goal.
- **Milestones and important days**: see when each animal joined, and right-click to mark exams and trips.
- **Your look**: its colours and style in the Heatmap tab, and a week that starts on Monday, Sunday, Saturday or your system's setting.

<p align="center"><img src="docs/heatmap_sceneries.png" width="860" alt="The same heatmap in all twelve sceneries, two to a row, each beside its scenery's picture: green squares by the lake, round lantern tiles, blue contours in Aurora night, blue brushstrokes in Starry night, mosaic tiles in Savanna sundown and 1960s psychedelia, scanlines in Synthwave, bubbles in Coral reef and more; the Plus ones are tagged PLUS"></p>

## Pick your scenery

<p align="center"><img src="docs/grid/sceneries.gif" alt="The free sceneries, animated, going together through dawn, day, golden hour, dusk and night: Golden hour by the lake, Misty mountain valley, Aurora night, Lanterns at night, Rainy bamboo grove, Synthwave and Starry night"></p>

### Early access in Memory Forest Plus

<p align="center"><img src="docs/grid/plus.gif" alt="The Memory Forest Plus sceneries, animated, going together through dawn, day, golden hour, dusk and night: Cherry blossom, Chalkboard, Savanna sundown, Coral reef and 1960s psychedelia"></p>

These arrive in Memory Forest Plus first, and come to this version later on.
[Join on Patreon](https://www.patreon.com/BarakLevy) to get them now.

## How you study

Good days leave something behind for you to find. Whether bad habits leave a mark too is up to
you: pick a **Nature** on the Forest tab of the settings.

<p align="center"><img src="docs/grid/nature.gif" alt="The three Natures, animated: a calm forest with a pond where days were missed, a forest on fire, and an asteroid on its way down"></p>

- **Peaceful** (the default): only the good things. Days away cost you nothing.
- **Wild**: bad habits leave marks until you fix them. Miss two days in a row and smoke rises as a
  warning; miss a third and a fire spreads while you stay away. A weekend off is fine. Seven days
  of study put it out.
- **Merciless**: a single day without reviews brings down an asteroid on the whole forest, and a
  new one grows from there. Bad habits leave their marks too.

Switch back at any time and your forest is just as it was.

## Layout

<p align="center"><img src="docs/layout.png" width="600" alt="A Japanese deck list with a chalkboard forest beside it on the right, and the study heatmap across the full width below"></p>

Choose where the forest and the heatmap sit on the Forest tab of the settings.

## On your phone

<p align="center"><img src="docs/phone.gif" width="480" alt="The forest filling a phone screen, turned sideways, animated"></p>

Turn on "Show my forest on my phone" on the Forest tab. After your next sync, a Memory Forest deck
in AnkiDroid shows your forest and heatmap. Your computer draws this copy, so it updates whenever
Anki syncs there.

## Compatibility and privacy

- Anki 2.1.45 or later, on a computer (Windows, macOS, Linux). AnkiDroid can show a copy
  of your forest that your computer sends it (see On your phone).
- Using [Onigiri](https://ankiweb.net/shared/info/1011095603)? It hides the forest until you add
  it to its grid: [here's how](docs/onigiri/README.md).
- Everything is computed on your computer from your own review history. The only thing that
  leaves it is your city's name, and only if you turn on the real weather: it is sent to
  [Photon](https://photon.komoot.io) (OpenStreetMap, free, no account) to find the place, and its
  coordinates to [MET Norway](https://api.met.no) (free, no account) for the forecast. The copy of
  your forest for your phone goes through your own AnkiWeb sync, like any card.

## Languages

Memory Forest follows your Anki's language, or the one you pick on the About tab: German, Spanish,
French, Brazilian Portuguese, Japanese, Chinese (Simplified), Arabic and Hebrew, right to left where
the language reads so. The
translations were made with AI and no native speaker has read them yet, so they're probably bad
in places: if something reads wrong in your language, please [tell me](TRANSLATING.md).

## Support and feedback

If you enjoy Memory Forest, please [give it a thumbs up on AnkiWeb](https://ankiweb.net/shared/review/1255432496)
and share it with friends who study with Anki. Want each new scenery first?
[Join on Patreon](https://www.patreon.com/BarakLevy) for Memory Forest Plus.

Found a bug or have an idea? [Open an issue](https://github.com/baraklevy20/memory-forest/issues).

## License and development

[MIT](LICENSE). Developing it yourself? See [DEVELOPMENT.md](DEVELOPMENT.md).
