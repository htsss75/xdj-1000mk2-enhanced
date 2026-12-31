# How it is made

For people who want to read, build or change the code. The [README](../README.md) says what the project is.

## State, in detail

| Works | Not yet |
|---|---|
| 3-band waveforms, centre and overview, from rekordbox's own `.2EX` file; without it, bands made from the colour waveform. Also for tracks played over LINK, from an XDJ-1000MK2 with Pioneer's own firmware too. A very faint sound is a thin line, silence is nothing | LINK from other models, and from rekordbox on a computer: not tried |
| The same in RGB or BLUE, changed at once, also for a track over LINK. A track without the data for the chosen look is shown in BLUE | |
| All five zoom levels, beat ticks, loops, hot cues, memory points and cue point on the centre waveform | Loops on the overview (the original does not show them there either) |
| Overview: hot cue letters in their colours, memory points, minutes, the part already played darker, and the green line where the overview is touched while playing | |
| A memory point at the same place as a hot cue shows under its letter, on both waveforms; the original hides it. It is in the colour it was given, or red, also while the player stands on it (the firmware's table has no colour for that one, its list of memory points does) | |
| The playhead stands a quarter of the way in (200 of 800 columns, `PLAYHEAD` in design.py), in the other player's waveform too. It turns red when the player is stopped and needle search works, as on the original | |
| Title, length, player and track number, time left or played (the TIME MODE key), tempo, tempo range, BPM as played; in the corner, the player whose stick the track is on, and USB or LINK | |
| While another player gives the tempo: the real tempo, and above it where the slider is, in orange (`SLIDER +3.80`). It stays after SYNC is off, until the slider has come to that tempo. The original shows the BPM the slider stands for instead | |
| The eye next to the title hides it, and the cover, until it is touched again or the player is switched off | |
| The last 30 seconds: the bar under the overview flashes while the track plays, as on the original, and the time is red | |
| Cover, and key: as it is on the stick, or as `Am`, or as `8A`, whichever way rekordbox wrote it | |
| Another key at the same tempo: a finger on the key opens a row of buttons, one semitone down or up, back to none (the number), and KEY SYNC, which takes the smallest shift that makes the key go with the other player's: the same signature (`Am` with `C`), or a fifth away with the same mode (`Am` with `Em`, `Dm`). The key is then orange, with the shift (`Bm +2`). The next track starts with its own | The other player's own shift, or its key when its tempo has moved it: a player does not say so to others |
| SHORTCUT, three pages of settings in the look of the 1500X, with a tab for each: PLAY, DISPLAY and PLAYER. Seven are ours: the key's notation, the waveform's colours, the phase meter, the VINYL release, artist and time in lists, and the theme. The others are the firmware's own, all those of UTILITY but for what needs a list, the keyboard or a screen of its own (language, history name, link status, duplication, calibration, version): a button leads there. All are kept when the power is off. PLAY MODE can be changed only while the player stands still, as in UTILITY | My Settings |
| "Bars" counters with their beats, for this player and the tempo master: blue to the next memory point, red for the last four bars, green to the place touched on the overview | |
| Another linked player above our waveform (the tempo master, or the one shown last): its waveform in the chosen look, or its beats and ours as lines, or the original's boxes. With both playing at tempos within 2 % of each other, how much later or earlier our beat comes, in ms | Players other than the XDJ-1000MK2, and rekordbox on a computer: not tried |
| INFO of the loaded track: the lines of the original in the look of our lists, with rekordbox's large cover (240 x 240), or a note where there is none. A second touch on the artist, the album or the key opens that list, as a push of the selector does. BACK closes it, on the original it does nothing. It also opens from a list where the chosen line is no track (a category, an artist, a playlist), where INFO does nothing on the original, and leads back to that line. The stars are changed as on the original, with the selector held | - |
| LINK INFO, opened by holding INFO as on the original: a card for each other player with its track's cover, title, artist and key, its tempo as it plays, and whether it plays, is the master or follows | Players other than the XDJ-1000MK2, and rekordbox on a computer: not tried |
| QUANTIZE with its beat value, SLIP, SYNC, MASTER and MASTER TEMPO lamps, A.HOT CUE and A.CUE, ZOOM / GRID (hold the rotary selector to change), messages such as "SYNC ON" or "EMERGENCY LOOP" | |
| Loop length in beats, orange in a loop and grey after it; the CALL buttons then show 1/2X and 2X, which is what they do in a loop | |
| Touch: the drawn buttons do what the original ones do, long presses included, and light up under the finger; needle search on the overview. A finger on the time turns it from what is left to what has played and back, on the tempo it changes the range. MEMORY and DELETE (cue points) are on our PERFORM page only | |
| TAG TRACK held and the rotary selector turned: a loop's length, 1/4 to 32 beats, shown in a frame where the loop's length always is. A push starts it or ends the one that runs; turned in a loop it changes that one. TAG TRACK alone still tags, but when it is let go; a tick stands in front of the title then, as on the original | |
| VINYL release at once, for a choice on SHORTCUT: the knob VINYL SPEED ADJUST counts for the stops only | |
| The SHORTCUT key opens our page, and the original's when it is held (My Settings are there) | |
| The three lines at the top right open a menu that hangs under them, on the playing screen and on the lists, with UTILITY, LINK, REKORDBOX and LOAD PREVIOUS TRACK. UTILITY opens our page of settings, the one of SHORTCUT. TAG LIST has its button on the lists only. The original's own menu of a list (SORT, LIST DELETE, the stick's colour) comes when they are held there; its windows are in the look of our lists, and one touch on a line does it. Two for OK where all is deleted. LOAD PREVIOUS TRACK is a list like the others, and closes once a track is being loaded from it: the original's stays | The original's UTILITY, behind a button of our page, keeps its look |
| The colour that was given to a stick, in rekordbox or in its menu (BACKGROUND COLOR), behind the stick at the top left of its lists | |
| The firmware's messages in a blue box ("Your settings have been saved to USB/SD.") are its own picture, over any screen. A finger closes them and does nothing else, as on the original | |
| exFAT sticks: played, and hot cues and memory points saved to them ([exfat/](../exfat/)) | |
| WAV files that say "plain samples" in the newer way (`WAVE_FORMAT_EXTENSIBLE`), 16 and 24 bits, 44.1 and 48 kHz: many programs write them, and the original refuses them | Floating point, 32 bits, 88.2 kHz and more: the player has nothing to play them with |
| The lists of a stick open by themselves when it goes in and no track is loaded | |
| When a track does not load, or an emergency loop starts: the original's message, and under it what it means ([deck/why.c](../deck/why.c)) | Messages about the player itself (`E-70..`, `E-91..`), and those that say it all already |
| A stick with damaged analysis files: a track comes without what could not be read, and goes on playing (see below) | |
| The start-up screen has the Pioneer DJ logo alone, white and in the middle, with "Ver 1.45 Enhanced"; UTILITY says "Ver 1.45 E3" | |
| PERFORM: pads under a waveform that is lower and goes on. Eight hot cues, with a bar of the cue's colour on each pad that has one, and DELETE and CALL; below them loops from 1/4 to 32 beats, or jumps from 1 to 32 beats, a running loop included (the original: 16, and 4 in a loop); MEMORY and DELETE for cue points | Jumps of 64 beats: a player jumps only where it has read the music already, 29 s ahead while it plays |
| BROWSE and TAG LIST in the look of the 1500X: categories on the left, covers, columns for BPM and key, for artist and time if they are wanted, and one for what the list is sorted by if that is something else (in the artist's place), the bar at the right, the window SORT, and INFO's panel about the chosen track. The loaded track is green, those played already are in a softer green. Keys that go with the loaded track's are green too (the same, its other mode, a fifth away), on a player that is alone as well. A touch on "BPM" or "Key" above a list sorts it by that, a second one puts the order back. Letters beyond ASCII: those of western and northern Europe, and signs such as `★ ◐ ♥` | Other scripts (Japanese, Cyrillic, Greek...) show as `?` |
| A finger on a list: a track is chosen, and loaded by a second touch; other lines open at once; a finger that moves takes the list with it, and on the bar goes through all of it. A category leads to its list from anywhere. Playlists, artists, tracks and SEARCH are the first categories, whatever the stick says; the others keep rekordbox's order | In the lists of another player, over LINK, the order is that player's |
| TRACK FILTER in every list of tracks, by BPM (± 0 to 16 %), key with the three that go with it, rating (that many stars, not more) and colour. A touch on the button turns it on or off, held it opens the page. MASTER PLAYER takes BPM and key from the tempo master, or from this player if there is none, and follows them 1.5 s after a change, never while a finger or the selector is at work. The conditions are kept on the stick, in a file of the firmware's own (`RBFLTR.DAT`); the filter itself goes off when a list is left, which is the firmware's way | My Tags; two linked players: BPM and key of the other one were only tried with XDJ-1000MK2s |
| SEARCH: what is found, in the same lines as every list, five of them, with artist, BPM and key, and the cover of a line once the cursor has been on it, which is when the firmware reads it | The keyboard under them is the original's |

The emulated tempo slider sends nothing until something moves it (`slider()` in [tests/conftest.py](../tests/conftest.py)). Until then a player that follows another one in the emulator runs at -100 %, with the original firmware too. The tempo master was checked with two linked players in the emulator; a mixer or rekordbox as the master only with values put in the firmware's memory.

## How it works

The firmware draws its screens with command lists for the SH7724's 2D engine. A few pointers in the firmware are changed to go through our code ([deck/entry.S](../deck/entry.S)). On the playing screen, [deck/ui.c](../deck/ui.c) then:

1. holds back the lists that draw the original buttons and labels;
2. paints our picture once, then only the values that changed;
3. asks the firmware's own loader for one more analysis file, `ANLZ0000.2EX`, where rekordbox keeps the 3-band waveform.

[deck/wave.c](../deck/wave.c) draws that waveform into a ring: each picture adds the few columns that scroll into view, and the 2D engine does the rest. [deck/over.c](../deck/over.c) paints the overview, and after that only the columns that changed: two or three times a second those under the playhead, and those of a cue when it is set or deleted.

**The pace.** The firmware draws 20 pictures a second: it sleeps until 50 ms are over since it began one, and the display, with 60 of its own a second, shows each three times. [deck/pace.c](../deck/pace.c) makes that two times, 30 a second, wherever the screen is ours. The loop asks for the time before and after each picture, and these questions go through us: we wait until the display has taken the picture, then so long that the next one is ready 7 ms before it is due, and say that the 50 ms are over. A picture that takes more than 17 ms brings the old pace back for the next 40. What blinks, moves or goes away by itself was counted in pictures. The firmware's timers get the time that has really passed, and ours count ticks, 20 a second at either pace. The firmware's own screens stay at 20.

Its scales were measured on AlphaTheta's own pictures of the CDJ-1500X screen and on the `.2EX` files of 300 real tracks. Published notes on these files give the bands as mid, high, low. They are low, mid, high, and `tools/bands.py` shows it by comparing them with the sound of the tracks on any rekordbox stick.

RGB is `PWV5`, one colour a column. BLUE is the firmware's own copy of `PWV3` in the firmware's own shades. For the overviews of both we read the table the firmware makes for its own, which has a colour and a height for a front and a back layer. The display leaves out pixels of the colour `0xF81F`, so whatever takes its colour from a track goes through `opaque()`.

[deck/link.c](../deck/link.c) is for tracks on another player. The firmware asks that player for a plain blue waveform and a coloured overview only, but it answers for any part of any analysis file, so we ask for the bands and the colours as well, once per track: some 135 KB for three minutes of music. What the chosen look needs comes first, about five pictures (0.1 s) after the blue one would have been; the rest is there when the look is changed. A player looks such answers up in a copy of the track's analysis which it does not renew when it has read the file before, and then says there is nothing; a question about another track in between puts that right.

The other player answers with Pioneer's own firmware too, but for one bug in it: it keeps the analysis files of the last four tracks, and looks for a part in a copy that it does not renew when it had the file already. The answer is then empty. A question about any other track there makes it right, so after an empty answer we ask one, and ours again.

[deck/mate.c](../deck/mate.c) is the other player above our waveform. What a player says of itself five times a second is too coarse to scroll by, but it also sends a packet on every beat, and we get those on their way to the firmware: where it is now is the time of that beat in its track's beat grid, plus what has passed since at its speed. Its waveform and its beat grid are asked for as above. Its columns are as wide in time as ours, so that at the same speed the beats of both are the same distance apart. In the emulator the place is right to about 20 ms, and the milliseconds on the screen to about 8; the network and the speed of two emulators side by side are in that, and a real player has yet to show how good it is. Two cases need care. In a loop the beat packets go on counting 1 to 4 as if there were none, so the beat it went back from is remembered, and the next time that beat is the first of the loop. And while its CUE button is held down it plays, but says it does not.

[deck/cover.c](../deck/cover.c) takes the cover from the pictures the firmware has decoded for its lists and INFO, or asks the firmware for it, and makes it small once per track. For INFO it asks for the larger file rekordbox writes next to the one the database names, and [deck/jpeg.c](../deck/jpeg.c) decodes that, in a task that has time: nothing in the file is believed. [deck/key.c](../deck/key.c) writes the key.

For a track on another player the firmware does not ask for the cover by its name but for "the one of line n of the list that is open", so it only comes for tracks the LINK list has shown. For those we ask by the name and give the answer to the firmware's cover task, which decodes and keeps it as one of its own.

[deck/cards.c](../deck/cards.c) is LINK INFO. What a player does comes from the packets it sends anyway. What its track is called is asked for once per track, while the page is up. The page is opened by a long press, so INFO itself now opens when the finger leaves the button, not when it lands.

[deck/touch.c](../deck/touch.c) makes the buttons work. The original ones are still there, unseen, so a finger on one of ours is reported to the firmware at the original's place. Tempo range, MASTER TEMPO and QUANTIZE press the player's own key instead.

[deck/page.c](../deck/page.c) is SHORTCUT. The page takes the rows above the time and tempo, and everything below stays live. Its three tabs are three pictures, of which one is up. It has seven settings of its own: the key's notation, the waveform's colours, the phase meter, the VINYL release, the columns for artist and time in lists, and the theme. For the others it reads the firmware's variables, sets them with the functions UTILITY calls, which also say when something may not be changed now, and has them stored the way UTILITY does. The firmware packs its settings into 8 bytes of its flash and never uses the last one, so that is where ours are kept, in one number; UTILITY writes it back as it was. That number is full with six of them: the theme is one of the four bits the firmware leaves unused in the byte before it, and it counts only when the last byte is ours.

[deck/pads.c](../deck/pads.c) is PERFORM. Each pad presses the firmware's own key for that hot cue, loop or jump, so quantize, slip and what is saved to the stick stay the firmware's business. The picture has the hot cues' pads empty; one with a cue is painted over that, a grey button with its colour along the top. The page takes the lower rows of the waveform's box; the waveform is drawn in the rows above, two fifths as high. Pads are at least 14 x 13.5 mm on this screen (0.19 mm a pixel), and no place between them does nothing.

[deck/menu.c](../deck/menu.c) is the menu under the three lines. UTILITY opens our page of settings, on the playing screen if the search keyboard was up. The other lines are the firmware's own buttons, pressed as a finger would: LINK, REKORDBOX, and MENU for LOAD PREVIOUS TRACK, after a way back to the playing screen if a list is up. The original's UTILITY is that MENU held, for the button on our page. rekordbox's logo is not in this repository: `deck/marks.py` takes it out of the firmware you have. As long as no stick or library is chosen in LINK or REKORDBOX, the left column of the lists has no categories: those seen last are another stick's. The waveforms are copied over our screen by the 2D engine, so while the menu is open they are copied in two parts that go around it. A lamp or a pad that lights up under it is painted over again before the picture goes out, and a list under it stands still.

[deck/panel.c](../deck/panel.c) is for the player's own keys. The panel sends a report of all of them about 80 times a second; we change it before the firmware reads it. A rotary selector that chooses a loop is not to zoom as well, and the VINYL speed knob is said to stand at "at once" while the track runs.

[deck/shift.c](../deck/shift.c) is the main processor's part of the key shift: the buttons, KEY SYNC, and the number of semitones, which goes to the sound processor with the tempo. The rest is code for the sound processor, [keyshift/](../keyshift/).

[deck/lists.c](../deck/lists.c) is BROWSE and TAG LIST. The firmware keeps what its list shows in one place in memory, seven lines at a time, and goes on doing all the work: reading the database, sorting, following the selector. Its own drawing is held back; each line of ours has a sum of all it shows, and only the lines whose sum changed are painted. Covers are made small once and the last 48 are kept. The windows of the menu stand in the same memory, as the second of its two columns. The firmware asks the stick's database for its categories one after the other; `ui_category()` takes them all and hands them on in our order, so its list, the selector and the column agree. Nothing is written to the stick. When INFO of the loaded track leads to its artist or album, the firmware makes that category the first line it shows; the column begins with the first category all the same (`cats_look()`).

In SEARCH the lower third of the display belongs to the firmware's keyboard. Each of its command lists draws one thing; those that draw below row 320 are sent, the others are held back, and we paint nothing down there. The firmware's list still has seven lines, of which we show five, so the lines move when the cursor leaves those five.

[deck/facts.c](../deck/facts.c) finds artist, length, BPM and key for lists that do not have them. The firmware's task for lists knows the number of each track that is seen, so we ask the database about it, the same question as for LINK INFO: one track at a time, only lines that are seen, and only when the list stands still. The last 64 answers are kept, and one counts only if the title in it is the one in the line.

Text is drawn from coverage maps of each letter. In the fonts for words every letter is there four times, a quarter of a pixel further right each, and a table says how much closer or wider each pair of letters stands. Where the letters of a text go is worked out once, then it is painted row by row. All fonts are free ones, in [deck/fonts/](../deck/fonts/). Titles are in [Cabin](https://github.com/impallari/Cabin) (SIL Open Font License), whose letters came closest to those on AlphaTheta's pictures of the CDJ-1500X among some 450 font files. Labels and digits are in [TeX Gyre Heros](https://www.gust.org.pl/projects/e-foundry/tex-gyre/heros) (GUST Font License). It has only a regular and a bold weight: what lies between, and the thin digits of the time, is the regular one drawn with thicker or thinner strokes.

The display's pixels are not square but some 7 % wider than high: Pioneer draws its square covers 109 x 117. So letters and icons are drawn narrower than they are (`PIXEL` in [deck/marks.py](../deck/marks.py)), and look right on the player. On a picture taken from the emulator they look a little slim.

[deck/drive.c](../deck/drive.c) is the finger on a list. The original has no such thing, so we turn and push the rotary selector in the panel's report as a hand would. Nothing else in the firmware is touched, and LOAD LOCK holds. Steps can get lost while a list fills, so where the cursor ends up is looked at, and put right.

[deck/filter.c](../deck/filter.c) is TRACK FILTER. The firmware shares its database with the CDJ-2000NXS2, filter included; what is missing on this player is the key for it and the screen. So the choosing is the firmware's, and only the button and the page are ours. Its commands work in one task only, the one that calls a function for each key that goes down. The keys of the 2000NXS2 are in that list too, and nothing on this player presses them: we say that one of them is down, and it calls our function. Three places that only answered for the other player's screen are patched, and one command now asks the database what the stick has kept.

[deck/marks.py](../deck/marks.py) has the small pictures of the lists and the letters beyond ASCII: which are drawn, and which one stands in for another.

[deck/design.py](../deck/design.py) draws the layout and the page and packs them, with their fonts, into one file for the deck. It draws them twice at once, for the dark theme and the light one: a colour made with `Tone` is another one in the light theme, any other is the same in both. A picture has one set of pixels, numbers of colours, and two tables of what these are, so the second theme costs a table and not a picture, and nothing while it runs. What is under a waveform is black in both.

The player's frame ends right where the display does, and hides a little of it when you do not look straight at it. So 8 pixels at the sides and 6 below stay free on every screen (`SIDES` and `ENDS`), but for the waveforms and the bar at the top, which goes from edge to edge. A finger counts up to the very edge.

[tools/bootscreen.py](../tools/bootscreen.py) changes the start-up screen and the version UTILITY shows, in the firmware's own image. It comes with no picture: the three the firmware has of its logo get another colour and another place. With a picture as its third argument it shows that instead, up to 800 x 356. That picture and our two texts come after the end of the original image. The number itself stays 1.45, as the player tells it to the others over LINK. Emulators started from a saved point do not show any of this; `DECK_MAIN=IMAGE` with `deck.py start ""` powers one on with that image.

[tools/image.py](../tools/image.py) puts all of it into the program, see [below](#in-the-program-itself).

exFAT is a separate part, [exfat/](../exfat/): the layer of xdj-1000mk2-plus, under the original FAT driver.

### In the program itself

For most work our code is written into the memory of an emulator that runs. A player needs it in its flash memory, and [tools/image.py](../tools/image.py) makes that: the original program with every change in it, the key shift included, and ours behind its end.

- **Where ours is.** The original ends at `09BEB67A` and its variables begin at `0B000000`. No instruction and no table of the firmware names an address in between. All of it is written at power-on, zeros where our code expects zeros.
- **How it gets there.** Pioneer's boot loader copies the packed program from flash, adds it up, compares 16 bits, unpacks it to `08000000` and starts it. It has no limit for the unpacked size. Packed ([tools/lzss.c](../tools/lzss.c)) ours has 11.0 MB, the original 10.2; an update has room for 15.4.
- **The cache**, which the emulator does not have: the boot loader reads the packed program from memory past the cache and unpacks it past the cache, whatever its size, and empties the cache before it starts it. What our code draws or changes for the 2D engine is written past the cache too, and memory from the firmware's heap is flushed before it is used that way.
- **If the sum is wrong** the boot loader starts a small second program, which can only take an update. It does not notice a program that adds up but does not work: then only the firmware's own update mode is left, and that is part of the program. This is why nothing of ours runs until the start-up picture is over but the panel's hook, which waits for it.
- **Back to the original.** Pioneer's update to 1.45, on a USB stick, in the player's own update mode (LOOP IN and RELOOP/EXIT held at power-on). 1.45 passes over an update to 1.45 without a word, and ours says that it is 1.45 too: there would have been no way back. So one instruction is changed, and an update is always written, whatever its number.
- **An update that is cut short** leaves a wrong sum. The small second program then asks for the stick, on a red screen, and writes the update on it.
- **SHORTCUT held while the player starts** leaves the original's screens on until it is switched off. Our code then only passes calls on. The exFAT layer and the checks for damaged files stay.

`DECK_MAIN=IMAGE` with `deck.py start ""` powers an emulator on with that image, `DECK_FLASH=FILE` (`image.py --flash`) through Pioneer's boot loader. [tests/test_image.py](../tests/test_image.py) does both, and `DECK_IMAGE=1` runs all the other tests on players that were powered on with it. [tests/test_update.py](../tests/test_update.py) puts the official update over ours, and over half of ours: afterwards the flash memory is Pioneer's to the last byte, settings aside.

**The update file.** [tools/update.py](../tools/update.py) takes Pioneer's `XDJ1KMK2.UPD` apart and puts another main program in; `image.py --update BUILD OUT` makes ours. Its head says how it is built. The boot loader, the program for emergencies and the panel's part stay as they are. Three numbers matter:

- **1.46**, in the file's own name for its version and nowhere else. 1.45 only takes a higher one.
- **27.3 MB**, the original has 25.4. Both updaters, the one in 1.45 and the one for emergencies, read a part in one piece into 30 MiB that they always set aside.
- **1.00**, the panel's version. A real one that has 1.45 should say so already, and the updater then leaves it alone: tried with an emulated panel made to say 1.00. The emulated one says 0.00 and takes no update: there it ends with `PANEL firmware update failed.`, with Pioneer's own file too.

Pioneer's program put into Pioneer's file gives Pioneer's file, byte for byte. [tests/test_update.py](../tests/test_update.py) lets the emulated player install it over 1.45, over an older one of ours and after an update that was cut short, and Pioneer's over ours. Each time the flash memory has to be right to the byte, and the player has to start.

**The patcher.** `tools/patcher.py BUILD xdj-1000mk2-enhanced.html` makes the page for everybody else, on macOS, Windows and Linux: [patcher/patcher.js](../patcher/patcher.js) does the same work in a browser, out of the official file somebody has. What it carries are only the bytes that differ, and [tests/test_patcher.py](../tests/test_patcher.py) checks that none of them is Pioneer's; the logo of the start-up screen gets its new colour on the spot. It knows the SHA-256 of the one file it takes and of the one that can come out. The file it makes is the same as `image.py --update`'s.

### When the processor cannot go on

A word read from an odd address, an instruction that is none: the firmware has one place for all such errors. It writes down where it was, and stops everything, sound included, until the player is switched off. For its own mistakes that stays so. For ours there is a way out, [deck/rescue.c](../deck/rescue.c):

- Every function of ours that does more than pass something on runs inside `ui_safely()`, which notes where the stack was. Our `ui_fault()` comes first at that one place now. If the task was in ours it goes back to that stack, as if ours had returned, and the other tasks have not noticed anything. **The track plays on, and from then on screens and keys are the original's**, until the player is switched off. UTILITY then shows where it was, after the version.
- The firmware's reading of analysis files runs inside it too. If a damaged file still stops the processor, past the checks below, it is a file that could not be read, and our screens stay. The file, its folder and the loader's lock are given back: without that no track had an analysis any more after six such mistakes.
- The exFAT layer works on a stack of its own and has a way out of its own: that one read has failed. From then on the layer writes nothing to the stick.
- It costs some 5,000 instructions for each picture, a five hundredth of all: they are in the numbers [below](#cost).
- It does not help with a wrong number written into the firmware's memory, or with a loop that never ends.

[tests/test_rescue.py](../tests/test_rescue.py) puts an instruction that is none into each of these places while a track plays. All the other tests, and `soak.py`, fail if the way out was ever used.

### Damaged files

The firmware believes the lengths and numbers in an analysis file. With a wrong one it writes over other things in memory, or clears all of it, and the player stops dead, sound included. That is so in the original too: a few wrong bytes on the stick are enough. `ui_section()` and `ui_beats()` in [deck/ui.c](../deck/ui.c) are called in place of what reads these numbers. They compare them with the size of the file, and say "cut short" otherwise, which the firmware handles.

Our `.2EX` file brought a danger of its own. The loader keeps a lock while a track's files are open, and its caller gives the lock back only if `.DAT` or `.EXT` could be read. With the `.2EX` file alone (the others damaged, or the stick pulled out at that moment) nothing could be loaded any more until the player was switched off. `ui_load()` gives the lock back in that case.

The original loses the same lock in its lists, without any file of ours: with a `.DAT` and an `.EXT` file that are both damaged, a list asks for the `.DAT` file of the track played before, and does not give the lock back when that fails. The next one to ask waits for ever. `ui_lend()` stands before the loader for these callers and gives it back.

The database on the stick, `export.pdb`, is believed just as well. Each text in it begins with its own length. If that says "less than nothing", the original gets no memory for so long a text and writes it all the same, from address 0 on, over the processor's registers; if a longer text begins at an odd address, the processor stops. `ui_words()` stands before the function that takes texts out of the rows: such a text is empty now, and the track plays. [tests/test_database.py](../tests/test_database.py) does that with five kinds of wrong lengths. Other damage in the database, to its pages or its lists of rows, is not looked for.

Left as it is: what was read of a file before the damaged place is not freed, some 85 KB for each load of such a track, in the original too. The player has 69 MB free, so that takes hundreds of loads. Healthy files lose nothing.

[tests/test_analysis.py](../tests/test_analysis.py) has a test for each. Besides them, about a hundred sticks with random damage were played through, a few tracks and lists each: none stops the player or its lists any more.

### Memory given back at a bad moment

All tasks take their memory from one heap, and only the one that has its lock may change its lists. When a track is unloaded, though, the firmware first holds all other tasks still and gives the track's memory back meanwhile. The system refuses every lock at such a moment. The firmware does not look at the answer and changes the lists all the same, perhaps those that another task, held still in the middle of it, has just begun to change. From then on one place can have two owners. That was found by reading and by watching the refusals, on the original as well; the unlucky moment itself never came up in our tests.

`ui_give()` in [deck/heap.c](../deck/heap.c) comes in place of the function that gives memory back. Refused, it puts the memory aside, and the next one that gets the lock gives that back too. [tests/test_heap.py](../tests/test_heap.py) shows both, the original's way and ours. [tools/heap.py](../tools/heap.py) walks through the whole heap of a running player and says whether it is still whole; `soak.py` does that every five minutes.

### A "stop" that gets lost

To load a track, the main processor tells the sound processor to stop, waits until it has, and sends "load". When the sound processor has run out of music, though, it waits and goes on by itself: it looks whether it waits, does a few other things, then writes that it goes on. A "stop" that arrives between the two is answered and then written over, and "load" is only taken by a sound processor that has stopped. Depending on where it was in the loading, the player then refuses this track and every other one from then on ("cannot play track"), or stays at "Now loading". Only switching it off helps.

That is in the original's program. It came up by itself three times in our endurance runs, in thousands of tracks changed as fast as a hand can: twice the player stayed at "Now loading", once it refused every track. On the original we have only seen it provoked, never by itself. `ui_taken()` in [deck/sound.c](../deck/sound.c) comes in place of the question whether the "load" has been taken: after a third of a second without it, the sound processor is told to stop once more, and the track comes. [tests/test_sound.py](../tests/test_sound.py) loses a "stop" on purpose, on the original and on ours. `soak.py` counts how often ours had to help.

### Cost

The player dates from 2016, so every feature is measured. Per picture, on the same tracks, in the emulator:

| | Original | This one | Of that, our code |
|---|---|---|---|
| Playing | 5.3 to 6.0 million, depending on the track | 2.8 to 3.1 million, whichever colours the waveform has | 58,000 to 68,000, depending on the music (3,000 more with another player above, 3,000 more while the menu is open, less while SHORTCUT is) |
| PERFORM | 4.8 | 3.1 | 61,000 |
| A list that stands still | 4.7 | 3.2 | 49,000 (41,000 under TRACK FILTER, 52,000 while the filter follows the master, some 80,000 while a name that is too long moves) |
| A list, scrolled as fast as five lines a second | 5.4 | 4.6 | 530,000, most of it for letters |
| The first level of a stick | 5.8 | 3.1 | 37,000 |
| INFO about the chosen track | 6.1 | 3.7 | 60,000 |
| The eight seconds after the next track is called, on average | 5.2 | 3.4 | 74,000 |

These pictures were 50 ms apart. At 30 a second a picture costs less, as what goes on in the background is spread over more of them, and what counts is the second. In millions of instructions, both on the same track and stick:

| A second of | Original, 20 pictures | This one, 30 pictures |
|---|---|---|
| Playing | 111 | 71 |
| PERFORM | 99 | 71 |
| The eight seconds after the next track is called | 104 | 68 to 73 |
| A list of tracks that stands still | 108 | 77 |
| A list of tracks, scrolled by five lines a second | 113 | 88 to 95 |
| INFO about the chosen track | 118 | 73 |

What happens once costs once, spread over a few pictures, on top of that: 3 million for a new track, 2.4 for SHORTCUT, 1.6 for the pads, 6.6 for a list that opens (its seven lines, covers and bars), about 1 for each step in a list.

In memory, four things are taken from the firmware's heap and never given back, each once, when it is first needed: the centre waveform (396,096 bytes), 48 small covers for the lists (138,624), the large cover of INFO (115,200) and three for LINK INFO (18,792). With no stick in, that is the whole difference to the original, but for a few bytes. If there is no room the screen does without, and asks again later. [tools/soak.py](../tools/soak.py) plays a long restless set and looks at the free memory, and at the heap as a whole, every five minutes.

A key shift costs the main processor nothing worth counting. For the sound processor's part, see [keyshift/README.md](../keyshift/README.md#cost).

Two things pay for this: the original draws its whole waveform again for every picture, and sends 70 buttons and labels to the 2D engine one by one even when none has changed. These are instruction counts, not times: the emulator does not simulate the processor's cache or the speed of its memory.

## Try it

There is no one-step setup yet. You need:

- the official 1.45 update from Pioneer DJ. **It is not included here, and must not be added to this repository**;
- [cdj-nxs2-qemu](https://github.com/Stijn-Jacobs/cdj-nxs2-qemu) in `work/cdj-nxs2-qemu`, set up for the XDJ-1000MK2, with a Python environment in `.venv` (numpy, pillow, capstone) and a saved point named `loaded` with a track playing. For covers, apply [tools/emulator-covers.patch](../tools/emulator-covers.patch) to it before it is built: it gives the XDJ the JPEG decoder the emulator already has for the CDJ-2000NXS2;
- GCC for `sh-elf`, with its libgcc, in `work/sh-tools`;
- GCC 14 and binutils for `tic6x-elf`, the sound processor, in `work/tic6x-tools` (`--target=tic6x-elf --enable-languages=c --without-headers --disable-shared --disable-threads`).

```sh
PY=work/cdj-nxs2-qemu/.venv/bin/python
deck/build.sh                        # code   -> work/run/ui.bin
exfat/build.sh                       # exFAT  -> work/run/exfat.bin (leave it out to go without)
keyshift/build.sh                    # key shift -> work/run/keyshift.bin (the same)
$PY deck/design.py work/run/ui.blob  # layout -> work/run/ui.blob
$PY tools/tryui.py                   # load them into the emulator, picture in work/images/ui.png
$PY tools/cost.py ours               # instructions per picture, per function ("stock" for the original)
```

## Tests

The tests run the real firmware in the emulator with our code in it, press its keys, touch its screen and compare the display, pixel by pixel, with a second implementation in Python ([tests/layout.py](../tests/layout.py)). Others fail when a picture becomes too expensive, or when loading tracks loses memory or leaves files open. For exFAT they make sticks (image files), play from them, save cues, and compare the result with what the firmware writes to a FAT stick, byte for byte; `fsck_exfat` has to find nothing wrong. Those need macOS.

The exFAT layer also runs on its own, on this computer ([exfat/test/faults.c](../exfat/test/faults.c)): reads, writes and allocations fail at random, sticks are pulled in the middle of a save, and afterwards everything that was said to be saved has to be there, and nothing else may have changed. The test does 180 such rounds; for more: `faults IMAGE SEED ROUNDS`.

```sh
$PY -m pip install pytest pytest-xdist
$PY -m pytest tests -n 4 --dist worksteal     # some ten minutes. Each emulator needs two processor cores, a linked pair four
DECK_IMAGE=1 $PY -m pytest tests -n 4 --dist worksteal    # the same with our code in the program from power-on
DECK_THEME=light $PY -m pytest tests -n 4 --dist worksteal    # the same in the light theme; without it, that has test_theme.py and test_theme_lists.py
$PY -m pytest tests --lf                      # what failed, again and alone: on a busy computer the emulator can miss a press
```

`tests/test_keyshift.py` runs the sound processor's code on the emulator's core and compares it with the same thing done in Python. Then it records what comes out of the player and measures key and tempo. For that the emulator keeps its two processors in step, which is slower than the real thing but has no gaps.

`tests/test_link.py` uses two linked players ([tools/pair.py](../tools/pair.py)), the other one with the original firmware. Their saved point is made the first time, which takes a minute.

They need the setup above and are skipped without it, because the firmware cannot be included.

`tools/beforeafter.py base` pictures every screen of the original firmware, once, into `work/ref/base-1.45/`. After a change, `tools/beforeafter.py NAME` takes our version through the same steps and puts its pictures next to those, in `work/images/NAME/`; with `--light`, in the light theme. For the lists it plugs in a stick with 22 invented tracks and covers, which `tools/demostick.py` makes. `tools/wavstick.py` makes one with four kinds of WAV files.

`tools/` also has what was used to find the firmware's variables: `deck.py` (drive the emulator), `pair.py` (two linked ones), `fw.py` (disassemble), `catch.py` (breakpoints), `states.py` (find on/off flags) and `checkui.py` (picture every screen).

## Before you publish anything made with this

- Pioneer's firmware, whole or in parts, does not belong in this repository or in a release.
- The layout file contains letters of the fonts it was drawn with, and the patcher's page has the layout file in it. The three fonts in [deck/fonts/](../deck/fonts/) may be passed on this way; look at the licence of any other before you use it.
- [exfat/](../exfat/) is GPL-2.0-only and [keyshift/](../keyshift/) GPL-2.0-or-later: whoever passes on a firmware with them has to pass on the source too. See [THIRD-PARTY.md](../THIRD-PARTY.md).
