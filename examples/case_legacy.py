# The "legacy" implementation of examples/case.ax, with realistic bugs planted.
# `python3 tools/equivtest.py examples/case.ax examples/case_legacy.py` reports each divergence,
# proving the Axon rewrite fixed exactly these bugs.

def ref_is_leap(year):
    return year % 4 == 0  # BUG: misses the century/400 rule (1900, 2100 are not leap years)


def ref_parse_int(s):
    if s == "":
        return ("Some", [0])  # BUG: empty string parsed as 0 instead of None (sentinel)
    try:
        return ("Some", [int(s)])
    except ValueError:
        return ("None", [])


def ref_valid_day(month, day):
    return 1 <= month <= 12 and 1 <= day <= 30  # BUG: rejects day 31