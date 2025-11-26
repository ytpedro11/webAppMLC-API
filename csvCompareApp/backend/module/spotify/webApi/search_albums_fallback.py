import requests
from .auth import get_token, auth_header


def get_album_metadata(album_id, headers):
    url = f"https://api.spotify.com/v1/albums/{album_id}"
    res = requests.get(url, headers=headers, timeout=10)

    if res.status_code != 200:
        return {
            "explicit": False,
            "label": "N/A",
            "upc": "N/A",
            "copyrights": [],
        }

    data = res.json()
    tracks = data.get("tracks", {}).get("items", [])
    explicit = any(track.get("explicit", False) for track in tracks)

    return {
        "explicit": explicit,
        "label": data.get("label", "N/A"),
        "upc": data.get("external_ids", {}).get("upc", "N/A"),
        "copyrights": [
            c.get("text", "") for c in data.get("copyrights", [])
        ]
    }


def search_album_versions_fallback(album_name, artist_name, limit=50):
    """
    Searches for all versions of a specific album by a specific artist,
    and enriches results with full metadata if duplicates are found.
    """
    token = get_token()
    headers = auth_header(token)

    url = 'https://api.spotify.com/v1/search'
    params = {
        'q': f'album:"{album_name}" artist:"{artist_name}"',
        'type': 'album',
        'limit': limit
    }

    response = requests.get(url, headers=headers, params=params, timeout=15)
    if response.status_code != 200:
        raise RuntimeError(f"Spotify album search failed: {response.status_code} - {response.text}")

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(f"Spotify album search returned invalid JSON: {response.text[:200]}") from exc

    albums = payload.get("albums", {}).get("items", [])

    # Only include exact name matches (case-insensitive)
    matches = [
        {
            "id": album["id"],
            "name": album["name"],
            "release_date": album["release_date"],
            "total_tracks": album["total_tracks"],
            "url": album["external_urls"]["spotify"],
            "artists": [a.get("name") for a in album.get("artists", []) if a.get("name")],
        }
        for album in albums
        # if album["name"].lower() == album_name.lower()
    ]

    for album in matches:
        meta = get_album_metadata(album["id"], headers)
        album.update(meta)

    return matches
