import requests

from .auth import get_token, auth_header
from .search_album_versions import get_album_metadata


def search_duplicate_tracks(track_name: str, artist_name: str, limit=20) -> list:
    token = get_token()
    headers = auth_header(token)

    query = f'track:"{track_name}" artist:"{artist_name}"'
    url = "https://api.spotify.com/v1/search"
    params = {
        "q": query,
        "type": "track",
        "limit": limit
    }

    response = requests.get(url, headers=headers, params=params, timeout=15)
    if response.status_code != 200:
        raise RuntimeError(f"Spotify search failed: {response.status_code} - {response.text}")

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(f"Spotify track search returned invalid JSON: {response.text[:200]}") from exc

    tracks = payload.get("tracks", {}).get("items", [])
    duplicates = []
    album_meta_cache = {}

    for item in tracks:
        # Match on exact title (case-insensitive)
        if item.get("name", "").lower() != track_name.lower():
            continue

        # Match artist name anywhere in list (case-insensitive partial match allowed)
        artist_matches = [
            a["name"].lower() for a in item.get("artists", [])
            if artist_name.lower() in a["name"].lower()
        ]
        if not artist_matches:
            continue

        album = item.get("album", {})
        album_id = album.get("id")
        album_meta = {}
        if album_id:
            if album_id not in album_meta_cache:
                album_meta_cache[album_id] = get_album_metadata(album_id, headers)
            album_meta = album_meta_cache.get(album_id) or {}
        duplicates.append({
            "track_id": item["id"],
            "title": item["name"],
            "explicit": item.get("explicit", False),
            "duration_ms": item.get("duration_ms"),
            "release_date": album.get("release_date"),
            "album": album.get("name"),
            "album_id": album_id,
            "isrc": item.get("external_ids", {}).get("isrc", "N/A"),
            "url": item.get("external_urls", {}).get("spotify"),
            "artists": [a["name"] for a in item.get("artists", [])],
            "label": album_meta.get("label") or "N/A",
            "upc": album_meta.get("upc") or "N/A",
            "copyrights": album_meta.get("copyrights") or [],
        })

    return duplicates
