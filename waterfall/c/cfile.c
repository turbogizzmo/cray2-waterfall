/* CFILE: writes twelve squares to the file TABLE, reads them back and adds them up.
   A C program for the WATERFALL kernel, using its file calls. The file is in the kernel's
   memory-resident file store: words of common memory, not a disk.
   ORIGINAL, written in 2026. Not Cray software. */
#include "wf.h"

static long table[12], back[16];

static long name8 (char *s)
{
    long w = 0, i;
    for (i = 0; i < 8; i++) w = (w << 8) | (*s ? *s++ : ' ');
    return w;
}

int main (void)
{
    long h, i, n, sum = 0, bad = 0;
    for (i = 0; i < 12; i++) table[i] = i * i;
    h = wfopen (name8 ("TABLE"));
    if (h < 0) bad = 1;
    if (wfput (h, table, 12) != 12) bad = 1;
    if (wfclose (h) != 0) bad = 1;
    h = wfopen (name8 ("TABLE"));
    n = wfread (h, back, 16);
    if (n != 12) bad = 1;
    for (i = 0; i < n; i++) { sum += back[i]; if (back[i] != i * i) bad = 1; }
    if (wfread (h, back, 16) != 0) bad = 1;         /* the end of the file */
    if (wfclose (h) != 0) bad = 1;
    if (wfclose (h) != -1) bad = 1;                 /* a handle that is closed is refused */
    put ("\r\nCFILE, a C program: wrote 12 squares to the file TABLE,\r\n"); flush ();
    put ("read "); putnum (n); put (" back, and their sum is "); putnum (sum); put (".\r\n"); flush ();
    if (bad) { put ("CFILE: FAIL, a file call did not do what was expected.\r\n"); flush (); }
    return bad;
}
