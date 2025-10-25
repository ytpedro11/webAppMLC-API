# main.py
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
import pandas as pd
import os
import io
import time
from typing import List, Optional

app = FastAPI(title="CSV Comparison Backend")

# CORS (adjust if you serve index.html from another origin)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://127.0.0.1:8000", "http://localhost:5500", "http://localhost:8000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

GENERATED_DIR = "generated"
os.makedirs(GENERATED_DIR, exist_ok=True)

def _read_csv_upload(upload: UploadFile) -> pd.DataFrame:
    """
    Read uploaded CSV fully in-memory.
    - Keep all fields as strings
    - Preserve blanks as blanks (not NaN) so comparisons are consistent
    """
    content = upload.file.read()
    upload.file.seek(0)
    # Handle utf-8-sig to strip BOM if present
    df = pd.read_csv(
        io.BytesIO(content),
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig"
    )
    # Normalize column names a bit (strip)
    df.columns = [c.strip() for c in df.columns]
    return df

def _normalize_series(s: pd.Series) -> pd.Series:
    # Strip spaces; keep case as-is to match typical CSV exact matching.
    # If you want case-insensitive: return s.fillna("").astype(str).str.strip().str.casefold()
    return s.fillna("").astype(str).str.strip()

@app.post("/columns/")
async def columns(file: UploadFile = File(...)):
    try:
        df = _read_csv_upload(file)
        return {"columns": list(df.columns)}
    except Exception as e:
        return JSONResponse({"error": f"Failed to read columns: {e}"}, status_code=400)

@app.post("/compare/")
async def compare(
    file1: UploadFile = File(...),
    file2: UploadFile = File(...),
    type1: str = Form(...),
    type2: str = Form(...),
    col1: str = Form(...),
    col2: str = Form(...),
    display_col1: Optional[str] = Form(""),
    display_col2: Optional[str] = Form(""),
):
    """
    Outer-merge the two CSVs on the selected columns.
    - Returns a preview table (JSON) for your frontend
    - Saves a full CSV you can download via /download/{filename}
    """
    try:
        df1 = _read_csv_upload(file1)
        df2 = _read_csv_upload(file2)

        # Validate chosen columns exist
        if col1 not in df1.columns:
            return JSONResponse({"error": f"'{col1}' not found in File 1"}, status_code=400)
        if col2 not in df2.columns:
            return JSONResponse({"error": f"'{col2}' not found in File 2"}, status_code=400)

        # Normalize key columns (trim)
        df1_key = _normalize_series(df1[col1])
        df2_key = _normalize_series(df2[col2])

        # Work on copies to avoid touching originals
        df1c = df1.copy()
        df2c = df2.copy()
        df1c["_key"] = df1_key
        df2c["_key"] = df2_key

        # Determine which display columns to include
        sel1 = [c for c in (display_col1.split(",") if display_col1 else []) if c in df1c.columns]
        sel2 = [c for c in (display_col2.split(",") if display_col2 else []) if c in df2c.columns]

        # Outer merge
        merged = df1c.merge(
            df2c,
            how="outer",
            on="_key",
            suffixes=(f"__{type1}", f"__{type2}"),
            indicator=True,
        )

        # Presence flags
        in_1_col = f"In_{type1}"
        in_2_col = f"In_{type2}"
        in_both_col = "In_Both"
        merged[in_1_col] = merged["_merge"].isin(["left_only", "both"]).map({True: "Yes", False: "No"})
        merged[in_2_col] = merged["_merge"].isin(["right_only", "both"]).map({True: "Yes", False: "No"})
        merged[in_both_col] = merged["_merge"].eq("both").map({True: "Yes", False: "No"})

        # Build tidy output columns
        # Key column (combined)
        key_out = "MatchKey"
        merged[key_out] = merged["_key"]

        # Bring selected columns from each side (rename with type prefix)
        out_cols: List[str] = [key_out, in_1_col, in_2_col, in_both_col]

        def _prefixed_cols(cols: List[str], t: str) -> List[str]:
            return [f"{t}[{c}]" for c in cols]

        # Map original columns to prefixed names
        rename_map = {}
        for c in sel1:
            src = f"{c}"
            # If the column was duplicated by merge (same name in both), merged created suffixed columns.
            # For File 1 side, the column name after merge is either:
            #  - f"{c}__{type1}" if it existed in both CSVs, or
            #  - c if it only existed in File 1
            col_name = f"{c}__{type1}" if f"{c}__{type1}" in merged.columns else c
            rename_map[col_name] = f"{type1}[{c}]"
        for c in sel2:
            col_name = f"{c}__{type2}" if f"{c}__{type2}" in merged.columns else c
            rename_map[col_name] = f"{type2}[{c}]"

        merged = merged.rename(columns=rename_map)
        out_cols += _prefixed_cols(sel1, type1)
        out_cols += _prefixed_cols(sel2, type2)

        # Keep only output columns; fill blanks for clean UI
        for col in out_cols:
            if col not in merged.columns:
                merged[col] = ""
        result_df = merged[out_cols].fillna("")

        # Create downloadable CSV
        ts = time.strftime("%Y%m%d-%H%M%S")
        out_name = f"comparison_{type1}_{type2}_{ts}.csv"
        out_path = os.path.join(GENERATED_DIR, out_name)
        result_df.to_csv(out_path, index=False, encoding="utf-8")

        # Preview payload (JSON) for your table
        columns = list(result_df.columns)
        # limit preview size if you like (e.g., first 1000)
        data_records = result_df.to_dict(orient="records")

        return {
            "columns": columns,
            "data": data_records,
            "download_path": f"/download/{out_name}"
        }
    except Exception as e:
        return JSONResponse({"error": f"Comparison failed: {e}"}, status_code=400)

@app.get("/download/{filename}")
async def download(filename: str):
    path = os.path.join(GENERATED_DIR, filename)
    if not os.path.exists(path):
        return JSONResponse({"error": "File not found"}, status_code=404)
    return FileResponse(path, media_type="text/csv", filename=filename)

# ---------------- NEW SECTION: MLC FETCH JSON → CSV ----------------

import requests
import unicodedata

BASE_URL = "https://api.ptl.themlc.com/api2v/public/search/works"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json"
}

def _normalize(text):
    if not isinstance(text, str):
        return ''
    return ''.join(
        c for c in unicodedata.normalize('NFD', text)
        if unicodedata.category(c) != 'Mn'
    ).strip()

def _flatten_to_csv(works, output_file):
    """Flattens the MLC JSON works list into a full CSV like jsonToCsvv3.py."""
    flattened_rows = []

    for song in works:
        # --- Basic song info ---
        row = {
            'id': song.get('id'),
            'title': _normalize(song.get('title')),
            'song_code': song.get('songCode'),
            'duration': song.get('duration'),
            'is_complete': song.get('isComplete'),
            'language_code': song.get('languageCode'),
            'iswc': song.get('iswc'),
            'last_updated': song.get('lastUpdated'),
            'total_known_shares': song.get('totalKnownShares'),
            'source_id': song.get('sourceId'),
            'property_id': song.get('propertyId')
        }

        # --- Writers info ---
        writers = song.get('writers', [])
        writer_names, writer_ipis = [], []
        for w in writers:
            full_name = _normalize(f"{w.get('firstName', '')} {w.get('lastName', '')}")
            if full_name.strip():
                writer_names.append(full_name)
            if w.get('ipiNumber'):
                writer_ipis.append(w['ipiNumber'])
        row['writers'] = ' | '.join(writer_names)
        row['writer_ipi_numbers'] = ' | '.join(writer_ipis)
        row['writers_count'] = len(writers)

        # --- Publishers info ---
        publishers = song.get('originalPublishers', [])
        publisher_names, publisher_shares = [], []
        for p in publishers:
            publisher_names.append(_normalize(p.get('publisherName', '')))
            if p.get('publisherShare'):
                publisher_shares.append(str(p['publisherShare']))
        row['publishers'] = ' | '.join(publisher_names)
        row['publisher_shares'] = ' | '.join(publisher_shares)
        row['publishers_count'] = len(publishers)

        # --- Matched recordings ---
        matched_recordings = song.get('matchedRecordings', {})
        row['matched_recordings_count'] = matched_recordings.get('count', 0)
        recordings = matched_recordings.get('recordings', [])
        if recordings:
            dsps = list(set([rec.get('dsp', '') for rec in recordings if rec.get('dsp')]))
            row['dsps'] = ' | '.join(dsps)

            artists = list(set([
                _normalize(rec.get('recordingDisplayArtistName', ''))
                for rec in recordings if rec.get('recordingDisplayArtistName')
            ]))
            row['recording_artists'] = ' | '.join(artists[:3])
        else:
            row['dsps'] = ''
            row['recording_artists'] = ''

        # --- Alternative titles ---
        alt_titles = song.get('alternativeTitles', [])
        row['alternative_titles_count'] = len(alt_titles)

        flattened_rows.append(row)

    # --- Save to CSV ---
    df = pd.DataFrame(flattened_rows)
    df = df.sort_values(by='title', ascending=True)
    df.to_csv(output_file, index=False, encoding='utf-8-sig')

    print(f"💾 CSV created: {output_file}")
    print(f"📊 {len(df)} rows exported.")
    return len(df)



@app.post("/fetch/")
async def fetch_and_convert(writerNameNumbers: str = Form(...)):
    """
    Step 1: Get totalElements from initial call
    Step 2: Fetch all results using that number
    Step 3: Flatten JSON → CSV
    Step 4: Return preview + download link
    """
    try:
        # Step 1 - Get total elements
        probe_url = f"{BASE_URL}?page=0&size=1"
        body = {"writerNameNumbers": writerNameNumbers}
        probe = requests.post(probe_url, headers=HEADERS, json=body)
        if probe.status_code != 200:
            return JSONResponse({"error": f"API probe failed: {probe.text}"}, status_code=400)

        data_probe = probe.json()
        total_elements = data_probe.get("totalElements", 0)
        if total_elements == 0:
            return JSONResponse({"error": f"No works found for {writerNameNumbers}"}, status_code=404)

        # Step 2 - Fetch all results
        full_url = f"{BASE_URL}?page=0&size={total_elements}"
        full_resp = requests.post(full_url, headers=HEADERS, json=body)
        if full_resp.status_code != 200:
            return JSONResponse({"error": f"API fetch failed: {full_resp.text}"}, status_code=400)

        works = full_resp.json().get("content", [])
        if not works:
            return JSONResponse({"error": "Empty content returned"}, status_code=404)

        # Step 3 - Flatten + Save CSV
        out_name = f"mlc_{writerNameNumbers}.csv"
        out_path = os.path.join(GENERATED_DIR, out_name)
        flattened_rows = []

        for song in works:
            row = {
                'id': song.get('id'),
                'title': _normalize(song.get('title')),
                'song_code': song.get('songCode'),
                'duration': song.get('duration'),
                'is_complete': song.get('isComplete'),
                'language_code': song.get('languageCode'),
                'iswc': song.get('iswc'),
                'last_updated': song.get('lastUpdated'),
                'total_known_shares': song.get('totalKnownShares'),
                'source_id': song.get('sourceId'),
                'property_id': song.get('propertyId')
            }

            writers = song.get('writers', [])
            writer_names, writer_ipis = [], []
            for w in writers:
                full_name = _normalize(f"{w.get('firstName', '')} {w.get('lastName', '')}")
                if full_name.strip():
                    writer_names.append(full_name)
                if w.get('ipiNumber'):
                    writer_ipis.append(w['ipiNumber'])
            row['writers'] = ' | '.join(writer_names)
            row['writer_ipi_numbers'] = ' | '.join(writer_ipis)
            row['writers_count'] = len(writers)

            publishers = song.get('originalPublishers', [])
            pub_names, pub_shares = [], []
            for p in publishers:
                pub_names.append(_normalize(p.get('publisherName', '')))
                if p.get('publisherShare'):
                    pub_shares.append(str(p['publisherShare']))
            row['publishers'] = ' | '.join(pub_names)
            row['publisher_shares'] = ' | '.join(pub_shares)
            row['publishers_count'] = len(publishers)

            matched_recordings = song.get('matchedRecordings', {})
            row['matched_recordings_count'] = matched_recordings.get('count', 0)
            recs = matched_recordings.get('recordings', [])
            if recs:
                dsps = list(set([r.get('dsp', '') for r in recs if r.get('dsp')]))
                row['dsps'] = ' | '.join(dsps)
                artists = list(set([
                    _normalize(r.get('recordingDisplayArtistName', ''))
                    for r in recs if r.get('recordingDisplayArtistName')
                ]))
                row['recording_artists'] = ' | '.join(artists[:3])
            else:
                row['dsps'] = ''
                row['recording_artists'] = ''

            alt_titles = song.get('alternativeTitles', [])
            row['alternative_titles_count'] = len(alt_titles)

            flattened_rows.append(row)

        df = pd.DataFrame(flattened_rows)
        df = df.sort_values(by='title', ascending=True)
        df = df.fillna("")  # ✅ ensure no NaN
        df.to_csv(out_path, index=False, encoding='utf-8-sig')

        # Step 4 - Return preview (limit first 50 rows)
        preview = df.fillna("").head(50).to_dict(orient="records")

        return {
            "message": f"✅ CSV created with {len(df)} rows",
            "download_path": f"/download/{out_name}",
            "columns": list(df.columns),
            "data": preview
        }

    except Exception as e:
        return JSONResponse({"error": f"Fetch failed: {e}"}, status_code=400)

