// Real-number math and statistics, the first Float consumer (v0.53). Verified against Python's
// math and statistics modules.
module math_stats

fn abs_f(x: Float) -> Float { if x < 0.0 { neg(x) } else { x } }

// sqrt via Newton's method (x_{n+1} = (x_n + a/x_n) / 2), quadratic convergence.
fn sqrt(a: Float) -> Float
requires a >= 0.0 && a < 1e308
ensures result >= 0.0
{
    if a == 0.0 { 0.0 }
    else { newton(a, 1.0) }
}

fn newton(a: Float, guess: Float) -> Float {
    let next = (guess + a / guess) / 2.0
    if abs_f(next - guess) < 1e-15 { next }
    else { newton(a, next) }
}

fn sum(xs: List<Float>) -> Float {
    if xs.len() == 0 { 0.0 }
    else { xs[0] + sum(xs.slice(1, xs.len())) }
}

fn mean(xs: List<Float>) -> Float
requires xs.len() > 0
{ sum(xs) / to_float(xs.len()) }

// population variance (divide by n), matching statistics.pvariance
fn variance(xs: List<Float>) -> Float
requires xs.len() > 0
{ let m = mean(xs); sumsq(xs, m) / to_float(xs.len()) }

fn sumsq(xs: List<Float>, m: Float) -> Float {
    if xs.len() == 0 { 0.0 }
    else { (xs[0] - m) * (xs[0] - m) + sumsq(xs.slice(1, xs.len()), m) }
}

fn stddev(xs: List<Float>) -> Float
requires xs.len() > 0 && variance(xs) < 1e308
ensures result >= 0.0
{ sqrt(variance(xs)) }

test sqrt_4: sqrt(4.0) == 2.0
test sqrt_2: abs_f(sqrt(2.0) - 1.4142135623730951) < 1e-12
test mean_123: mean([1.0, 2.0, 3.0]) == 2.0
test variance_123: variance([1.0, 2.0, 3.0]) == 0.6666666666666666
test stddev_123: abs_f(stddev([1.0, 2.0, 3.0]) - 0.816496580927726) < 1e-12
test neg_abs: abs_f(-3.5) == 3.5

// Float min/max keep the first argument unless the second is strictly smaller / larger (Python's
// semantics), in compiled Rust too (v0.57): f64::min/max would drop the NaN and may pick either zero
fn nan_f() -> Float { let big = 1e308 * 10.0; big - big }
test min_nan_first: show(min(nan_f(), 1.0)) == "nan"
test min_nan_second: min(1.0, nan_f()) == 1.0
test max_zeros: show(max(0.0, -0.0)) + show(max(-0.0, 0.0)) == "0.0-0.0"
