#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Paired estimates from log ratios."""
from math import atan, cos, expm1, log, pi, sin, sqrt
from statistics import mean, stdev


def t_quantile(p, df):
    """t CDF via t = sqrt(df) * tan(theta), integral of cos^(df-1)."""
    assert 0.5 < p < 1 and df >= 1

    def integral(theta):
        a, b = theta, sin(theta)
        if df == 1:
            return a
        for k in range(2, df):
            a, b = b, (sin(theta)*cos(theta)**(k-1) + (k-1)*a)/k
        return b

    target = (2*p - 1) * integral(pi/2)
    a, b = 0.0, 1000.0
    for _ in range(60):
        t = (a+b)/2
        if integral(atan(t/sqrt(df))) < target:
            a = t
        else:
            b = t
    return (a+b)/2


def interval(xs):
    n = len(xs)
    mu, se = mean(xs), stdev(xs)/sqrt(n)
    z = t_quantile(.975, n-1)
    low = t_quantile(.95, n-1)
    return [100*expm1(x) for x in (mu, mu-z*se, mu+z*se, mu-low*se)]


if __name__ == "__main__":
    assert abs(t_quantile(.975, 1) - 12.7062047) < 1e-6
    assert abs(t_quantile(.975, 27) - 2.0518305) < 1e-6
    assert abs(t_quantile(.95, 13) - 1.7709334) < 1e-6
    assert abs(t_quantile(.975, 2) - 4.3026527) < 1e-6
    assert all(abs(x-25) < 1e-10 for x in interval([log(1.25)]*28))
    assert all(abs(x+10) < 1e-10 for x in interval([log(.9)]*12))
    print("t quantiles and throughput direction ok")
