import pandas as pd

def load_csv_columns(file_path: str):
    """Return column names of an uploaded CSV."""
    df = pd.read_csv(file_path, encoding="utf-8")
    return df.columns.tolist()

def compare_csvs(
    file1: str,
    file2: str,
    col1: str,
    col2: str,
    display_col1: list[str] = None,
    display_col2: list[str] = None,
):
    """
    Compare two CSVs by selected columns and include chosen display columns
    in the output CSV.
    """
    display_col1 = display_col1 or []
    display_col2 = display_col2 or []

    # Load and normalize data
    df1 = pd.read_csv(file1, encoding="utf-8")
    df2 = pd.read_csv(file2, encoding="utf-8")
    df1[col1] = df1[col1].astype(str).str.strip()
    df2[col2] = df2[col2].astype(str).str.strip()

    # Sets
    set1 = set(df1[col1].dropna())
    set2 = set(df2[col2].dropna())

    only_in_1 = sorted(set1 - set2)
    only_in_2 = sorted(set2 - set1)
    common = sorted(set1 & set2)

    results = []

    # Values only in File1
    for val in only_in_1:
        row = {
            "Value": val,
            "In File 1": "Yes",
            "In File 2": "No",
            "Match Type": "Only in File 1",
        }
        match_rows = df1[df1[col1] == val]
        for col in display_col1:
            row[f"File1 [{col}]"] = match_rows.iloc[0][col] if not match_rows.empty else ""
        results.append(row)

    # Values only in File2
    for val in only_in_2:
        row = {
            "Value": val,
            "In File 1": "No",
            "In File 2": "Yes",
            "Match Type": "Only in File 2",
        }
        match_rows = df2[df2[col2] == val]
        for col in display_col2:
            row[f"File2 [{col}]"] = match_rows.iloc[0][col] if not match_rows.empty else ""
        results.append(row)

    # Common values
    for val in common:
        row = {
            "Value": val,
            "In File 1": "Yes",
            "In File 2": "Yes",
            "Match Type": "Both",
        }
        match_rows1 = df1[df1[col1] == val]
        match_rows2 = df2[df2[col2] == val]
        for col in display_col1:
            row[f"File1 [{col}]"] = match_rows1.iloc[0][col] if not match_rows1.empty else ""
        for col in display_col2:
            row[f"File2 [{col}]"] = match_rows2.iloc[0][col] if not match_rows2.empty else ""
        results.append(row)

    df_out = pd.DataFrame(results)
    return df_out
