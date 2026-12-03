// ToDo R8 (v0.73): a test with a WRONG expected code must fail with a clear message, never pass.
// The gate asserts `test` reports {"expected": "E_ENSURES", "got": "a value (no error)"}.
module wrong_fails

test wrong_ensures fails E_ENSURES: 1 + 1
