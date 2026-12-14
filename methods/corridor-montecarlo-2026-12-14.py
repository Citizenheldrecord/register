#!/usr/bin/env python3
# Citizen Held Record: methods file for "Financed Twice, or Failed" (Substack, 14 December 2026).
# Author and owner of this model: Barry Sharp (Sovereign Realism, @BarryESharp).
# Code logic published as supplied by Barry on 14 December 2026 (some of his comments were trimmed before the file reached the desk); this header was added by the desk.
# The gate probabilities below are Barry's judgement inputs, not figures taken from the register.
# Run: python3 corridor-montecarlo-2026-12-14.py   (numpy; seed 42; 10,000 simulations per scenario)
# Outputs when run (numpy 2.5.5, 14 December 2026):
#   Status quo: probability title map shrinks sufficiently 24.1%; corridor financed twice by 1 Jan 2027 2.9%
#   Option B:   probability title map shrinks sufficiently 54.2%; corridor financed twice by 1 Jan 2027 32.0%
# Distributions under stated assumptions, not forecasts. The binary register stays the record.
"""
Monte Carlo simulation for the Citizen Held Record master capacity test.
Coupled model: probability a corridor is financed twice by 1 Jan 2027,
with title-map shrinkage as a correlated input.

Transparent parameters based on register patterns (scored PASS/FAILED ratios,
blocking layers, process vs capacity sequencing).

Runs status-quo (process institutionalism) vs Option B (statutory clocks + finality).
"""

import numpy as np
from collections import Counter

np.random.seed(42)  # reproducible

N_SIMS = 10000

params_status_quo = {
    "p_title_finality": 0.25,
    "p_conditions_permit": 0.35,
    "p_first_signature": 0.40,
    "p_second_signature": 0.30,
    "boost_if_title": 1.4,
    "boost_if_permit": 1.3,
}

params_option_b = {
    "p_title_finality": 0.55,
    "p_conditions_permit": 0.60,
    "p_first_signature": 0.55,
    "p_second_signature": 0.50,
    "boost_if_title": 1.5,
    "boost_if_permit": 1.4,
}

def run_monte_carlo(params, n_sims=N_SIMS):
    results = []
    title_closes = 0
    full_closes = 0
    for _ in range(n_sims):
        title = np.random.binomial(1, params["p_title_finality"])
        title_closes += title
        p_permit = min(0.95, params["p_conditions_permit"] * (params["boost_if_title"] if title else 1.0))
        permit = np.random.binomial(1, p_permit)
        p_first = min(0.95, params["p_first_signature"] * (params["boost_if_permit"] if permit else 1.0))
        first = np.random.binomial(1, p_first)
        base_second = params["p_second_signature"]
        if first:
            p_second = min(0.95, base_second * params["boost_if_permit"])
        else:
            p_second = base_second * 0.6
        if title:
            p_second = min(0.95, p_second * 1.2)
        second = np.random.binomial(1, p_second)
        full = title and permit and first and second
        full_closes += full
        results.append(full)
    p_full = full_closes / n_sims
    p_title = title_closes / n_sims
    return p_full, p_title, results

print("=== Citizen Held Record: Monte Carlo on Master Capacity Test ===")
print(f"Simulations: {N_SIMS} per scenario | Seed: 42\n")
print("--- Status Quo (process institutionalism) ---")
p_full_sq, p_title_sq, results_sq = run_monte_carlo(params_status_quo)
print(f"Probability title map shrinks sufficiently: {p_title_sq:.1%}")
print(f"Probability corridor financed twice by 1 Jan 2027: {p_full_sq:.1%}")
print("\n--- Option B (statutory clocks + finality clauses) ---")
p_full_b, p_title_b, results_b = run_monte_carlo(params_option_b)
print(f"Probability title map shrinks sufficiently: {p_title_b:.1%}")
print(f"Probability corridor financed twice by 1 Jan 2027: {p_full_b:.1%}")
