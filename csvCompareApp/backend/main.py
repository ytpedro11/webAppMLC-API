# main.py
from urllib import response
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query, Path
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
import pandas as pd
import os
import io
import time
from typing import List, Optional
from fastapi.staticfiles import StaticFiles

from module.filter_upload_csv import router as filter_upload_router
from module.spotify.webApi.get_artist import search_artists_api
from module.spotify.webApi.searchALLalbums import fetch_artist_releases
from module.spotify.webApi.search_album_versions import search_album_versions
from module.spotify.webApi.search_albums_audit import search_album_audit
from module.spotify.webApi.search_albums_fallback import search_album_versions_fallback
from module.spotify.webApi.search_duplicate_tracks import search_duplicate_tracks
from pydantic import BaseModel


class SpotifyAuditRequest(BaseModel):
    artist_id: str
    artist_name: str

def remove_apostrophes(text: str) -> str:
    return text.replace("'", "") if text else ""


def _collect_album_versions(entries, default_artist: str):
    seen = set()
    collected = []
    for release in entries:
        title = release.get("name")
        if not title:
            continue
        key = title.strip().lower()
        if key in seen:
            continue
        seen.add(key)
        artist_names = [
            artist.get("name")
            for artist in release.get("artists", [])
            if artist.get("name")
        ]
        artist_for_search = artist_names[0] if artist_names else default_artist
        matches = search_album_audit(title, artist_for_search, limit=20)
        if matches:
            collected.append({
                "name": title,
                "versions": matches,
                "artist": artist_for_search,
            })
    return collected

def _album_matches_to_track_versions(album_matches, release_title: str, default_artist: str):
    """
    Convert album-level matches into track-style version entries so the frontend table
    can show track id, ISRC, album name, etc.
    """
    if not album_matches:
        return []

    versions = []
    normalized_title = (release_title or "").strip().lower()
    for album in album_matches:
        album_name = album.get("name") or release_title
        album_id = album.get("id")
        release_date = album.get("release_date")
        album_url = album.get("url")
        fallback_isrc = album.get("upc", "N/A")
        label = album.get("label") or "N/A"
        upc = album.get("upc") or "N/A"
        copyrights = album.get("copyrights") or []
        track_candidates = album.get("tracks") or []

        matched_tracks = [
            track for track in track_candidates
            if (track.get("title") or "").strip().lower() == normalized_title
        ]
        if not matched_tracks:
            matched_tracks = track_candidates or [{}]

        for track in matched_tracks:
            versions.append({
                "track_id": track.get("track_id") or album_id,
                "title": track.get("title") or release_title,
                "explicit": track.get("explicit", album.get("explicit", False)),
                "duration_ms": track.get("duration_ms"),
                "release_date": release_date,
                "album": album_name,
                "album_id": album_id,
                "isrc": track.get("isrc") or fallback_isrc,
                "url": track.get("url") or album_url,
                "artists": track.get("artists") or album.get("artists") or [default_artist],
                "label": label,
                "upc": upc,
                "copyrights": copyrights,
            })
    return versions


app = FastAPI(title="CSV Comparison Backend")

app.include_router(filter_upload_router)

# 👇 Define the absolute path to your frontend folder
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")

# 👇 Mount static files (JS, CSS, images, etc.)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

# 👇 Serve the home page for the root route
@app.get("/")
async def serve_index():
    index_path = os.path.join(FRONTEND_DIR, "home.html")
    return FileResponse(index_path)


@app.get("/index.html")
async def serve_audit_tool():
    """Serve the main audit tool UI."""
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/spotify.html")
async def serve_spotify_tool():
    """Serve the Spotify-style artist search."""
    return FileResponse(os.path.join(FRONTEND_DIR, "spotify.html"))


@app.get("/spotify/search")
async def spotify_search_artist(
    q: str = Query(..., min_length=1, description="Artist name, keyword, or Spotify ID"),
    mode: str = Query("name", regex="^(name|id)$"),
    limit: int = Query(5, ge=1, le=25),
):
    """
    Proxy to the Spotify API to search for artists.
    Returns key metadata so the frontend can show cards and deep-link to Spotify.
    """
    try:
        results = search_artists_api(q, limit=limit, mode=mode)
        return {
            "query": q,
            "count": len(results),
            "results": results,
            "mode": mode,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Spotify lookup failed: {exc}") from exc


@app.get("/spotify/artist/{artist_id}/releases")
async def spotify_artist_releases(artist_id: str = Path(..., min_length=10)):
    """
    Fetch albums and singles for a given artist from Spotify.
    """
    if not artist_id:
         raise HTTPException(status_code=400, detail="Artist ID is required.")
    try:
        releases = fetch_artist_releases(artist_id)
        return {
            "artist_id": artist_id,
            "albums": releases.get("albums", []),
            "singles": releases.get("singles", []),
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Spotify releases lookup failed: {exc}") from exc


@app.post("/spotify/artist/audit")
async def spotify_audit_artist(payload: SpotifyAuditRequest):
    """Run duplicate-release audit for an artist."""
    try:
        releases = fetch_artist_releases(payload.artist_id)
        album_entries = releases.get("albums", [])
        album_versions = _collect_album_versions(album_entries, payload.artist_name)
        return {
            "artist_name": payload.artist_name,
            "album_audit": album_versions,
            "single_audit": [],
            "total_album_titles": len(album_entries),
            "total_single_titles": 0,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Spotify audit failed: {exc}") from exc

# @app.post("/spotify/artist/audit") #using the original full audit function - type album
# async def spotify_audit_artist(payload: SpotifyAuditRequest):
#     """Run duplicate-release audit for an artist."""
#     try:
#         releases = fetch_artist_releases(payload.artist_id)
#         album_entries = releases.get("albums", [])
#         print(f"[Audit] Found {len(album_entries)} albums for artist '{payload.artist_name}'")
#         def collect_versions(entries):
#             seen = set()
#             collected = []
#             for release in entries:
#                 title = release.get("name")
#                 if not title:
#                     continue
#                 key = title.strip().lower()
#                 if key in seen:
#                     continue
#                 seen.add(key)
#                 artist_names = [
#                     artist.get("name")
#                     for artist in release.get("artists", [])
#                     if artist.get("name")
#                 ]
#                 artist_for_search = artist_names[0] if artist_names else payload.artist_name
#                 matches = search_album_versions(title, artist_for_search, limit=20)
#                 if matches:
#                     collected.append({
#                         "name": title,
#                         "versions": matches,
#                         "artist": artist_for_search,
#                     })
#             return collected

#         album_versions = collect_versions(album_entries)
#         return {
#             "artist_name": payload.artist_name,
#             "album_audit": album_versions,
#             "single_audit": [],
#             "total_album_titles": len(album_entries),
#             "total_single_titles": 0,
#         }
#     except Exception as exc:
#         raise HTTPException(status_code=502, detail=f"Spotify audit failed: {exc}") from exc


@app.post("/spotify/artist/audit/singles")
async def spotify_audit_artist_singles(payload: SpotifyAuditRequest):
    """Run duplicate track detection for singles."""
    try:
        releases = fetch_artist_releases(payload.artist_id)
        single_entries = releases.get("singles", [])

        seen = set()
        single_versions = []
        for release in single_entries:
            title = release.get("name")
            if not title:
                continue
            release_id = release.get("id") or release.get("album_id") or release.get("release_date")
            key = f"{title.strip().lower()}__{release_id or ''}"
            if key in seen:
                continue
            seen.add(key)
            artist_names = [
                artist.get("name")
                for artist in release.get("artists", [])
                if artist.get("name")
            ]
            artist_for_search = artist_names[0] if artist_names else payload.artist_name
            album_matches = search_album_versions(title, artist_for_search, limit=20)
            matches = _album_matches_to_track_versions(album_matches, title, artist_for_search)

            if not matches:
                normalized_title = remove_apostrophes(title)
                album_matches = search_album_versions_fallback(normalized_title, artist_for_search, limit=10)
                matches = _album_matches_to_track_versions(album_matches, title, artist_for_search)

            if not matches:
                matches = search_duplicate_tracks(title, artist_for_search, limit=20)

            if matches:
                single_versions.append({
                    "name": title,
                    "artist": artist_for_search,
                    "versions": matches,
                })
            else:
                print(f" [singles audit] no matches for '{title}' (artist: {artist_for_search})")

        return {
            "artist_name": payload.artist_name,
            "album_audit": [],
            "single_audit": single_versions,
            "total_album_titles": len(releases.get("albums", [])),
            "total_single_titles": len(single_entries),
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Spotify singles audit failed: {exc}") from exc


@app.post("/spotify/artist/audit/main/albums") #main artist albums only
async def spotify_audit_artist_main_albums(payload: SpotifyAuditRequest):
    """Run album audit only on releases where the artist is the primary artist."""
    try:
        releases = fetch_artist_releases(payload.artist_id)
        album_entries = [
            album
            for album in releases.get("albums", [])
            if album.get("main_artist")
        ]
        album_versions = _collect_album_versions(album_entries, payload.artist_name)
        return {
            "artist_name": payload.artist_name,
            "album_audit": album_versions,
            "single_audit": [],
            "total_album_titles": len(album_entries),
            "total_single_titles": 0,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Spotify main albums audit failed: {exc}") from exc


# @app.post("/spotify/artist/audit/main/tracks")
# async def spotify_audit_artist_main_singles(payload: SpotifyAuditRequest):
#     """Run singles audit only on releases where the artist is the primary artist."""
#     try:
#         releases = fetch_artist_releases(payload.artist_id)
#         single_entries = [
#             single
#             for single in releases.get("singles", [])
#             if single.get("main_artist")
#         ]
#         single_entries = [
#             single for single in releases.get("singles", []) if single.get("main_artist")
#         ]

#         for idx, single in enumerate(single_entries, start=1):
#             print(f"[Main singles audit] {idx}. {single.get('name')}")
#         seen = set()
#         single_versions = []
#         for release in single_entries:
#             title = release.get("name")
#             if not title:
#                 continue
#             release_id = release.get("id") or release.get("album_id") or release.get("release_date")
#             key = f"{title.strip().lower()}__{release_id or ''}"
#             if key in seen:
#                 continue
#             seen.add(key)
#             artist_names = [
#                 artist.get("name")
#                 for artist in release.get("artists", [])
#                 if artist.get("name")
#             ]
#             artist_for_search = artist_names[0] if artist_names else payload.artist_name
#             matches = search_album_versions(title, artist_for_search, limit=20)
#             if matches:
#                 single_versions.append({
#                     "name": title,
#                     "artist": artist_for_search,
#                     "versions": matches,
#                 })
#             else:
#                 print(f"[Singles audit] no matches for '{title}' (artist: {artist_for_search})")
#                 # 🔧 Normalize the title by removing apostrophes before fallback search
#                 normalized_title = remove_apostrophes(title)
#                 print(f" [Singles audit] trying fallback search for '{normalized_title}'")
#                 album_matches = search_album_versions_fallback(normalized_title, artist_for_search, limit=10)
#                 if album_matches:
#                     fallback_versions = []
#                     for album in album_matches:
#                         fallback_versions.append({
#                             "track_id": album.get("id"),
#                             "title": album.get("name"),
#                             "explicit": album.get("explicit", False),
#                             "duration_ms": None,
#                             "release_date": album.get("release_date"),
#                             "album": album.get("name"),
#                             "album_id": album.get("id"),
#                             "isrc": album.get("upc", "N/A"),
#                             "url": album.get("external_url") or album.get("url"),
#                             "artists": [artist_for_search],
#                         })
#                     single_versions.append({
#                         "name": title,
#                         "artist": artist_for_search,
#                         "versions": fallback_versions,
#                     })

#         return {
#             "artist_name": payload.artist_name,
#             "album_audit": [],
#             "single_audit": single_versions,
#             "total_album_titles": len(releases.get("albums", [])),
#             "total_single_titles": len(single_entries),
#         }
#     except Exception as exc:
#         raise HTTPException(status_code=502, detail=f"Spotify main singles audit failed: {exc}") from exc

@app.post("/spotify/artist/audit/main/tracks")
async def spotify_audit_artist_singles(payload: SpotifyAuditRequest):
    """Run duplicate track detection for singles."""
    try:
        releases = fetch_artist_releases(payload.artist_id)
        single_entries = releases.get("singles", [])

        seen = set()
        single_versions = []
        for release in single_entries:
            title = release.get("name")
            if not title:
                continue
            release_id = release.get("id") or release.get("album_id") or release.get("release_date")
            key = f"{title.strip().lower()}__{release_id or ''}"
            if key in seen:
                continue
            seen.add(key)
            artist_names = [
                artist.get("name")
                for artist in release.get("artists", [])
                if artist.get("name")
            ]
            artist_for_search = artist_names[0] if artist_names else payload.artist_name
            matches = search_duplicate_tracks(title, artist_for_search, limit=20)
            if matches:
                single_versions.append({
                    "name": title,
                    "artist": artist_for_search,
                    "versions": matches,
                })
            else:
                print(f" [singles audit] no matches for '{title}' (artist: {artist_for_search})")
                album_matches = search_album_versions(title, artist_for_search, limit=10)
                if album_matches:
                    fallback_versions = []
                    for album in album_matches:
                        fallback_versions.append({
                            "track_id": album.get("id"),
                            "title": album.get("name"),
                            "explicit": album.get("explicit", False),
                            "duration_ms": None,
                            "release_date": album.get("release_date"),
                            "album": album.get("name"),
                            "album_id": album.get("id"),
                            "isrc": album.get("upc", "N/A"),
                            "url": album.get("external_url") or album.get("url"),
                            "artists": [artist_for_search],
                        })
                    single_versions.append({
                        "name": title,
                        "artist": artist_for_search,
                        "versions": fallback_versions,
                    })

        return {
            "artist_name": payload.artist_name,
            "album_audit": [],
            "single_audit": single_versions,
            "total_album_titles": len(releases.get("albums", [])),
            "total_single_titles": len(single_entries),
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Spotify singles audit failed: {exc}") from exc



@app.post("/spotify/artist/audit/main/singles")
async def spotify_audit_artist_main_singles(payload: SpotifyAuditRequest):
    """Run singles audit only on releases where the artist is the primary artist."""
    try:
        releases = fetch_artist_releases(payload.artist_id)
        single_entries = [
            single
            for single in releases.get("singles", [])
            if single.get("main_artist")
        ]
        single_entries = [
            single for single in releases.get("singles", []) if single.get("main_artist")
        ]

        for idx, single in enumerate(single_entries, start=1):
            print(f"[Main singles audit] {idx}. {single.get('name')}")
        seen = set()
        single_versions = []
        for release in single_entries:
            title = release.get("name")
            if not title:
                continue
            release_id = release.get("id") or release.get("album_id") or release.get("release_date")
            key = f"{title.strip().lower()}__{release_id or ''}"
            if key in seen:
                continue
            seen.add(key)
            artist_names = [
                artist.get("name")
                for artist in release.get("artists", [])
                if artist.get("name")
            ]
            artist_for_search = artist_names[0] if artist_names else payload.artist_name
            album_matches = search_album_versions(title, artist_for_search, limit=20)
            matches = _album_matches_to_track_versions(album_matches, title, artist_for_search)

            if not matches:
                normalized_title = remove_apostrophes(title)
                album_matches = search_album_versions_fallback(normalized_title, artist_for_search, limit=10)
                matches = _album_matches_to_track_versions(album_matches, title, artist_for_search)

            if not matches:
                matches = search_duplicate_tracks(title, artist_for_search, limit=20)

            if matches:
                single_versions.append({
                    "name": title,
                    "artist": artist_for_search,
                    "versions": matches,
                })
            else:
                print(f"[Singles audit] no matches for '{title}' (artist: {artist_for_search})")

        return {
            "artist_name": payload.artist_name,
            "album_audit": [],
            "single_audit": single_versions,
            "total_album_titles": len(releases.get("albums", [])),
            "total_single_titles": len(single_entries),
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Spotify main singles audit failed: {exc}") from exc


# CORS (adjust if you serve index.html from another origin)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://127.0.0.1:8000", "http://localhost:5500", "http://localhost:8000", "https://*.ngrok-free.app", "*"],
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
        
        set1 = set(df1_key)
        set2 = set(df2_key)
        both = set1 & set2
        file1_name = file1.filename
        file2_name = file2.filename
        
        # ✅ Print total row count
        rows_file1 = len(df1)
        rows_file2 = len(df2)
        print(f"📄 {file1_name} has {rows_file1} total rows")
        print(f"📄 {file2_name} has {rows_file2} total rows")
        print(f"📘 {file1_name} has {len(set1)} unique values in '{col1}'")
        print(f"📗 {file2_name} has {len(set2)} unique values in '{col2}'")
        print(f"📗 total has {rows_file1 + rows_file2}")
        print(f"🤝 {len(both)} values appear in both files")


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
        in_1_col = f"In_{type1}" #como se ve en el 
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
            "download_path": f"/download/{out_name}",
            "file1_unique_count": len(set1),
            "file2_unique_count": len(set2),
            "both_count": len(both),
        }
    except Exception as e:
        return JSONResponse({"error": f"Comparison failed: {e}"}, status_code=400)

# @app.post("/compare/")
# async def compare(
#     file1: UploadFile = File(...),
#     file2: UploadFile = File(...),
#     type1: str = Form(...),
#     type2: str = Form(...),
#     col1: str = Form(...),
#     col2: str = Form(...),
#     display_col1: Optional[str] = Form(""),
#     display_col2: Optional[str] = Form(""),
# ):
#     """
#     Compare two CSVs on selected columns.
#     Returns:
#       • Counts of only_in_1 / only_in_2 / in_both
#       • Preview tables for each (max 50 rows)
#       • Full downloadable CSV with category column
#     """
#     try:
#         df1 = _read_csv_upload(file1)
#         df2 = _read_csv_upload(file2)

#         # Validate chosen columns exist
#         if col1 not in df1.columns:
#             return JSONResponse({"error": f"'{col1}' not found in File 1"}, status_code=400)
#         if col2 not in df2.columns:
#             return JSONResponse({"error": f"'{col2}' not found in File 2"}, status_code=400)

#         # Normalize keys
#         df1["_key"] = _normalize_series(df1[col1])
#         df2["_key"] = _normalize_series(df2[col2])

#         # Compute key sets
#         keys1, keys2 = set(df1["_key"]), set(df2["_key"])
#         only_in_1_keys = keys1 - keys2
#         only_in_2_keys = keys2 - keys1
#         in_both_keys = keys1 & keys2

#         # Split into groups
#         df_only1 = df1[df1["_key"].isin(only_in_1_keys)].copy()
#         df_only2 = df2[df2["_key"].isin(only_in_2_keys)].copy()
#         df_both = df1[df1["_key"].isin(in_both_keys)].copy()

#         # Add category
#         df_only1["Category"] = f"Only in {type1}"
#         df_only2["Category"] = f"Only in {type2}"
#         df_both["Category"] = "In Both"

#         # Merge for full CSV
#         merged_all = pd.concat([df_only1, df_only2, df_both], ignore_index=True)

#         # Save full CSV
#         ts = time.strftime("%Y%m%d-%H%M%S")
#         out_name = f"compare_{type1}_{type2}_{ts}.csv"
#         out_path = os.path.join(GENERATED_DIR, out_name)
#         merged_all.to_csv(out_path, index=False, encoding="utf-8-sig")

#         # Function for limited preview
#         def preview(df):
#             return df.fillna("").head(50).to_dict(orient="records")

#         return {
#             "message": f"✅ Comparison complete — CSV saved as {out_name}",
#             "download_path": f"/download/{out_name}",
#             "only_in_1_count": len(df_only1),
#             "only_in_2_count": len(df_only2),
#             "in_both_count": len(df_both),
#             "columns": list(df1.columns),
#             "only_in_1": preview(df_only1),
#             "only_in_2": preview(df_only2),
#             "in_both": preview(df_both),
#         }

#     except Exception as e:
#         return JSONResponse({"error": f"Comparison failed: {e}"}, status_code=400)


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
async def fetch_and_convert(
    writerNameNumbers: str = Form(""),
    writerFullNames: str = Form("")
):
    """
    Fetch works from MLC API by either writerNameNumbers (IPI) or writerFullNames (writer name).
    Returns: CSV file + preview of first 50 rows.
    """
    try:
        # ---------------- Detect search type ----------------
        if writerNameNumbers.strip():
            search_field = "writerNameNumbers"
            search_value = writerNameNumbers.strip()
        elif writerFullNames.strip():
            search_field = "writerFullNames"
            search_value = writerFullNames.strip()
        else:
            return JSONResponse({"error": "Please provide either a writer IPI or a writer full name."}, status_code=400)

        # ---------------- Step 1: Probe for totalElements ----------------
        probe_url = f"{BASE_URL}?page=0&size=1"
        body = {search_field: search_value}
        probe = requests.post(probe_url, headers=HEADERS, json=body)
        if probe.status_code != 200:
            return JSONResponse({"error": f"API probe failed: {probe.text}"}, status_code=400)

        data_probe = probe.json()
        total_elements = data_probe.get("totalElements", 0)
        if total_elements == 0:
            return JSONResponse({"error": f"No works found for {search_field}: {search_value}"}, status_code=404)

        # ---------------- Step 2: Fetch all results ----------------
        full_url = f"{BASE_URL}?page=0&size={total_elements}"
        full_resp = requests.post(full_url, headers=HEADERS, json=body)
        if full_resp.status_code != 200:
            return JSONResponse({"error": f"API fetch failed: {full_resp.text}"}, status_code=400)

        works = full_resp.json().get("content", [])
        if not works:
            return JSONResponse({"error": "Empty content returned"}, status_code=404)

        # ---------------- Step 3: Flatten + Save CSV ----------------
        out_name = f"mlc_{search_value.replace(' ', '_')}.csv"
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
        df = df.sort_values(by='title', ascending=True).fillna("")
        df.to_csv(out_path, index=False, encoding='utf-8-sig')

        # Step 4 - Return preview + include full count
        total_rows = len(df)
        preview_limit = 50
        preview = df.fillna("").head(preview_limit).to_dict(orient="records")

        return {
            "message": f"✅ CSV created with {total_rows} rows",
            "total_rows": total_rows,
            "preview_limit": preview_limit,
            "download_path": f"/download/{out_name}",
            "columns": list(df.columns),
            "data": preview
        }

    except Exception as e:
        return JSONResponse({"error": f"Fetch failed: {e}"}, status_code=400)
    
@app.post("/search/artist/")
async def search_artist(
    writerNameNumbers: str = Form(""),
    writerFullNames: str = Form(""),
    save_csv: bool = Form(True)
):
    """
    Search the MLC API by Writer Name or IPI number.
    Returns total, preview (first 50 rows), and downloadable CSV.
    """
    try:
        BASE_URL = "https://api.ptl.themlc.com/api2v/public/search/works"
        HEADERS = {"Content-Type": "application/json", "Accept": "application/json"}

        # --- Step 1: Detect which field to use ---
        if writerNameNumbers.strip():
            search_field = "writerNameNumbers"
            search_value = writerNameNumbers.strip()
        elif writerFullNames.strip():
            search_field = "writerFullNames"
            search_value = writerFullNames.strip()
        else:
            return JSONResponse({"error": "Provide either writer IPI or full name."}, status_code=400)

        # --- Step 2: Probe totalElements ---
        probe_url = f"{BASE_URL}?page=0&size=1"
        probe_resp = requests.post(probe_url, headers=HEADERS, json={search_field: search_value})
        if probe_resp.status_code != 200:
            return JSONResponse({"error": f"Probe failed: {probe_resp.text[:200]}"}, status_code=400)

        try:
            total = probe_resp.json().get("totalElements", 0)
        except Exception:
            return JSONResponse({"error": f"Invalid response from MLC: {probe_resp.text[:200]}"}, status_code=400)

        if total == 0:
            return {"message": f"No works found for {search_value}", "total": 0}

        # --- Step 3: Fetch all works ---
        full_url = f"{BASE_URL}?page=0&size={total}"
        full_resp = requests.post(full_url, headers=HEADERS, json={search_field: search_value})
        if full_resp.status_code != 200:
            return JSONResponse({"error": f"Fetch failed: {full_resp.text[:200]}"}, status_code=400)

        try:
            works = full_resp.json().get("content", [])
        except Exception:
            return JSONResponse({"error": f"Invalid JSON response: {full_resp.text[:200]}"}, status_code=400)

        if not works:
            return JSONResponse({"error": "No works returned from MLC API."}, status_code=404)

        # --- Step 4: Flatten for CSV ---
        flattened_rows = []
        for song in works:
            row = {
                "id": song.get("id"),
                "title": song.get("title"),
                "song_code": song.get("songCode"),
                "is_complete": song.get("isComplete"),
                "language_code": song.get("languageCode"),
                "iswc": song.get("iswc"),
                "last_updated": song.get("lastUpdated"),
                "total_known_shares": song.get("totalKnownShares"),
            }

            # Writers
            writers = song.get("writers", [])
            writer_names = [
                f"{w.get('firstName', '')} {w.get('lastName', '')}".strip()
                for w in writers if w.get("firstName") or w.get("lastName")
            ]
            writer_ipis = [w.get("ipiNumber") for w in writers if w.get("ipiNumber")]
            row["writers"] = " | ".join(writer_names)
            row["writer_ipi_numbers"] = " | ".join(writer_ipis)
            row["writers_count"] = len(writers)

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

            # Alternative titles
            row["alternative_titles_count"] = len(song.get("alternativeTitles", []))

            flattened_rows.append(row)

        # --- Step 5: Create DataFrame + CSV ---
        df = pd.DataFrame(flattened_rows).fillna("")
        df = df.sort_values(by="title", ascending=True)
        csv_name = f"artist_{search_value.replace(' ', '_')}.csv"
        csv_path = os.path.join(GENERATED_DIR, csv_name)
        # if save_csv:
        #     df.to_csv(csv_path, index=False, encoding="utf-8-sig")
        df.to_csv(csv_path, index=False, encoding="utf-8-sig")

        # --- Step 6: Return preview + download path ---
        preview_limit = 50
        preview = df.head(preview_limit).to_dict(orient="records")

        return {
            "message": f"✅ {total} works found for {search_value}",
            "search_field": search_field,
            "search_value": search_value,
            "total": total,
            "columns": list(df.columns),
            "preview": preview,
            "download_path": f"/download/{csv_name}",
        }

    except Exception as e:
        return JSONResponse({"error": f"Search failed: {e}"}, status_code=400)

# @app.post("/search/writer/suggestions/")
# async def search_writer_suggestions(searchTerm: str = Form(...)):
#     """
#     Suggest writers by full name (autocomplete).
#     """
#     try:
#         url = "https://api.ptl.themlc.com/api2v/public/search/writers/suggestions"
#         params = {"property": "fullName", "searchTerm": searchTerm}
#         headers = {
#             "User-Agent": "Mozilla/5.0",
#             "Accept": "application/json"
#         }

#         resp = requests.get(url, headers=headers, params=params)
#         if not resp.ok:
#             return JSONResponse(
#                 {"error": f"API returned {resp.status_code}", "detail": resp.text},
#                 status_code=resp.status_code
#             )

#         data = response.json()
#         for suggestion in data:
#             print(suggestion)
#         return {"count": len(data), "results": suggestion}

#     except Exception as e:
#         return JSONResponse({"error": f"Fetch failed: {e}"}, status_code=400)

import csv

@app.post("/search/writer/suggestions/")
async def search_writer_suggestions(searchTerm: str = Form(...)):
    """
    Suggest writers by full name (autocomplete) from MLC API.
    """
    try:
        url = "https://api.ptl.themlc.com/api2v/public/search/writers/suggestions"
        params = {"property": "fullName", "searchTerm": searchTerm}
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json"
        }

        resp = requests.get(url, headers=headers, params=params)
        if not resp.ok:
            return JSONResponse(
                {"error": f"API returned {resp.status_code}", "detail": resp.text},
                status_code=resp.status_code
            )

        # ✅ Expect a list of strings
        data = resp.json()
        if not isinstance(data, list):
            return JSONResponse({"error": "Unexpected API response format"}, status_code=500)

        # Print each suggestion
        for suggestion in data:
            print(suggestion)
            
        return {
            "count": len(data),
            "results": data,
            # "csv_path": f"/download/{filename}"
        }

    except Exception as e:
        return JSONResponse({"error": f"Fetch failed: {e}"}, status_code=400)

@app.post("/search/writer/details/")
async def search_writer_details(searchTerm: str = Form(...)):
    """
    Use writer suggestions to find matching names.
    - If one result: return that single suggestion (no auto-fetch)
    - If multiple results: return all suggestions for user selection
    """
    try:
        # Step 1 - Query MLC API for writer name suggestions
        suggestion_url = "https://api.ptl.themlc.com/api2v/public/search/writers/suggestions"
        params = {"property": "fullName", "searchTerm": searchTerm}
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
        suggestion_resp = requests.get(suggestion_url, headers=headers, params=params)

        if not suggestion_resp.ok:
            return JSONResponse(
                {"error": f"Suggestions failed: {suggestion_resp.text}"},
                status_code=suggestion_resp.status_code
            )

        suggestions = suggestion_resp.json()
        if not isinstance(suggestions, list) or len(suggestions) == 0:
            return JSONResponse({"error": "No writer suggestions found."}, status_code=404)

        # Step 2 - Handle single or multiple suggestions
        if len(suggestions) == 1:
            return {
                "mode": "single",
                "suggestions": suggestions,
                "message": f"1 writer found: {suggestions[0]}. Please confirm or search directly."
            }

        # Step 3 - Multiple results → show list for selection
        return {
            "mode": "multiple",
            "suggestions": suggestions,
            "message": f"{len(suggestions)} writers found. Please select one or more."
        }

    except Exception as e:
        return JSONResponse({"error": f"Search failed: {e}"}, status_code=400)

@app.post("/merge/csvs/")
async def merge_csvs(paths: List[str] = Form(...)):
    """
    Merge multiple CSVs from /generated into one combined file.
    """
    try:
        combined_df = pd.DataFrame()

        for rel_path in paths:
            # Normalize path like "/download/artist_janae_wherry.csv"
            file_name = os.path.basename(rel_path)
            file_path = os.path.join(GENERATED_DIR, file_name)

            if not os.path.exists(file_path):
                continue

            df = pd.read_csv(file_path)
            df.insert(0, "source_file", file_name)  # add column for tracking origin
            combined_df = pd.concat([combined_df, df], ignore_index=True)

        if combined_df.empty:
            return JSONResponse({"error": "No CSVs found to merge."}, status_code=400)

        out_name = f"artists_combined_{time.strftime('%Y%m%d-%H%M%S')}.csv"
        out_path = os.path.join(GENERATED_DIR, out_name)
        combined_df.to_csv(out_path, index=False, encoding="utf-8")

        return {"message": "✅ CSVs merged successfully.", "download_path": f"/download/{out_name}"}
    except Exception as e:
        return JSONResponse({"error": f"Merge failed: {e}"}, status_code=400)

@app.post("/fetch/counts/") #for the comparison ipi number vs name
async def fetch_counts(
    writerNameNumbers: str = Form(""),
    writerFullNames: str = Form("")
):
    """
    Fetch totalElements count from MLC API for both writer IPI and writer name (if provided).
    Returns only the total count numbers, not the full dataset.
    """
    try:
        results = {}

        # Step 1 — Search by IPI
        if writerNameNumbers.strip():
            ipi_body = {"writerNameNumbers": writerNameNumbers.strip()}
            probe = requests.post(f"{BASE_URL}?page=0&size=1", headers=HEADERS, json=ipi_body)
            if probe.status_code == 200:
                ipi_total = probe.json().get("totalElements", 0)
                results["ipi_total"] = ipi_total
            else:
                results["ipi_total"] = f"❌ Error: {probe.text[:120]}"

        # Step 2 — Search by full name
        if writerFullNames.strip():
            name_body = {"writerFullNames": writerFullNames.strip()}
            probe = requests.post(f"{BASE_URL}?page=0&size=1", headers=HEADERS, json=name_body)
            if probe.status_code == 200:
                name_total = probe.json().get("totalElements", 0)
                results["name_total"] = name_total
            else:
                results["name_total"] = f"❌ Error: {probe.text[:120]}"

        if not results:
            return JSONResponse({"error": "Please provide either writerNameNumbers or writerFullNames."}, status_code=400)

        print(f"🧾 MLC Counts: {results}")  # ✅ Debug print in console

        return results

    except Exception as e:
        return JSONResponse({"error": f"Fetch count failed: {e}"}, status_code=400)


@app.post("/fetch/diff/")
async def fetch_diff(
    ipi_csv: str = Form(...),
    name_csv: str = Form(...),
    compare_column: str = Form("song_code")
):
    """
    Compare two existing CSVs (by IPI and by Name) and show differences.
    Returns lists of values only in one or the other.
    """
    try:
        ipi_path = os.path.join(GENERATED_DIR, ipi_csv)
        name_path = os.path.join(GENERATED_DIR, name_csv)

        if not os.path.exists(ipi_path) or not os.path.exists(name_path):
            return JSONResponse({"error": "One or both CSVs not found"}, status_code=404)

        df_ipi = pd.read_csv(ipi_path, dtype=str).fillna("")
        df_name = pd.read_csv(name_path, dtype=str).fillna("")

        if compare_column not in df_ipi.columns or compare_column not in df_name.columns:
            return JSONResponse({"error": f"Column '{compare_column}' not found in both files"}, status_code=400)

        ipi_values = set(df_ipi[compare_column])
        name_values = set(df_name[compare_column])

        only_in_ipi = sorted(list(ipi_values - name_values))
        only_in_name = sorted(list(name_values - ipi_values))
        in_both = sorted(list(ipi_values & name_values))

        return {
            "compare_column": compare_column,
            "only_in_ipi": only_in_ipi,
            "only_in_name": only_in_name,
            "in_both_count": len(in_both),
            "only_in_ipi_count": len(only_in_ipi),
            "only_in_name_count": len(only_in_name),
        }

    except Exception as e:
        return JSONResponse({"error": f"Diff comparison failed: {e}"}, status_code=400)


# @app.post("/fetch/fullcompare/")
# async def fetch_fullcompare(
#     writerNameNumbers: str = Form(...),
#     writerFullNames: str = Form(...)
# ):
#     """
#     Run both MLC fetches (by IPI and by Name), generate CSVs,
#     then return total counts and differences between them.
#     """
#     try:
#         # 1️⃣ Probe IPI count
#         probe_url = f"{BASE_URL}?page=0&size=1"
#         body_ipi = {"writerNameNumbers": writerNameNumbers}
#         probe_ipi = requests.post(probe_url, headers=HEADERS, json=body_ipi)
#         total_ipi = probe_ipi.json().get("totalElements", 0)

#         # 2️⃣ Probe Name count
#         body_name = {"writerFullNames": writerFullNames}
#         probe_name = requests.post(probe_url, headers=HEADERS, json=body_name)
#         total_name = probe_name.json().get("totalElements", 0)

#         # 3️⃣ Fetch full results for both
#         def fetch_all(body, total):
#             full_url = f"{BASE_URL}?page=0&size={total}"
#             resp = requests.post(full_url, headers=HEADERS, json=body)
#             if resp.status_code == 200:
#                 return resp.json().get("content", [])
#             return []

#         works_ipi = fetch_all(body_ipi, total_ipi)
#         works_name = fetch_all(body_name, total_name)

#         # 4️⃣ Save CSVs
#         ipi_csv = f"mlc_{writerNameNumbers}.csv"
#         name_csv = f"mlc_{writerFullNames}.csv"
#         ipi_path = os.path.join(GENERATED_DIR, ipi_csv)
#         name_path = os.path.join(GENERATED_DIR, name_csv)

#         def flatten(works):
#             rows = []
#             for s in works:
#                 rows.append({
#                     "id": s.get("id"),
#                     "title": s.get("title"),
#                     "song_code": s.get("songCode"),
#                     "is_complete": s.get("isComplete"),
#                     "last_updated": s.get("lastUpdated")
#                 })
#             return pd.DataFrame(rows).fillna("")

#         df_ipi = flatten(works_ipi)
#         df_name = flatten(works_name)
#         df_ipi.to_csv(ipi_path, index=False, encoding="utf-8-sig")
#         df_name.to_csv(name_path, index=False, encoding="utf-8-sig")

#         # 5️⃣ Compare differences
#         ipi_values = set(df_ipi["song_code"])
#         name_values = set(df_name["song_code"])
#         only_in_ipi = sorted(list(ipi_values - name_values))
#         only_in_name = sorted(list(name_values - ipi_values))
#         in_both = sorted(list(ipi_values & name_values))

#         return {
#             "writerNameNumbers": writerNameNumbers,
#             "writerFullNames": writerFullNames,
#             "total_ipi": total_ipi,
#             "total_name": total_name,
#             "in_both_count": len(in_both),
#             "only_in_ipi_count": len(only_in_ipi),
#             "only_in_name_count": len(only_in_name),
#             "only_in_ipi": only_in_ipi[:50],
#             "only_in_name": only_in_name[:50],
#             "ipi_csv": ipi_csv,
#             "name_csv": name_csv
#         }

#     except Exception as e:
#         return JSONResponse({"error": f"Full comparison failed: {e}"}, status_code=400)


@app.post("/fetch/fullcompare/")
async def fetch_fullcompare(
    writerNameNumbers: str = Form(...),
    writerFullNames: str = Form(...)
):
    """
    Run both MLC fetches (by IPI and by Name), generate CSVs,
    then return total counts and differences between them.
    """
    try:
        # 1️⃣ Probe IPI count
        probe_url = f"{BASE_URL}?page=0&size=1"
        body_ipi = {"writerNameNumbers": writerNameNumbers}
        probe_ipi = requests.post(probe_url, headers=HEADERS, json=body_ipi)
        total_ipi = probe_ipi.json().get("totalElements", 0)

        # 2️⃣ Probe Name count
        body_name = {"writerFullNames": writerFullNames}
        probe_name = requests.post(probe_url, headers=HEADERS, json=body_name)
        total_name = probe_name.json().get("totalElements", 0)

        # 3️⃣ Fetch full results for both
        def fetch_all(body, total):
            full_url = f"{BASE_URL}?page=0&size={total}"
            resp = requests.post(full_url, headers=HEADERS, json=body)
            if resp.status_code == 200:
                return resp.json().get("content", [])
            return []

        works_ipi = fetch_all(body_ipi, total_ipi)
        works_name = fetch_all(body_name, total_name)

        # 4️⃣ Save CSVs
        ipi_csv = f"mlc_{writerNameNumbers}.csv"
        name_csv = f"mlc_{writerFullNames}.csv"
        ipi_path = os.path.join(GENERATED_DIR, ipi_csv)
        name_path = os.path.join(GENERATED_DIR, name_csv)

        def flatten(works):
            rows = []
            for s in works:
                rows.append({
                    "id": s.get("id"),
                    "title": s.get("title"),
                    "song_code": s.get("songCode"),
                    "is_complete": s.get("isComplete"),
                    "last_updated": s.get("lastUpdated")
                })
            return pd.DataFrame(rows).fillna("")

        df_ipi = flatten(works_ipi)
        df_name = flatten(works_name)
        df_ipi.to_csv(ipi_path, index=False, encoding="utf-8-sig")
        df_name.to_csv(name_path, index=False, encoding="utf-8-sig")

        # 5️⃣ Compare differences
        ipi_values = set(df_ipi["song_code"])
        name_values = set(df_name["song_code"])
        only_in_ipi = sorted(list(ipi_values - name_values))
        only_in_name = sorted(list(name_values - ipi_values))
        in_both = sorted(list(ipi_values & name_values))

        return {
            "writerNameNumbers": writerNameNumbers,
            "writerFullNames": writerFullNames,
            "total_ipi": total_ipi,
            "total_name": total_name,
            "in_both_count": len(in_both),
            "only_in_ipi_count": len(only_in_ipi),
            "only_in_name_count": len(only_in_name),
            "only_in_ipi": only_in_ipi[:50],
            "only_in_name": only_in_name[:50],
            "ipi_csv": ipi_csv,
            "name_csv": name_csv
        }
    except Exception as e:
        return JSONResponse({"error": f"Full comparison failed: {e}"}, status_code=400)
