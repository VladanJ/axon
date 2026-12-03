// The stdlib split across three imported modules (ToDo P1-3, v0.65). The functions moved here
// from examples/stdlib.axs unchanged; this module imports them and keeps all 24 unit tests,
// calling them qualified.
module stdlib_main

import lists
import strings
import numbers


// ---- tests (the original 24, now through qualified calls)

test rev: lists.reverse([1, 2, 3]) == [3, 2, 1]

test rev_str: lists.reverse(["a", "b"]) == ["b", "a"]

test rev_nested: lists.reverse([[1], [2]]) == [[2], [1]]

test append: lists.append([1, 2], [3]) == [1, 2, 3]

test dedup: lists.dedup([1, 2, 1, 3]) == [1, 2, 3]

test take_drop: lists.take([1, 2, 3], 2) == [1, 2] && lists.drop([1, 2, 3], 2) == [3]

test last_init: lists.last([1, 2, 3]) == 3 && lists.init([1, 2, 3]) == [1, 2]

test flatten: lists.flatten([[1, 2], [3], []]) == [1, 2, 3]

test replicate: lists.replicate(7, 3) == [7, 7, 7]

test intersperse: lists.intersperse([1, 2, 3], 0) == [1, 0, 2, 0, 3]

test sort: lists.sort([3, 1, 2]) == [1, 2, 3]

test merge: lists.merge([1, 3], [2, 4]) == [1, 2, 3, 4]

test max2: lists.max2(3, 7) == 7 && lists.max2("a", "b") == "b"

test sorted: lists.is_sorted([1, 2, 3]) && !lists.is_sorted([3, 1])

test contains: strings.contains("hello", "ell") && !strings.contains("hello", "xyz")

test count_sub: strings.count_sub("banana", "an") == 2

test replace: strings.replace("a-b-c", "-", "+") == "a+b+c"

test split_join: strings.split_on("a,b,c", ",") == ["a", "b", "c"]

test palindrome: strings.is_palindrome("radar") && !strings.is_palindrome("hello")

test gcd: numbers.gcd(12, 18) == 6

test lcm: numbers.lcm(4, 6) == 12

test factorial: numbers.factorial(5) == 120

test primes: numbers.primes_up_to(10) == [7, 5, 3, 2]

test collatz: numbers.collatz_steps(6) == 8

// v0.79 (ToDo P1-4 part 2): the higher-order list functions, with lambdas and function values
test keep_if: lists.keep_if([1, 2, 3, 4], |x| x % 2 == 0) == [2, 4]

test reduce: lists.reduce([3, 9, 4], |a, b| a + b) == 16 && lists.max([3, 9, 4]) == 9 && lists.min(["b", "a"]) == "a"

test member_count_remove: lists.member([1, 2], 2) && lists.count([1, 2, 1], 1) == 2 && lists.remove([1, 2, 1], 1) == [2]
