/* wf.h: the WATERFALL system calls a C program may use, and a small line printer.
   ORIGINAL, written in 2026. Not Cray software. */
extern long wfwrite (long *words, long n);
extern long wfopen (long name);
extern long wfclose (long handle);
extern long wfread (long handle, long *words, long n);
extern long wfput (long handle, long *words, long n);

static long line[10];           /* one console line, eight characters to a word */
static long pos;

static void putch (long c) { char *p = (char *) line; p[pos++] = c; }
static void flush (void)
{
    char *p = (char *) line;
    long n = (pos + 7) / 8;
    while (pos < n * 8) p[pos++] = 0;
    wfwrite (line, n);
    pos = 0;
}
static void put (char *s) { while (*s) putch (*s++); }
static void putnum (long v)
{
    char d[24];
    long n = 0;
    if (v == 0) d[n++] = '0';
    while (v > 0) { d[n++] = '0' + v % 10; v = v / 10; }
    while (n > 0) putch (d[--n]);
}
