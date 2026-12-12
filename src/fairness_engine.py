"""Core fairness metrics engine.

Metrics implemented are based on established fairness research and legal standards:

- Demographic Parity (Statistical Parity):
  Dwork et al., "Fairness through Awareness," ITCS 2012.
  Measures equal positive outcome rates across groups.

- Disparate Impact Ratio (Four-Fifths Rule):
  EEOC Uniform Guidelines on Employee Selection Procedures, 29 C.F.R. Part 1607 (1978).
  Griggs v. Duke Power Co., 401 U.S. 424 (1971).
  A selection rate ratio below 0.80 constitutes prima facie evidence of adverse impact.

- Equalized Odds:
  Hardt, Price & Srebro, "Equality of Opportunity in Supervised Learning," NeurIPS 2016.
  Requires equal true positive and false positive rates across groups.
  Ground truth here: GPA >= 2.0 (see _equalized_odds).

- Proxy Discrimination Detection (Point-Biserial Correlation):
  Pearson, K. (1909). "On a New Method of Determining Correlation."
  Datta, Tschantz & Datta, "Automated Experiments on Ad Privacy Settings," PoPETs 2015.
  Detects when neutral variables act as proxies for protected attributes.
"""
import math
import pandas as pd
import numpy as np


def _point_biserial(binary, continuous):
    """Point-biserial correlation (pure numpy, no scipy needed)."""
    n = len(binary)
    m1 = continuous[binary == 1].mean()
    m0 = continuous[binary == 0].mean()
    n1 = (binary == 1).sum()
    n0 = (binary == 0).sum()
    if n1 == 0 or n0 == 0:
        return 0.0, 1.0
    s = continuous.std(ddof=0)
    if s == 0:
        return 0.0, 1.0
    r = (m1 - m0) / s * math.sqrt(n1 * n0 / (n * n))
    # t-test for significance
    if abs(r) >= 1.0:
        return float(r), 0.0
    t = r * math.sqrt((n - 2) / (1 - r * r))
    # Approximate p-value using large-sample normal approximation
    p = 2 * math.exp(-0.717 * abs(t) - 0.416 * t * t) if abs(t) < 6 else 0.0
    return float(r), max(0.0, min(1.0, p))


class FairnessEngine:
    def __init__(self, df: pd.DataFrame, demo_col: str, outcome_col: str):
        self.df = df.copy()
        self.demo_col = demo_col
        self.outcome_col = outcome_col
        self.results = {}

    def compute_all(self):
        """Compute all fairness metrics."""
        self._ensure_binary_outcome()
        self.results['demographic_parity'] = self._demographic_parity()
        self.results['equalized_odds'] = self._equalized_odds()
        self.results['disparate_impact'] = self._disparate_impact()
        self.results['group_rates'] = self.group_rates().to_dict('records')
        return self.results

    def _ensure_binary_outcome(self):
        col = self.df[self.outcome_col]
        if pd.api.types.is_bool_dtype(col):
            return
        if pd.api.types.is_numeric_dtype(col):
            if set(col.dropna().unique()) <= {0, 1}:
                self.df[self.outcome_col] = col == 1
            else:
                # Continuous score: positive means a high score. 0-1 scores use the dashboard's 0.75 cut, others the median.
                cut = 0.75 if col.dropna().between(0, 1).all() else col.median()
                self.df[self.outcome_col] = col >= cut
            return
        # Text labels (object or pandas 3 "str" dtype): astype(bool) would make every non-empty string True.
        self.df[self.outcome_col] = col.astype(str).str.strip().str.lower().isin(
            ['true', 'yes', 'y', '1', 'approved', 'accepted', 'admitted', 'selected'])

    def _demographic_parity(self):
        """Max difference in positive outcome rate across groups."""
        rates = self.df.groupby(self.demo_col)[self.outcome_col].mean()
        disparity = rates.max() - rates.min()
        return {
            'disparity': float(disparity),
            'max_group': rates.idxmax(),
            'min_group': rates.idxmin(),
            'rates': rates.to_dict(),
        }

    def _equalized_odds(self):
        """Hardt et al.: outcome-rate gap between groups among equally qualified students.

        Ground truth is GPA >= 2.0 (satisfactory academic progress). The gap is the larger of the
        between-group gaps among qualified (true positive rate) and unqualified (false positive rate)
        students, using groups with at least 30 students. Without a gpa column it cannot be computed.
        """
        if 'gpa' not in self.df.columns:
            return {'gap': float('nan'), 'available': False}
        gpa = pd.to_numeric(self.df['gpa'], errors='coerce')  # missing GPA is neither stratum
        qualified = gpa >= 2.0
        gaps = []
        for mask in (qualified, gpa < 2.0):
            sub = self.df[mask]
            counts = sub.groupby(self.demo_col)[self.outcome_col].count()
            rates = sub.groupby(self.demo_col)[self.outcome_col].mean()[counts >= 30]
            if len(rates) > 1:
                gaps.append(rates.max() - rates.min())
        if not gaps:
            return {'gap': float('nan'), 'available': False}
        return {'gap': float(max(gaps)), 'available': True}

    def _disparate_impact(self):
        """Ratio of lowest group rate to highest (four-fifths rule)."""
        rates = self.df.groupby(self.demo_col)[self.outcome_col].mean()
        if rates.max() == 0:
            return {'ratio': 1.0}
        ratio = rates.min() / rates.max()
        return {
            'ratio': float(ratio),
            'passes_four_fifths': ratio >= 0.8,
        }

    def group_rates(self) -> pd.DataFrame:
        """Return outcome rates per demographic group."""
        rates = self.df.groupby(self.demo_col)[self.outcome_col].mean().reset_index()
        rates.columns = ['group', 'rate']
        return rates.sort_values('rate', ascending=False)

    @staticmethod
    def proxy_detection(df: pd.DataFrame, protected_col: str):
        """Detect proxy variables correlated with a protected attribute.

        For categorical protected attributes, uses point-biserial correlation
        between each group membership (binary) and numeric features. Reports
        the strongest correlation found for each feature.
        """
        results = []
        groups = df[protected_col].unique()

        for col in df.columns:
            if col == protected_col or col == 'student_id' or col.startswith('_'):  # skip helper columns
                continue

            try:
                # Get numeric representation of the column
                if df[col].dtype == 'bool':
                    values = df[col].astype(float)
                elif pd.api.types.is_numeric_dtype(df[col]):
                    values = df[col].astype(float)
                elif df[col].dtype == 'object':
                    values = pd.Categorical(df[col]).codes.astype(float)
                else:
                    continue

                # For each demographic group, compute point-biserial correlation
                best_corr = 0.0
                best_p = 1.0
                best_group = ''
                for group in groups:
                    membership = (df[protected_col] == group).astype(float)
                    mask = ~(np.isnan(values) | np.isnan(membership))
                    if mask.sum() < 30:
                        continue
                    corr, p_val = _point_biserial(membership[mask].values, values[mask].values)
                    if abs(corr) > abs(best_corr):
                        best_corr = corr
                        best_p = p_val
                        best_group = group

                if abs(best_corr) > 0.08 and best_p < 0.05:
                    results.append({
                        'column': col,
                        'correlation': round(float(best_corr), 3),
                        'p_value': round(float(best_p), 6),
                        'strongest_group': best_group,
                        'risk': 'HIGH' if abs(best_corr) > 0.25 else ('MEDIUM' if abs(best_corr) > 0.15 else 'LOW'),
                    })
            except (ValueError, TypeError):
                continue

        return sorted(results, key=lambda x: abs(x['correlation']), reverse=True)
