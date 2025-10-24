from fastapi import FastAPI, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse

import tempfile
from module.compare import load_csv_columns, compare_csvs

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

@app.post("/columns/")
async def get_columns(file: UploadFile):
    """Return column names of an uploaded CSV."""
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        tmp.write(await file.read())
        tmp.flush()
        cols = load_csv_columns(tmp.name)
    return {"columns": cols}

@app.post("/compare/")
async def compare(
    file1: UploadFile,
    file2: UploadFile,
    type1: str = Form(...),
    type2: str = Form(...),
    col1: str = Form(...),
    col2: str = Form(...),
    display_col1: str = Form(""),
    display_col2: str = Form("")
):
    display_col1 = [c.strip() for c in display_col1.split(",") if c.strip()]
    display_col2 = [c.strip() for c in display_col2.split(",") if c.strip()]

    with tempfile.NamedTemporaryFile(delete=False) as tmp1, tempfile.NamedTemporaryFile(delete=False) as tmp2:
        tmp1.write(await file1.read())
        tmp2.write(await file2.read())
        tmp1.flush()
        tmp2.flush()

        # Load both CSVs to inspect counts
        import pandas as pd
        df1 = pd.read_csv(tmp1.name, encoding="utf-8", on_bad_lines="skip", engine="python")
        df2 = pd.read_csv(tmp2.name, encoding="utf-8", on_bad_lines="skip", engine="python")

        print(f"📄 File 1: {file1.filename} -> {len(df1)} rows, {len(df1.columns)} columns")
        print(f"📄 File 2: {file2.filename} -> {len(df2)} rows, {len(df2.columns)} columns")

        # Run your comparison function
        df = compare_csvs(
            tmp1.name, tmp2.name,
            col1=col1, col2=col2,
            display_col1=display_col1, display_col2=display_col2
        )

    # Add file types
    df["File1 Type"] = type1
    df["File2 Type"] = type2

    # Save full CSV to download later
    output_path = f"comparison_{type1}_vs_{type2}.csv"
    df.to_csv(output_path, index=False, encoding="utf-8")

    # Group results (full set)
    only_file1 = df[df["Match Type"] == "Only in File 1"].to_dict(orient="records")
    only_file2 = df[df["Match Type"] == "Only in File 2"].to_dict(orient="records")
    both = df[df["Match Type"] == "Both"].to_dict(orient="records")

    return JSONResponse(content={
        "columns": list(df.columns),
        "only_file1": only_file1,
        "only_file2": only_file2,
        "both": both,
        "download_path": output_path,
        "file1_info": {"name": file1.filename, "rows": len(df1), "cols": len(df1.columns)},
        "file2_info": {"name": file2.filename, "rows": len(df2), "cols": len(df2.columns)}
    })



@app.get("/download/{filename}")
async def download_csv(filename: str):
    """Download the full comparison CSV."""
    return FileResponse(filename, filename=filename)
