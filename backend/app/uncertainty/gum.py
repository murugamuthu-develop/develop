"""GUM (JCGM 100:2008) uncertainty calculator for FESEM magnification.

Implements:
    - Type A:  Experimental standard deviation of the mean,  s(x_bar) = s/sqrt(n)
               with degrees of freedom v = n - 1   (GUM 4.2)
    - Type B:  Pre-evaluated standard uncertainties from the CRM certificate
               and from instrument-specific influences (distortion, drift,
               stage error, repeatability beyond Type A, ...).
               Each contribution carries an assumed probability distribution
               that determines the divisor used to convert a half-width to a
               standard uncertainty (GUM 4.3 / Tables in F.2):
                   * NORMAL       -> divisor = k (default k=2 for U)
                   * RECTANGULAR  -> divisor = sqrt(3)
                   * TRIANGULAR   -> divisor = sqrt(6)
                   * U_SHAPED     -> divisor = sqrt(2)
    - Combination using the law of propagation of uncertainty for
      uncorrelated quantities with unit sensitivity coefficients
      (GUM 5.1.2):  u_c^2 = sum( c_i^2 * u_i^2 )
    - Effective degrees of freedom via Welch-Satterthwaite (GUM G.4):
          v_eff = u_c^4 / sum( u_i^4 / v_i )
    - Coverage factor k from Student's t at 95.45 % using v_eff (GUM G.6).
    - Expanded uncertainty   U = k * u_c                       (GUM 6.2.1)
    - Conformity:   |y - y_ref| <= U                           (ISO 17025 §7.8.6)
    - E_n number for inter-laboratory consistency:
          E_n = |y - y_ref| / sqrt(U^2 + U_ref^2)              (ISO 13528)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from scipy import stats

# Distribution divisors converting "half-width / k" to standard uncertainty.
DIVISORS: dict[str, float] = {
    "NORMAL": 1.0,            # value already a standard uncertainty (k=1)
    "RECTANGULAR": math.sqrt(3.0),
    "TRIANGULAR": math.sqrt(6.0),
    "U_SHAPED": math.sqrt(2.0),
}

# Default (assumed-large) DoF for Type B contributions when not specified.
DEFAULT_TYPE_B_DOF: float = math.inf


@dataclass(frozen=True)
class UncertaintyContribution:
    """One row in the uncertainty budget."""
    name: str
    value_nm: float                 # half-width or stated standard uncertainty
    distribution: Literal["NORMAL", "RECTANGULAR", "TRIANGULAR", "U_SHAPED"] = "NORMAL"
    sensitivity: float = 1.0        # c_i (GUM 5.1.3)
    dof: float = DEFAULT_TYPE_B_DOF
    source: str = "Type B"

    @property
    def standard_uncertainty(self) -> float:
        """u_i = (c_i * value) / divisor."""
        divisor = DIVISORS[self.distribution]
        return abs(self.sensitivity) * self.value_nm / divisor


@dataclass
class GumInput:
    """Input for the GUM calculation along a single axis."""
    readings_nm: list[float]                              # 3 .. 30
    crm_nominal_nm: float                                 # certified value
    u_crm_nm: float                                       # k=1 from cert
    u_crm_dof: float = DEFAULT_TYPE_B_DOF
    u_distortion_nm: float = 0.0
    u_drift_nm: float = 0.0
    u_stage_nm: float = 0.0
    u_repeatability_extra_nm: float = 0.0                 # if a separate study
    extra: list[UncertaintyContribution] = field(default_factory=list)
    confidence_level: float = 0.9545                      # → k≈2 for large dof
    # CRM expanded U (for E_n number); if known we use the CRM cert value.
    u_crm_expanded_nm: float | None = None
    crm_coverage_factor: float = 2.0


@dataclass
class GumResult:
    """Full uncertainty budget output."""
    n_readings: int
    mean_nm: float
    sample_stddev_nm: float
    type_a_u_nm: float
    type_a_dof: int

    contributions: list[UncertaintyContribution]

    combined_u_nm: float
    effective_dof: float
    coverage_factor_k: float
    expanded_u_nm: float
    relative_expanded_u: float          # U / mean (dimensionless)

    deviation_nm: float                 # mean - crm_nominal
    en_ratio: float | None
    pass_fail: bool

    def as_dict(self) -> dict:
        return {
            "n_readings": self.n_readings,
            "mean_nm": self.mean_nm,
            "sample_stddev_nm": self.sample_stddev_nm,
            "type_a_u_nm": self.type_a_u_nm,
            "type_a_dof": self.type_a_dof,
            "contributions": [
                {
                    "name": c.name,
                    "value_nm": c.value_nm,
                    "distribution": c.distribution,
                    "sensitivity": c.sensitivity,
                    "dof": c.dof if math.isfinite(c.dof) else None,
                    "source": c.source,
                    "standard_uncertainty_nm": c.standard_uncertainty,
                }
                for c in self.contributions
            ],
            "combined_u_nm": self.combined_u_nm,
            "effective_dof": self.effective_dof,
            "coverage_factor_k": self.coverage_factor_k,
            "expanded_u_nm": self.expanded_u_nm,
            "relative_expanded_u": self.relative_expanded_u,
            "deviation_nm": self.deviation_nm,
            "en_ratio": self.en_ratio,
            "pass_fail": self.pass_fail,
        }


# ---------------------------------------------------------------------------
#  Public API
# ---------------------------------------------------------------------------
def coverage_factor_from_dof(v_eff: float, confidence: float = 0.9545) -> float:
    """Return Student-t k for two-sided confidence at given effective DoF.

    For v_eff -> inf this collapses to the normal-distribution k:
        95.00 %  -> 1.960
        95.45 %  -> 2.000
        99.00 %  -> 2.576
        99.73 %  -> 3.000
    """
    if not math.isfinite(v_eff):
        # Use normal distribution
        return float(stats.norm.ppf(0.5 + confidence / 2.0))
    if v_eff < 1:
        v_eff = 1.0
    return float(stats.t.ppf(0.5 + confidence / 2.0, df=v_eff))


def calculate_uncertainty(inp: GumInput) -> GumResult:
    """Run the full GUM calculation for one axis."""
    n = len(inp.readings_nm)
    if n < 3 or n > 30:
        raise ValueError(
            f"Number of readings must be between 3 and 30 (GUM Type A). Got {n}."
        )
    if inp.u_crm_nm < 0:
        raise ValueError("u_crm_nm must be >= 0")

    arr = np.asarray(inp.readings_nm, dtype=float)
    mean = float(arr.mean())

    # Sample standard deviation (ddof=1) - GUM 4.2.2 eq. (4)
    s = float(arr.std(ddof=1))

    # Standard uncertainty of the mean - GUM 4.2.3 eq. (5)
    type_a_u = s / math.sqrt(n)
    type_a_dof = n - 1

    contributions: list[UncertaintyContribution] = [
        UncertaintyContribution(
            name="Type A repeatability of mean",
            value_nm=type_a_u,
            distribution="NORMAL",
            dof=float(type_a_dof),
            source="Type A",
        ),
        UncertaintyContribution(
            name="CRM certified standard uncertainty",
            value_nm=inp.u_crm_nm,
            distribution="NORMAL",
            dof=inp.u_crm_dof,
            source="Type B",
        ),
    ]

    # Standard Type B contributions taken as half-width values with rectangular
    # distribution (GUM F.2.2.1) - the conservative assumption when only the
    # bound is known.
    standard_type_b = [
        ("Image distortion", inp.u_distortion_nm),
        ("Beam / specimen drift", inp.u_drift_nm),
        ("Stage positioning error", inp.u_stage_nm),
        ("Additional repeatability study", inp.u_repeatability_extra_nm),
    ]
    for name, half_width in standard_type_b:
        if half_width is None or half_width < 0:
            raise ValueError(f"Contribution '{name}' must be >= 0")
        contributions.append(
            UncertaintyContribution(
                name=name,
                value_nm=half_width,
                distribution="RECTANGULAR",
                dof=DEFAULT_TYPE_B_DOF,
                source="Type B",
            )
        )

    contributions.extend(inp.extra)

    # Combined standard uncertainty - GUM 5.1.2 (independent inputs, c_i absorbed)
    u_components = np.array([c.standard_uncertainty for c in contributions])
    if np.any(u_components < 0):
        raise ValueError("Negative component uncertainty encountered")
    u_c = float(math.sqrt(float((u_components ** 2).sum())))

    # Welch-Satterthwaite effective DoF - GUM G.4.1 eq. (G.2b)
    if u_c == 0:
        v_eff = math.inf
    else:
        denom = 0.0
        for c, u_i in zip(contributions, u_components, strict=True):
            if u_i == 0:
                continue
            v_i = c.dof if c.dof > 0 else 1.0
            if not math.isfinite(v_i):
                continue                                        # contributes 0
            denom += (u_i ** 4) / v_i
        v_eff = (u_c ** 4) / denom if denom > 0 else math.inf

    k = coverage_factor_from_dof(v_eff, inp.confidence_level)
    U = k * u_c

    deviation = mean - inp.crm_nominal_nm

    # E_n number (ISO 13528 §9.5)
    en: float | None = None
    if inp.u_crm_expanded_nm is not None and inp.u_crm_expanded_nm > 0:
        en = abs(deviation) / math.sqrt(U ** 2 + inp.u_crm_expanded_nm ** 2)

    # Conformity decision (ISO 17025 §7.8.6.2 - simple acceptance)
    passed = abs(deviation) <= U

    rel_U = U / mean if mean != 0 else 0.0

    return GumResult(
        n_readings=n,
        mean_nm=mean,
        sample_stddev_nm=s,
        type_a_u_nm=type_a_u,
        type_a_dof=type_a_dof,
        contributions=contributions,
        combined_u_nm=u_c,
        effective_dof=v_eff if math.isfinite(v_eff) else 1e9,
        coverage_factor_k=k,
        expanded_u_nm=U,
        relative_expanded_u=rel_U,
        deviation_nm=deviation,
        en_ratio=en,
        pass_fail=passed,
    )
