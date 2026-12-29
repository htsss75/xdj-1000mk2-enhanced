/* why.c -- the firmware's messages about a track that does not load, and about its emergency loop, with the reason in plain
 * words under them (part of ui.c). The other messages, such as SYNC ON, stay the firmware's own picture.
 *
 * The firmware puts a message together in one place before it draws it, and it stays there. It is read only when its picture
 * is on the screen. Which trouble brings which number was tried out: a file that is gone gives 8302, one that is damaged or
 * empty 8305. */
#define SENTENCE 0x0E2E2DF0u        /* the text, two bytes a letter */

static const struct { u32 code; char why[60]; } reasons[] = {       /* 392 pixels are there for them, next to the lists */
    {0, "The stick is gone: this loop plays until you load a track"},
    {8302, "The file is no longer on the stick, or cannot be read"},
    {8303, "The file is no longer on the stick, or cannot be read"},
    {8304, "The file is damaged, above 48 kHz, or of an unknown kind"},
    {8305, "The file is damaged, above 48 kHz, or of an unknown kind"},
    {8306, "The file is no longer on the stick"},
    {8307, "The stick does not answer: take it out and put it back"},
    {8309, "The other player does not answer: check the cable"},
};

static u32 why(void)                    /* 1 = nothing to add, or 2 + the reason's place */
{
    u32 code = 0, c;
    if (R16(SENTENCE) != 'E') return 1;
    if (R16(SENTENCE + 2u) == '-') for (u32 i = 2; i < 6u; i++) code = code * 10u + (u16)(R16(SENTENCE + 2u * i) - '0');
    else if (R16(SENTENCE + 2u) != 'M' || R16(SENTENCE + 20u) != 'L') return 1;         /* EMERGENCY LOOP */
    c = R16(SENTENCE + 18u);
    if (code == 8307u && c != 'S' && c != 'E') return 1;    /* USB ACCESS ERROR, DEVICE NO RESPONSE; not that a hub is no use, or the device */
    for (u32 i = 0; i < sizeof reasons / sizeof *reasons; i++) if (reasons[i].code == code) return 2u + i;
    return 1;
}

static void tell(u32 which)             /* where the firmware's picture would be */
{
    char s[60];
    u32 n = 0, c;
    int x0 = MSG_X, x1 = MSG_X + MSG_W, y = Y0 + 14;
    for (; n < 40u && (c = R16(SENTENCE + 2u * n)) != 0 && c != '('; n++) s[n] = c < 127u ? (char)c : '?';      /* a number of its own follows */
    s[n] = 0;
    say(lists()->letters, 1, (x0 + x1) / 2, y + 17, x0, y, x1, y + 23, SOON, 0, s);
    *add_text(s, reasons[which - 2u].why) = 0;
    say(lists()->heads, 1, (x0 + x1) / 2, y + 37, x0, y + 23, x1, y + 43, 0xFFFFu, 0, s);
}
