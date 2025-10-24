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
    col1: str = Form(...),
    col2: str = Form(...),
    display_col1: str = Form(...),
    display_col2: str = Form(...)
):
    with tempfile.NamedTemporaryFile(delete=False) as tmp1, tempfile.NamedTemporaryFile(delete=False) as tmp2:
        tmp1.write(await file1.read())
        tmp2.write(await file2.read())
        tmp1.flush(); tmp2.flush()

        df = compare_csvs(tmp1.name, tmp2.name, col1, col2, display_col1, display_col2)

        # ✅ Replace NaN, inf, -inf before sending
        df = df.replace([float("inf"), float("-inf")], "").fillna("")

    out = "comparison_result.csv"
    df.to_csv(out, index=False, encoding="utf-8")

    return JSONResponse(content={
        "columns": list(df.columns),
        "data": df.to_dict(orient="records"),
        "download_path": out
    })



@app.get("/download/{filename}")
async def download_csv(filename: str):
    """Download the full comparison CSV."""
    return FileResponse(filename, filename=filename)
