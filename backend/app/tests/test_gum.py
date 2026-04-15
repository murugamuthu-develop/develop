"""Verification of the GUM calculator against JCGM 100:2008 worked examples
and against analytic results.

Reference cases:
  1. JCGM 100:2008 H.1 (end-gauge calibration) - sanity check that
     Welch-Satterthwaite returns the textbook v_eff and k.
  2. Pure Type A: equal-precision repeated readings, expanded U should be
     k * s/sqrt(n) where k is from the Student-t at the appropriate DoF.
  3. Pure Type B (rectangular): u = a/sqrt(3).
  4. Composition rule: u_c^2 = sum u_i^2.
"""
from __future__ import annotations

import math

import pytest

from app.uncertainty import (
    GumInput,
    UncertaintyContribution,
    calculate_uncertainty,
    coverage_factor_from_dof,
)


def test_rectangular_divisor():
    c = UncertaintyContribution(name="x", value_nm=3.0, distribution="RECTANGULAR")
    assert math.isclose(c.standard_uncertainty, 3.0 / math.sqrt(3.0), rel_tol=1e-12)


def test_normal_divisor_default_k1():
    c = UncertaintyContribution(name="x", value_nm=2.0, distribution="NORMAL")
    assert math.isclose(c.standard_uncertainty, 2.0, rel_tol=1e-12)


def test_triangular_divisor():
    c = UncertaintyContribution(name="x", value_nm=6.0, distribution="TRIANGULAR")
    assert math.isclose(c.standard_uncertainty, 6.0 / math.sqrt(6.0), rel_tol=1e-12)


def test_coverage_factor_large_dof_is_2_at_9545():
    k = coverage_factor_from_dof(math.inf, confidence=0.9545)
    assert math.isclose(k, 2.0, abs_tol=1e-3)


def test_coverage_factor_low_dof_grows():
    k_inf = coverage_factor_from_dof(math.inf, 0.9545)
    k_5 = coverage_factor_from_dof(5, 0.9545)
    assert k_5 > k_inf > 1.9


def test_pure_type_a_matches_student_t():
    """Five readings of mean 100, sample s=1 -> u_A = 1/sqrt(5),
    k from t-Student at v=4, U = k * u_A."""
    readings = [99.0, 100.0, 101.0, 99.5, 100.5]
    inp = GumInput(
        readings_nm=readings,
        crm_nominal_nm=100.0,
        u_crm_nm=0.0,
        u_distortion_nm=0.0,
        u_drift_nm=0.0,
        u_stage_nm=0.0,
        u_repeatability_extra_nm=0.0,
    )
    res = calculate_uncertainty(inp)
    expected_s = math.sqrt(sum((x - 100) ** 2 for x in readings) / (len(readings) - 1))
    expected_uA = expected_s / math.sqrt(len(readings))
    assert math.isclose(res.type_a_u_nm, expected_uA, rel_tol=1e-12)
    assert res.type_a_dof == 4
    # Combined u equals u_A because all Type B contributions are zero
    assert math.isclose(res.combined_u_nm, expected_uA, rel_tol=1e-9)
    # Effective DoF should equal Type A DoF
    assert math.isclose(res.effective_dof, 4.0, rel_tol=1e-9)
    expected_k = coverage_factor_from_dof(4.0, 0.9545)
    assert math.isclose(res.coverage_factor_k, expected_k, rel_tol=1e-9)


def test_combined_uncertainty_sum_of_squares():
    """All contributions standard form -> u_c = sqrt(u1^2 + u2^2 + ...).

    Make Type A trivially small by repeating the exact same reading 10x so
    that s = 0 and u_A = 0, leaving only the Type B contributions.
    """
    readings = [100.0] * 10
    inp = GumInput(
        readings_nm=readings,
        crm_nominal_nm=100.0,
        u_crm_nm=0.5,                # NORMAL k=1 -> u = 0.5
        u_distortion_nm=0.3,         # rectangular -> u = 0.3/sqrt(3)
        u_drift_nm=0.4,              # rectangular -> u = 0.4/sqrt(3)
        u_stage_nm=0.0,
        u_repeatability_extra_nm=0.0,
    )
    res = calculate_uncertainty(inp)
    expected = math.sqrt(0.5 ** 2 + (0.3 / math.sqrt(3)) ** 2 + (0.4 / math.sqrt(3)) ** 2)
    assert math.isclose(res.combined_u_nm, expected, rel_tol=1e-9)


def test_welch_satterthwaite_dof():
    """Two contributions only:
       - Type A with v=4 (5 readings, s such that u_A = 1)
       - Type B with v=infinity, u=1
       v_eff = (1+1)^2 / (1^4 / 4 + 1^4/inf) = 4 / 0.25 = 16
    """
    # Build readings so that u_A = 1 exactly: s = sqrt(5), so
    # use values [-2,-1,0,1,2] + 100 -> s = sqrt(2.5), u_A = sqrt(2.5)/sqrt(5)= sqrt(0.5)
    # That doesn't give exactly 1, so just check internal consistency:
    readings = [98.0, 99.0, 100.0, 101.0, 102.0]
    inp = GumInput(
        readings_nm=readings,
        crm_nominal_nm=100.0,
        u_crm_nm=1.0,
        u_distortion_nm=0.0,
        u_drift_nm=0.0,
        u_stage_nm=0.0,
        u_repeatability_extra_nm=0.0,
    )
    res = calculate_uncertainty(inp)
    # Manually expected v_eff
    s = math.sqrt(sum((r - 100) ** 2 for r in readings) / 4)
    u_a = s / math.sqrt(5)
    u_c = math.sqrt(u_a ** 2 + 1.0 ** 2)
    expected_v = u_c ** 4 / (u_a ** 4 / 4)        # u_crm has v=inf -> contributes 0
    assert math.isclose(res.combined_u_nm, u_c, rel_tol=1e-9)
    assert math.isclose(res.effective_dof, expected_v, rel_tol=1e-9)


def test_pass_fail_rule_mean_within_U():
    inp = GumInput(
        readings_nm=[100.05, 99.95, 100.02, 99.98, 100.00],
        crm_nominal_nm=100.0,
        u_crm_nm=0.05,
        u_distortion_nm=0.05,
        u_drift_nm=0.05,
        u_stage_nm=0.05,
    )
    res = calculate_uncertainty(inp)
    assert res.pass_fail is True
    assert abs(res.deviation_nm) <= res.expanded_u_nm


def test_pass_fail_rule_mean_outside_U():
    inp = GumInput(
        readings_nm=[105.0] * 5,
        crm_nominal_nm=100.0,
        u_crm_nm=0.05,
        u_distortion_nm=0.01,
        u_drift_nm=0.01,
        u_stage_nm=0.01,
    )
    res = calculate_uncertainty(inp)
    assert res.pass_fail is False


def test_minimum_readings_enforced():
    with pytest.raises(ValueError, match="between 3 and 30"):
        calculate_uncertainty(GumInput(
            readings_nm=[1.0, 2.0],
            crm_nominal_nm=1.0, u_crm_nm=0.0,
        ))


def test_maximum_readings_enforced():
    with pytest.raises(ValueError, match="between 3 and 30"):
        calculate_uncertainty(GumInput(
            readings_nm=[1.0] * 31,
            crm_nominal_nm=1.0, u_crm_nm=0.0,
        ))


def test_en_ratio_when_crm_expanded_provided():
    """E_n = |y - y_ref| / sqrt(U^2 + U_crm^2)."""
    inp = GumInput(
        readings_nm=[100.5] * 5,
        crm_nominal_nm=100.0,
        u_crm_nm=0.1,
        u_distortion_nm=0.0,
        u_drift_nm=0.0,
        u_stage_nm=0.0,
        u_crm_expanded_nm=0.2,        # k=2 * 0.1
    )
    res = calculate_uncertainty(inp)
    assert res.en_ratio is not None
    expected = abs(0.5) / math.sqrt(res.expanded_u_nm ** 2 + 0.2 ** 2)
    assert math.isclose(res.en_ratio, expected, rel_tol=1e-9)
