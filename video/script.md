# Vastu Checker: 5-minute demo video script

| | |
|---|---|
| **Length** | 4:48 (11 scenes, about 650 words of voice-over) |
| **Format** | 1920 × 1080, 30 fps, MP4 (H.264 video, AAC audio) |
| **App shown** | The real app, version 2.2.0, in full screen. Every score below was produced by the app itself. |
| **Voice** | Kokoro-82M v1.0 (open source, Apache-2.0), male voice `am_michael` (calm American English) |
| **Main example** | Sample house **5. Compact 1BHK studio** (9 × 9 m, score 82.4 Excellent) |

**How to change it:** edit any voice-over line below, then re-render the video (see
[README.md](README.md)). Scene timings adjust themselves to the length of the narration, so lines
can be shortened or lengthened freely.

---

## Scene 1: Title and launch · 0:00–0:25

**On screen**
- Title card (3 s): *Vastu Checker: a simple Python app that scores a house map*, with the
  subtitle *Pure Python · No AI · Open source*.
- A terminal types `vastu app`. The app window opens.
- **F11** key badge: the window goes full screen.

**Voice-over**
> This is Vastu Checker: a small Python program that reads the map of a house, scores it out
> of one hundred using Vastu Shastra rules, and suggests simple ways to improve it. There's no
> AI here, just geometry and clear rules. We start it with one command, vastu app, and press
> F11 for full screen.

---

## Scene 2: Meet the Compact 1BHK studio · 0:25–1:03

**On screen**
- Open the **Sample houses** list and choose **5. Compact 1BHK studio**.
- The cursor glides to each room as it is named: Living Room → Balcony → Bedroom → Passage →
  Toilet → Dining → Kitchen, then the compass letters (N, E, S, W) and the brown door square
  on the top wall.

**Voice-over**
> Let's open one of the seven sample houses: the Compact one B H K studio. It's a small flat,
> nine metres by nine. The letters around the plan show that north points up. Across the top is
> the living room, with a balcony in the north-east corner. The bedroom runs down the west side,
> and a small passage sits right in the centre. On the east side is the toilet, the dining area
> is at the bottom, and the kitchen is in the south-east corner. The brown square on the top
> wall is the main door.

---

## Scene 3: Analyse · 1:03–1:34

**On screen**
- Click **ANALYSE** (**F5** badge).
- The rooms take their colours, the purple dashed 3 × 3 grid appears with its labels
  (NW, N, NE, W, C, E, SW, S, SE), and the banner turns green:
  **82.4 / 100 · Excellent (up to 86.6 with the swaps below)**.

**Voice-over**
> Now we click Analyse, or press F5. A three-by-three grid appears over the house. It's the
> simplest form of the Vastu Purusha mandala: eight boxes for the eight directions, and the
> centre, called the Brahmasthan. Each room earns up to ten points for the box it sits in,
> important rooms count more, and the house gets a score out of one hundred. This studio
> scores 82.4. Excellent.

---

## Scene 4: Reading the results · 1:34–2:11

**On screen**
- The cursor points at Kitchen (green, 10/10), Balcony (green, 10/10), Toilet (red, 3/10)
  and Dining (yellow, 5/10).
- Scroll down the right-hand panel. The video zooms in so the report card is readable:
  *STEP 6a* points bars, *STEP 6b* sun check, and the *STEP 9* shading tips for the
  living room and bedroom.

**Voice-over**
> Green means a good spot, yellow is okay, and red is a problem. The kitchen is in the
> south-east, Agni's fire corner, so it gets a full ten, and the balcony keeps the north-east
> open. The weak spot is the toilet: it's in the east, worth only three out of ten. The whole
> panel scrolls, and the report card explains every step. There's even a sun check: a west wall
> gets the hot afternoon sun, about sixty-five degrees on a Delhi summer day, so the living room
> and the bedroom get a shading tip.

---

## Scene 5: The swap game, by hand · 2:11–2:42

**On screen**
- Highlight report line *STEP 8: Swap 'Toilet' <-> 'Dining' -> score becomes 86.6*.
- **Tab** badge: the mode bar turns purple (*SELECT mode*).
- Click the Toilet (thick purple outline), drag it onto Dining (dashed outline follows), and drop.
  Green message: *Swapped 'Toilet' and 'Dining'.*
- **F5**: the banner shows **86.6 / 100**. The toilet is now yellow (5/10) and dining green (7/10).
- **Ctrl+Z** badge: back to the original layout.

**Voice-over**
> The program also plays a swap game: it tries exchanging rooms and keeps any swap that raises
> the score. Here it suggests swapping the toilet and the dining area, so let's do it by hand.
> Tab switches to select mode. I pick up the toilet and drop it on the dining area, and the two
> rooms swap places. Analyse again: 86.6. Every change can be undone with Control Z.

---

## Scene 6: Collision detection · 2:42–3:11

**On screen**
- Drag the Kitchen onto the Bedroom. It snaps back with a red message: *Cannot move 'Kitchen'
  there: 'Kitchen' and 'Bedroom' do not fit in each other's place.*
- Select the Living Room and press **R**. Red message: *Cannot do that: 'Living Room' would
  overlap 'Bedroom'.*
- Select the Balcony and press **Delete**. Green message: *Deleted 'Balcony'.*

**Voice-over**
> Two rooms can never overlap. If I drag the kitchen onto the much bigger bedroom, they can't
> fit in each other's place, so the kitchen snaps back and a red message explains why. The same
> check guards every edit: R rotates a room, the arrow keys nudge it, and Delete removes it.
> Rotating the living room would hit the bedroom, so that's refused. Deleting the balcony works.

---

## Scene 7: Add a room by size · 3:11–3:38

**On screen**
- In **Add a room by size**, type Width 4 and Depth 4 and click **Add room**. Red message:
  *No free space for a 4.0 x 4.0 m room. Make it smaller, or move / delete a room first.*
- Change both to 2: the red message disappears.
- Set Room type to **pooja**, Room name to **Pooja**, and click **Add room**. The room
  appears in the north-east corner.
- **F5**: the Pooja room is green, 10/10.

**Voice-over**
> Rooms can also be added just by typing a size. A four-by-four room doesn't fit anywhere, so a
> red message appears and stays until I change the numbers. Two by two, room type pooja, and Add
> room. The program finds the free space by itself: the north-east, the holiest corner in Vastu.
> Analyse, and the new pooja room scores a perfect ten.

---

## Scene 8: Direction matters · 3:38–3:56

**On screen**
- **Ctrl+Z** twice: the balcony is back.
- Change **North points** to **right**. The compass letters turn around the plan.
- **F5**: the banner turns amber, **44.5 / 100 · Needs work**, and the kitchen turns red
  (now in the north-east).
- Set North back to **up**.

**Voice-over**
> Direction is everything in Vastu. If this same flat faced another way, with north to the
> right, the kitchen would land in the north-east. One turn of the compass, and the score drops
> from 82.4 to 44.5.

---

## Scene 9: Draw your own house · 3:56–4:16

**On screen**
- Click **New house** (9 × 9 m).
- **Tab**: blue *EDIT mode* bar. Choose Room type **kitchen** and drag a 3 × 3 m room in the
  bottom-right corner. Message: *Added 'Kitchen 1'*.
- Choose **Place main door** and click the right-hand (east) wall.
- **F5**: the kitchen is green, 10/10.

**Voice-over**
> You can also draw your own house. In edit mode, choose a room type and drag on the plan:
> here's a kitchen in the south-east corner. Place the main door on a wall, analyse, and the
> kitchen scores ten out of ten. Houses can be saved and opened as small files.

---

## Scene 10: The full range, and the terminal · 4:16–4:35

**On screen**
- Sample **1. Worst-case house** → **F5**: red banner **17.6 / 100 · Poor**.
- Sample **7. Well-planned 3BHK house** → **F5**: green banner **91.4 / 100 · Excellent**.
- Cut to a terminal: `vastu analyze examples/5_studio_1bhk.json` prints the same report card,
  ending at *STEP 7: VASTU SCORE: 82.4 / 100 (Excellent)*.

**Voice-over**
> The seven samples cover the whole range. The worst-case house scores just 17.6. The well-planned
> one scores 91.4. The same report card is also available in the terminal, with vastu analyze.

---

## Scene 11: Closing · 4:35–4:48

**On screen**
- End card: *Vastu Checker · Pure Python · No AI · 23 automated tests* plus the GitHub
  repository name.

**Voice-over**
> Vastu Checker is pure Python, with no AI and no extra libraries, and it's checked by
> twenty-three automated tests. Thank you for watching.

---

## Production notes

- **Real footage, automated:** a small Python script drives the real app with the same mouse
  and keyboard actions a person would make, and captures each frame. A drawn cursor and key
  badges (F5, Tab, Ctrl+Z, R, Delete) show what is being pressed.
- **Captions:** burned in at the bottom of the video. A separate `.srt` subtitle file is also
  provided, so the captions can be turned off if you prefer.
- **Pronunciation:** the voice reads numbers as written (82.4 is read as "eighty-two point
  four"). A few words are respelled for the voice only, so they sound right: Vastu, Shastra,
  Purusha, Agni, and "1BHK" (read as "one B H K"). See `SPOKEN` in `make_video.py`; the
  captions keep the normal spelling.
- **No background music**, to avoid licensing issues. It can be added later.
- **Output files:** `video/vastu-checker-demo.mp4`, `video/vastu-checker-demo.srt` and
  `video/voiceover.wav`.
