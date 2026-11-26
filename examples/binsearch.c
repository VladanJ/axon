/* Reference: classic binary search + insertion sort in C. */
#include <stdio.h>

static void insertion_sort(int *a, int n) {
    for (int i = 1; i < n; i++) {
        int x = a[i], j = i - 1;
        while (j >= 0 && a[j] > x) { a[j + 1] = a[j]; j--; }
        a[j + 1] = x;
    }
}

/* Correct version: half-open [lo, hi), overflow-safe midpoint. */
static int bsearch_int(const int *a, int n, int key) {
    int lo = 0, hi = n;
    while (lo < hi) {
        int mid = lo + (hi - lo) / 2;
        if (a[mid] == key) return mid;
        if (a[mid] < key) lo = mid + 1; else hi = mid;
    }
    return -1;
}

/* Buggy version 1: closed-interval bound with half-open loop -> reads a[n]. */
static int bsearch_oob(const int *a, int n, int key) {
    int lo = 0, hi = n;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;           /* also the classic overflow bug */
        if (a[mid] == key) return mid;
        if (a[mid] < key) lo = mid + 1; else hi = mid - 1;
    }
    return -1;
}

/* Buggy version 2: lo = mid (missing +1) -> infinite loop when hi - lo == 1. */
static int bsearch_hang(const int *a, int n, int key) {
    int lo = 0, hi = n;
    while (lo < hi) {
        int mid = lo + (hi - lo) / 2;
        if (a[mid] == key) return mid;
        if (a[mid] < key) lo = mid; else hi = mid;
    }
    return -1;
}

int main(void) {
    int buf[6] = {9, 3, 7, 1, 5, 42};       /* buf[5] sits right after the 5-element array */
    insertion_sort(buf, 5);                 /* sort only the first 5: 1 3 5 7 9 */
    printf("bsearch(7)  = %d\n", bsearch_int(buf, 5, 7));
    printf("bsearch(4)  = %d\n", bsearch_int(buf, 5, 4));
    /* key 42 is NOT in the 5-element array, but the buggy search reads past the end: */
    printf("oob(42)     = %d   <- silently wrong (UB), no error\n", bsearch_oob(buf, 5, 42));
    (void)bsearch_hang;                     /* calling bsearch_hang(buf, 5, 9) never returns */
    return 0;
}
