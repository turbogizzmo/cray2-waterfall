/* PRIMES: the primes below 100, by a sieve. A C program for the WATERFALL kernel.
   ORIGINAL, written in 2026. Not Cray software, and not compiled by any
   Cray compiler: see waterfall/c/README.md for how it becomes CRAY-2 instructions. */
#include "wf.h"

static char sieve[100];

int main (void)
{
    long i, j, count = 0;
    put ("\r\nPRIMES, a C program: the primes below 100\r\n"); flush ();
    for (i = 2; i < 100; i++) {
        if (sieve[i]) continue;
        count++;
        putnum (i); putch (' ');
        if (pos > 56) { put ("\r\n"); flush (); }
        for (j = i * i; j < 100; j += i) sieve[j] = 1;
    }
    put ("\r\n"); flush ();
    put ("PRIMES: "); putnum (count); put (" primes found.\r\n"); flush ();
    return 0;
}
