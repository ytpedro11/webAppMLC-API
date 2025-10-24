import pandas as pd

def load_csv_columns(file_path: str):
    """Return column names of an uploaded CSV."""
    df = pd.read_csv(file_path, encoding="utf-8")
    return df.columns.tolist()

import pandas as pd

def compare_csvs(file1, file2, col1, col2, display_col1="", display_col2=""):
    """
    Compare two CSVs safely and return a DataFrame of results.
    Includes validation for missing columns.
    """
    df1 = pd.read_csv(file1, encoding="utf-8", on_bad_lines="skip", engine="python")
    df2 = pd.read_csv(file2, encoding="utf-8", on_bad_lines="skip", engine="python")

    # Convert display columns from comma-separated strings → lists
    display_col1 = [c.strip() for c in display_col1.split(",") if c.strip()]
    display_col2 = [c.strip() for c in display_col2.split(",") if c.strip()]

    # ✅ Sanity check: drop invalid column names
    display_col1 = [c for c in display_col1 if c in df1.columns]
    display_col2 = [c for c in display_col2 if c in df2.columns]

    # Normalize text columns to strings for comparison
    if col1 not in df1.columns or col2 not in df2.columns:
        raise ValueError(f"❌ Compare columns not found: {col1} or {col2}")

    df1[col1] = df1[col1].astype(str).str.strip()
    df2[col2] = df2[col2].astype(str).str.strip()

    set1 = set(df1[col1].dropna())
    set2 = set(df2[col2].dropna())

    only_in_1 = sorted(set1 - set2)
    only_in_2 = sorted(set2 - set1)
    in_both = sorted(set1 & set2)

    results = []

    def add_rows(values, match_type, source_df, col_name, display_cols, file_tag):
        for val in values:
            match_rows = source_df[source_df[col_name] == val]
            if match_rows.empty:
                row = {"Value": val, "Match Type": match_type}
            else:
                for _, matched in match_rows.iterrows():
                    row = {"Value": val, "Match Type": match_type}
                    for col in display_cols:
                        # ✅ Defensive lookup (skip KeyErrors completely)
                        if col in matched.index:
                            row[f"{file_tag} [{col}]"] = matched[col]
                        else:
                            row[f"{file_tag} [{col}]"] = ""
                    results.append(row)
                continue  # skip the fallback add
            results.append(row)

    add_rows(only_in_1, "Only in File 1", df1, col1, display_col1, "File1")
    add_rows(only_in_2, "Only in File 2", df2, col2, display_col2, "File2")
    add_rows(in_both, "Both", df1, col1, display_col1, "File1")
    add_rows(in_both, "Both", df2, col2, display_col2, "File2")

    df = pd.DataFrame(results)
    df = df.replace([float("inf"), float("-inf")], "").fillna("")
    return df

