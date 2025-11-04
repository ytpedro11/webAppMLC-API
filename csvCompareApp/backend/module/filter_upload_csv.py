from fastapi import APIRouter, UploadFile, File, Form
from fastapi.responses import JSONResponse
import pandas as pd
import os

router = APIRouter()

GENERATED_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "generated")
os.makedirs(GENERATED_DIR, exist_ok=True)

# Step 1: Upload CSV and return columns
@router.post("/filter/upload/columns/")
async def get_uploaded_csv_columns(csv_file: UploadFile = File(...)):
    try:
        df = pd.read_csv(csv_file.file, dtype=str).fillna("")
        columns = list(df.columns)
        return {"columns": columns}
    except Exception as e:
        return JSONResponse({"error": f"Failed to read CSV: {e}"}, status_code=400)

# Step 2: Get unique values from a selected column
@router.post("/filter/upload/values/")
async def get_unique_values(csv_file: UploadFile = File(...), column_name: str = Form(...)):
    try:
        # Read CSV safely
        df = pd.read_csv(csv_file.file, dtype=str, encoding="utf-8-sig")
        df.columns = [c.strip() for c in df.columns]

        if column_name not in df.columns:
            return {"error": f"Column '{column_name}' not found."}

        unique_values = sorted(df[column_name].dropna().unique().tolist())
        return {"unique_values": unique_values}

    except Exception as e:
        return {"error": str(e)}


# Step 3: Filter and return + save new CSV
@router.post("/filter/upload/apply/")
async def apply_filter_and_save(
    csv_file: UploadFile = File(...),
    column_name: str = Form(...),
    selected_values: str = Form("")  # comma-separated list
):
    try:
        # 🧩 Step 1: Load CSV safely (handle BOM, encoding)
        df = pd.read_csv(csv_file.file, encoding="utf-8", dtype=str).fillna("")

        # 🧹 Step 2: Normalize column names (trim, lowercase, remove colons, BOMs)
        df.columns = (
            df.columns
            .str.strip()
            .str.replace(":", "", regex=False)
            .str.replace("\ufeff", "", regex=False)
        )

        # 🧩 Step 3: Normalize selected column name
        clean_col = column_name.strip().replace(":", "")
        if clean_col not in df.columns:
            return JSONResponse(
                {"error": f"Column '{clean_col}' not found. Available: {df.columns.tolist()}"},
                status_code=400
            )

        # 🧩 Step 4: Parse selected values from frontend
        selected_list = [v.strip() for v in selected_values.split("|||") if v.strip()]

        # 🧩 Step 5: Normalize column values for reliable matching
        df[clean_col] = df[clean_col].astype(str).str.strip()

        # 🧩 Step 6: Apply filter (exact match)
        filtered_df = df[df[clean_col].isin(selected_list)] if selected_list else df

        # 🧩 Step 7: Save filtered CSV to /generated
        output_file = f"filtered_{os.path.splitext(csv_file.filename)[0]}.csv"
        output_path = os.path.join(GENERATED_DIR, output_file)
        filtered_df.to_csv(output_path, index=False, encoding="utf-8-sig")

        # 🧩 Step 8: Create preview
        preview = filtered_df.head(10).to_dict(orient="records")
        print("🔍 Column name received:", column_name)
        print("🧹 Clean column name:", clean_col)
        print("🧠 Selected values:", selected_list[:5])
        print("📊 Unique sample from CSV:", df[clean_col].unique()[:10])


        return {
            "message": f"✅ Filter applied on '{clean_col}' — {len(filtered_df)} rows kept out of {len(df)}.",
            "columns": list(filtered_df.columns),
            "preview": preview,
            "download_path": f"/download/{output_file}",
        }

    except Exception as e:
        return JSONResponse({"error": f"Filtering failed: {e}"}, status_code=400)

