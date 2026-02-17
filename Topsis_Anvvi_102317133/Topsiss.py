import sys
import os
import json
import pandas as pd
import numpy as np

print("RUNNING MY UPDATED SCRIPT")

# ---------------------------------------------------------------------------
# Ordinal Encoding
# ---------------------------------------------------------------------------

ORDINAL_MAPS = [
    # 2-level
    ({'no', 'yes'},                                         {'no': 0, 'yes': 1}),
    ({'false', 'true'},                                     {'false': 0, 'true': 1}),
    # 3-level
    ({'low', 'medium', 'high'},                             {'low': 1, 'medium': 2, 'high': 3}),
    ({'bad', 'moderate', 'good'},                           {'bad': 1, 'moderate': 2, 'good': 3}),
    ({'poor', 'average', 'good'},                           {'poor': 1, 'average': 2, 'good': 3}),
    ({'weak', 'moderate', 'strong'},                        {'weak': 1, 'moderate': 2, 'strong': 3}),
    ({'small', 'medium', 'large'},                          {'small': 1, 'medium': 2, 'large': 3}),
    # 4-level
    ({'poor', 'average', 'good', 'excellent'},              {'poor': 1, 'average': 2, 'good': 3, 'excellent': 4}),
    ({'low', 'medium', 'high', 'very high'},                {'low': 1, 'medium': 2, 'high': 3, 'very high': 4}),
    # 5-level
    ({'very bad', 'bad', 'moderate', 'good', 'very good'},  {'very bad': 1, 'bad': 2, 'moderate': 3, 'good': 4, 'very good': 5}),
    ({'very low', 'low', 'medium', 'high', 'very high'},    {'very low': 1, 'low': 2, 'medium': 3, 'high': 4, 'very high': 5}),
    ({'very poor', 'poor', 'average', 'good', 'excellent'}, {'very poor': 1, 'poor': 2, 'average': 3, 'good': 4, 'excellent': 5}),
]


def _encode_column(series):
    if pd.api.types.is_numeric_dtype(series):
        return series, None
    normalised  = series.dropna().astype(str).str.lower().str.strip()
    unique_vals = set(normalised.unique())
    for known_set, mapping in ORDINAL_MAPS:
        if unique_vals.issubset(known_set):
            return normalised.map(mapping), None
    return None, (
        f"Column '{series.name}' contains non-numeric values that don't match "
        f"any known ordinal scale: {sorted(unique_vals)}\n"
        f"  Either fix the data or add a custom mapping to ORDINAL_MAPS."
    )


def _handle_nulls(df):
    df = df.copy()
    criteria_cols = df.columns[1:]
    all_null_mask = df[criteria_cols].isnull().all(axis=1)
    if all_null_mask.any():
        dropped = df.index[all_null_mask].tolist()
        print(f"  Warning: Dropped {len(dropped)} row(s) where all criteria "
              f"were empty: {list(df.iloc[dropped, 0])}")
        df = df[~all_null_mask].reset_index(drop=True)
    for col in criteria_cols:
        null_mask = df[col].isnull()
        if not null_mask.any():
            continue
        null_alts = list(df.loc[null_mask, df.columns[0]])
        if pd.api.types.is_numeric_dtype(df[col]):
            fill_val = df[col].mean()
            strategy = f"mean ({fill_val:.4f})"
        else:
            mode_series = df[col].mode()
            fill_val    = mode_series.iloc[0] if not mode_series.empty else ""
            strategy    = f"mode ('{fill_val}')"
        df[col] = df[col].fillna(fill_val)
        print(f"  Warning: Filled {null_mask.sum()} null(s) in '{col}' "
              f"[rows: {null_alts}] using {strategy}")
    return df


def _encode_dataframe(df):
    df = df.copy()
    for col in df.columns[1:]:
        if pd.api.types.is_numeric_dtype(df[col]):
            continue
        encoded, err = _encode_column(df[col])
        if err:
            print(f"Error: {err}")
            sys.exit(1)
        normalised_unique = set(df[col].dropna().astype(str).str.lower().str.strip().unique())
        for known_set, mapping in ORDINAL_MAPS:
            if normalised_unique.issubset(known_set):
                used = {k: v for k, v in mapping.items() if k in normalised_unique}
                print(f"  Encoded '{col}': {used}")
                break
        df[col] = encoded.astype(float)
    return df


# ---------------------------------------------------------------------------
# Sensitivity HTML generator
# ---------------------------------------------------------------------------

def _generate_sensitivity_html(alternatives, criteria, impacts, weights,
                                raw_matrix, input_file, sensitivity_file):
    template_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 'sensitivity_template.html')
    if not os.path.exists(template_path):
        print(f"Error: Template not found at '{template_path}'.")
        print("  Make sure sensitivity_template.html is in the same folder as Topsiss.py.")
        sys.exit(1)

    with open(template_path, 'r', encoding='utf-8') as f:
        html = f.read()

    html = html.replace('{{SOURCE_FILE}}',  os.path.basename(input_file))
    html = html.replace('{{ALTERNATIVES}}', json.dumps(alternatives))
    html = html.replace('{{CRITERIA}}',     json.dumps(criteria))
    html = html.replace('{{IMPACTS}}',      json.dumps(impacts))
    html = html.replace('{{INIT_WEIGHTS}}', json.dumps(weights))
    html = html.replace('{{RAW_MATRIX}}',   json.dumps(raw_matrix))

    try:
        with open(sensitivity_file, 'w', encoding='utf-8') as f:
            f.write(html)
        print(f"Sensitivity dashboard saved to '{sensitivity_file}'")
    except Exception as e:
        print(f"Error saving sensitivity file: {e}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# TOPSIS
# ---------------------------------------------------------------------------

def topsis(input_file, weights_str, impacts_str, result_file, sensitivity=False):

    if not os.path.exists(input_file):
        print(f"Error: File '{input_file}' not found.")
        sys.exit(1)

    try:
        if input_file.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(input_file)
        else:
            df = pd.read_csv(input_file)
    except Exception as e:
        print(f"Error reading file: {e}")
        sys.exit(1)

    if df.shape[1] < 3:
        print("Error: Input file must contain three or more columns.")
        sys.exit(1)

    df = _handle_nulls(df)
    df = _encode_dataframe(df)

    try:
        for col in df.columns[1:]:
            df[col] = pd.to_numeric(df[col], errors='raise')
    except (ValueError, TypeError):
        print("Error: All columns from 2nd onward must be numeric.")
        sys.exit(1)

    if ',' not in weights_str:
        print("Error: Weights must be comma-separated. Example: 1,1,1")
        sys.exit(1)
    try:
        weights = [float(w) for w in weights_str.split(',')]
    except ValueError:
        print("Error: Weights must be numeric. Example: 1,1,1,2")
        sys.exit(1)
    if any(w <= 0 for w in weights):
        print("Error: Weights must be positive numbers.")
        sys.exit(1)

    if ',' not in impacts_str:
        print("Error: Impacts must be comma-separated. Example: +,+,-")
        sys.exit(1)
    impacts = impacts_str.split(',')
    if any(i not in ('+', '-') for i in impacts):
        print("Error: Impacts must be '+' or '-'. Example: +,+,-,+")
        sys.exit(1)

    n_criteria = df.shape[1] - 1
    if len(weights) != n_criteria:
        print(f"Error: Number of weights ({len(weights)}) must equal "
              f"number of criteria columns ({n_criteria}).")
        sys.exit(1)
    if len(impacts) != n_criteria:
        print(f"Error: Number of impacts ({len(impacts)}) must equal "
              f"number of criteria columns ({n_criteria}).")
        sys.exit(1)

    matrix = df.iloc[:, 1:].values.astype(float)

    denom = np.sqrt((matrix ** 2).sum(axis=0))
    denom[denom == 0] = 1
    norm = matrix / denom

    weights_arr = np.array(weights)
    weights_arr = weights_arr / weights_arr.sum()

    weighted    = norm * weights_arr
    ideal_best  = np.array([weighted[:, j].max() if imp == '+' else weighted[:, j].min()
                             for j, imp in enumerate(impacts)])
    ideal_worst = np.array([weighted[:, j].min() if imp == '+' else weighted[:, j].max()
                             for j, imp in enumerate(impacts)])

    dist_best  = np.sqrt(((weighted - ideal_best)  ** 2).sum(axis=1))
    dist_worst = np.sqrt(((weighted - ideal_worst) ** 2).sum(axis=1))

    denom_score = dist_best + dist_worst
    safe_denom  = np.where(denom_score == 0, 1.0, denom_score)
    score       = np.where(denom_score == 0, 0.0, dist_worst / safe_denom)
    rank        = pd.Series(score).rank(method='dense', ascending=False).astype(int)

    result_df = df.copy()
    result_df['Topsis Score'] = score.round(4)
    result_df['Rank']         = rank.values

    try:
        if result_file.endswith(('.xlsx', '.xls')):
            result_df.to_excel(result_file, index=False)
        else:
            result_df.to_csv(result_file, index=False)
        print(f"Result saved to '{result_file}'")
    except Exception as e:
        print(f"Error saving result file: {e}")
        sys.exit(1)

    if sensitivity:
        alternatives = list(df.iloc[:, 0].astype(str))
        criteria     = list(df.columns[1:])
        raw_matrix   = df.iloc[:, 1:].values.tolist()
        base         = os.path.splitext(result_file)[0]
        sens_file    = base + '_sensitivity.html'
        _generate_sensitivity_html(
            alternatives     = alternatives,
            criteria         = criteria,
            impacts          = impacts,
            weights          = weights,
            raw_matrix       = raw_matrix,
            input_file       = input_file,
            sensitivity_file = sens_file,
        )

    return result_df


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------
def main():
    # Detect sensitivity flag
    sensitivity = False
    if '--sensitivity' in sys.argv:
        sensitivity = True
        sys.argv.remove('--sensitivity')

    if len(sys.argv) != 5:
        print("Usage  : python topsis.py <InputDataFile> <Weights> <Impacts> <ResultFileName> [--sensitivity]")
        print('Example: python topsis.py data.csv "1,1,1,2" "+,+,-,+" result.csv --sensitivity')
        sys.exit(1)

    _, input_file, weights_str, impacts_str, result_file = sys.argv

    topsis(
        input_file,
        weights_str,
        impacts_str,
        result_file,
        sensitivity=sensitivity
    )

if __name__ == "__main__":
    main()