/* key.c -- the track's key, written the way the DJ reads it.
 *
 * rekordbox puts on the stick what its user chose there: "F#m" or "11A". The
 * firmware shows that as it is. Here it can be turned into the other one. */
#define KEY_AUTO  0u                /* as on the stick */
#define KEY_NOTE  1u                /* F#m */
#define KEY_WHEEL 2u                /* 11A */

/* text: UTF-16. What is no key is copied as it is, up to 11 letters. Returns the end */
static char *key_text(const volatile u16 *text, char *o, u32 how)
{
    static const char names[12][3] = {"C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"};      /* rekordbox's choice */
    static const u8 white[7] = {9, 11, 0, 2, 4, 5, 7};          /* A..G, in semitones from C */
    char s[12];
    int n = 0, i = 1, major = -1, minor = 0;                    /* major: the note of the major key with the same signature */
    for (u32 c; n < 11 && (c = text[n]); n++)
        s[n] = (char)(c == 0x266Fu ? '#' : c == 0x266Du ? 'b' : c < 32u || c > 126u ? '?' : c);
    s[n] = 0;
    int first = how == KEY_AUTO ? 0 : s[0] | 32;
    if (first >= '0' && first <= '9') {                  /* 1A .. 12B, 08A: fifths, from 8B = C */
        int hour = first - '0';
        if (s[1] >= '0' && s[1] <= '9') hour = hour * 10 + s[i++] - '0';
        int side = s[i] | 32;
        if (hour && hour <= 12 && (side == 'a' || side == 'b') && !s[i + 1]) {
            minor = side == 'a';
            major = (hour + 4) * 7 % 12;
        }
    } else if (first >= 'a' && first <= 'g') {                  /* Am, F#m, Bb, "C min", "D maj" */
        int note = white[first - 'a'] + 12;
        if (s[i] == '#') note++, i++;
        else if (s[i] == 'b') note--, i++;
        if (s[i] == ' ') i++;
        int m = s[i] | 32, a = m == 'm' ? s[i + 1] | 32 : 0;
        minor = a == 'i' || (s[i] == 'm' && a != 'a');
        if (!s[i] || (m == 'm' && (a == 32 || a == 'a' || a == 'i'))) major = (note + 3 * minor) % 12;
    }
    if (major < 0) {
        for (i = 0; s[i]; i++) *o++ = s[i];
    } else if (how == KEY_NOTE) {
        for (const char *c = names[(major + 9 * minor) % 12]; *c; ) *o++ = *c++;
        if (minor) *o++ = 'm';
    } else {
        int hour = (major * 7 + 7) % 12 + 1;
        if (hour > 9) *o++ = '1';
        *o++ = (char)('0' + hour % 10);
        *o++ = minor ? 'A' : 'B';
    }
    return o;
}
