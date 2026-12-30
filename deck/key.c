/* key.c -- the track's key, written the way the DJ reads it.
 *
 * rekordbox puts on the stick what its user chose there: "F#m" or "11A". The
 * firmware shows that as it is. Here it can be turned into the other one, and
 * moved: by semitones, for a track that is played in another key than its own. */
#define KEY_AUTO  0u                /* as on the stick */
#define KEY_NOTE  1u                /* F#m */
#define KEY_WHEEL 2u                /* 11A */
#define PIC_GOES  0x34u             /* the picture in front of one that goes with the tempo master's, */
#define PIC_KEY   0x0Fu             /* and of one that does not */
#define TRACKID   0x0DA7B920u       /* the loaded track's length, 1/150 s: two hardly ever agree; 0 = none */

/* another key than the track's, see shift.c */
static struct {
    volatile int n;                 /* semitones */
    volatile u32 track;             /* it is for this one, of this length: the next one starts with its own key */
    u32 sum, since;                 /* and with this waveform, should the next one be as long; the picture it came up in */
    volatile u32 ask;
    u32 open;
    u32 can;                        /* KEY SYNC: 0 nothing to go by, 1 it can be pressed, 2 it is on */
    u32 synced;
} shift;

static int shifted(void) { return shift.track == R32(TRACKID) ? shift.n : 0; }

typedef struct { char s[12]; int major, minor, wheel; } tone_t;     /* major: the note of the major key with the same signature, -1 = no key */

/* text: UTF-16, up to 11 letters of it */
static void key_read(const volatile u16 *text, tone_t *k)
{
    static const u8 white[7] = {9, 11, 0, 2, 4, 5, 7};          /* A..G, in semitones from C */
    char *s = k->s;
    int n = 0, i = 1;
    for (u32 c; n < 11 && (c = text[n]); n++)
        s[n] = (char)(c == 0x266Fu ? '#' : c == 0x266Du ? 'b' : c < 32u || c > 126u ? '?' : c);
    s[n] = 0;
    k->major = -1; k->minor = 0;
    int first = s[0] | 32;
    k->wheel = first >= '0' && first <= '9';
    if (k->wheel) {                                             /* 1A .. 12B, 08A: fifths, from 8B = C */
        int hour = first - '0';
        if (s[1] >= '0' && s[1] <= '9') hour = hour * 10 + s[i++] - '0';
        int side = s[i] | 32;
        if (hour && hour <= 12 && (side == 'a' || side == 'b') && !s[i + 1]) {
            k->minor = side == 'a';
            k->major = (hour + 4) * 7 % 12;
        }
    } else if (first >= 'a' && first <= 'g') {                  /* Am, F#m, Bb, "C min", "D maj" */
        int note = white[first - 'a'] + 12;
        if (s[i] == '#') note++, i++;
        else if (s[i] == 'b') note--, i++;
        if (s[i] == ' ') i++;
        int m = s[i] | 32, a = m == 'm' ? s[i + 1] | 32 : 0;
        k->minor = a == 'i' || (s[i] == 'm' && a != 'a');
        if (!s[i] || (m == 'm' && (a == 32 || a == 'a' || a == 'i'))) k->major = (note + 3 * k->minor) % 12;
    }
}

/* The keys that go with the loaded track's: the same, its relative, one fifth up or down. The firmware says so itself, but by the
 * tempo master, and a player that is alone and has never been one has none. Then we say it, by the same rule */
static struct { u32 source, id, count; int major, minor; } loaded = {.major = -1};      /* that track's key, asked for by facts.c. count: goes up when it is another one */
static int goes_with(u32 theirs, const volatile u16 *text)      /* theirs: what the firmware says */
{
    tone_t k;
    if (loaded.major < 0 || R32(MASTER) || !R32(TRACKID)) return theirs != 0;
    key_read(text, &k);
    if (k.major < 0) return theirs != 0;
    int apart = (k.major - loaded.major + 12) % 12;
    return !apart || (k.minor == loaded.minor && (apart == 7 || apart == 5));
}

static char *semitones(char *o, int n)
{
    if (n) *o++ = n < 0 ? '-' : '+';
    if (n < 0) n = -n;
    if (n > 9) *o++ = '1';
    *o++ = (char)('0' + n % 10);
    return o;
}

/* by: so many semitones higher. What is no key is copied as it is. Returns the end */
static char *key_text(const volatile u16 *text, char *o, u32 how, int by)
{
    static const char names[12][3] = {"C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"};      /* rekordbox's choice */
    tone_t k;
    key_read(text, &k);
    if (k.major < 0 || (how == KEY_AUTO && !by)) {
        for (const char *c = k.s; *c; ) *o++ = *c++;
    } else {
        int major = (k.major + by + 12) % 12;
        if (how == KEY_NOTE || (how == KEY_AUTO && !k.wheel)) {
            for (const char *c = names[(major + 9 * k.minor) % 12]; *c; ) *o++ = *c++;
            if (k.minor) *o++ = 'm';
        } else {
            int hour = (major * 7 + 7) % 12 + 1;
            if (hour > 9) *o++ = '1';
            *o++ = (char)('0' + hour % 10);
            *o++ = k.minor ? 'A' : 'B';
        }
    }
    if (by) { if (k.s[0]) *o++ = ' '; o = semitones(o, by); }
    return o;
}
