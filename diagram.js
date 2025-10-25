┌────────────────────────┐
│       1️⃣  Frontend     │
│   (index.html + JS)    │
└────────────────────────┘
        │
        │  ✅ User checks some boxes (e.g. “ASCAP Work ID”)
        ▼
 ┌───────────────────────────────────────────────┐
 │ JS collects checked boxes:                    │
 │   display_col1 = ["ASCAP Work ID"]            │
 │   display_col2 = ["Party ID 1", "Work Title"] │
 │ Creates FormData → sends to backend:          │
 │   POST /compare/                              │
 │   with form fields:                           │
 │     display_col1 = "ASCAP Work ID"            │
 │     display_col2 = "Party ID 1,Work Title"    │
 └───────────────────────────────────────────────┘
        │
        ▼
┌────────────────────────┐
│       2️⃣  Backend       │
│        (main.py)       │
└────────────────────────┘
        │
        │ FastAPI receives the FormData
        ▼
 ┌───────────────────────────────────────────────┐
 │ Convert strings to Python lists:              │
 │   sel1 = ["ASCAP Work ID"]                    │
 │   sel2 = ["Party ID 1", "Work Title"]         │
 │ Validate columns exist in each DataFrame.     │
 │ Merge both CSVs on comparison column.         │
 │ Add flags: In_ASCAP, In_BMI, In_Both          │
 │ Rename selected output columns:               │
 │   e.g. “ASCAP[ASCAP Work ID]”                 │
 │ Keep only those in result_df:                 │
 │   MatchKey, In_ASCAP, In_BMI, In_Both, ...    │
 │ Write to CSV (generated/comparison_....csv).  │
 │ Return JSON:                                  │
 │   { columns, data, download_path }            │
 └───────────────────────────────────────────────┘
        │
        ▼
┌────────────────────────┐
│       3️⃣  Frontend      │
│     (render preview)   │
└────────────────────────┘
        │
        │ Receives JSON → calls `renderTable()`
        ▼
 ┌───────────────────────────────────────────────┐
 │ Build HTML table dynamically:                 │
 │   - Columns: from `data.columns`              │
 │   - Rows: from `data.data`                    │
 │ Shows preview table in <div id="preview">.    │
 │ Adds “Download CSV” button linked to          │
 │   /download/<generated_filename>.             │
 └───────────────────────────────────────────────┘

