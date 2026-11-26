/* Same workload as main.rs and bench_axon.py: insertion-sort N values, then M binary searches. */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static void insertion_sort(long *a, long n) {
    for (long i = 1; i < n; i++) {
        long x = a[i], j = i - 1;
        while (j >= 0 && a[j] > x) { a[j + 1] = a[j]; j--; }
        a[j + 1] = x;
    }
}

static long bsearch_int(const long *a, long n, long key) {
    long lo = 0, hi = n;
    while (lo < hi) {
        long mid = lo + (hi - lo) / 2;
        if (a[mid] == key) return mid;
        if (a[mid] < key) lo = mid + 1; else hi = mid;
    }
    return -1;
}

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }

int main(int argc, char **argv) {
    long n = argc > 1 ? atol(argv[1]) : 5000, m = argc > 2 ? atol(argv[2]) : 1000000;
    long *a = malloc(sizeof(long) * n);
    for (long i = 0; i < n; i++) a[i] = (i * 7919) % 10007;
    double t0 = now();
    insertion_sort(a, n);
    double t1 = now();
    long hits = 0;
    for (long k = 0; k < m; k++) if (bsearch_int(a, n, (k * 31) % 10007) >= 0) hits++;
    double t2 = now();
    printf("{\"impl\": \"c -O2\", \"n\": %ld, \"m\": %ld, \"sort_s\": %.4f, \"search_s\": %.4f, \"hits\": %ld}\n",
           n, m, t1 - t0, t2 - t1, hits);
    free(a);
    return 0;
}
