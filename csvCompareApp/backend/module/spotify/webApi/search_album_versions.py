import requests
from .auth import get_token, auth_header


# def get_track_metadata(track_id, headers):
#     """
#     Fetch a single track to retrieve fields (like ISRC) that the album tracks
#     listing does not include.
#     """
#     if not track_id:
#         return {}
#     url = f"https://api.spotify.com/v1/tracks/{track_id}"
#     res = requests.get(url, headers=headers, timeout=10)
#     if res.status_code != 200:
#         return {}
#     data = res.json()
#     return {
#         "isrc": data.get("external_ids", {}).get("isrc"),
#         "url": data.get("external_urls", {}).get("spotify"),
#         "artists": [
#             artist.get("name")
#             for artist in data.get("artists", [])
#             if artist.get("name")
#         ],
#         "duration_ms": data.get("duration_ms"),
#         "explicit": data.get("explicit"),
#     }


# def get_album_metadata(album_id, headers):
#     url = f"https://api.spotify.com/v1/albums/{album_id}"
#     res = requests.get(url, headers=headers, timeout=10)

#     if res.status_code != 200:
#         return {
#             "explicit": False,
#             "label": "N/A",
#             "upc": "N/A",
#             "copyrights": [],
#             "tracks": [],
#         }

#     data = res.json()
#     tracks = data.get("tracks", {}).get("items", [])
#     explicit = any(track.get("explicit", False) for track in tracks)

#     track_cache = {}
#     track_entries = []
#     for track in tracks:
#         track_id = track.get("id")
#         track_meta = track_cache.get(track_id)
#         if track_meta is None:
#             # Only fetch from /tracks if album data didn't include ISRC
#             if not track.get("external_ids", {}).get("isrc"):
#                 track_meta = get_track_metadata(track_id, headers)
#             else:
#                 track_meta = {}
#             track_cache[track_id] = track_meta

#         track_entries.append({
#             "track_id": track_id,
#             "title": track.get("name"),
#             "explicit": (
#                 track.get("explicit", False)
#                 if track.get("explicit") is not None
#                 else track_meta.get("explicit", False)
#             ),
#             "duration_ms": track.get("duration_ms") or track_meta.get("duration_ms"),
#             "isrc": track.get("external_ids", {}).get("isrc") or track_meta.get("isrc") or "N/A",
#             "url": track.get("external_urls", {}).get("spotify") or track_meta.get("url"),
#             "artists": [
#                 artist.get("name")
#                 for artist in track.get("artists", [])
#                 if artist.get("name")
#             ] or track_meta.get("artists", []),
#         })

#     return {
#         "explicit": explicit,
#         "label": data.get("label", "N/A"),
#         "upc": data.get("external_ids", {}).get("upc", "N/A"),
#         "copyrights": [
#             c.get("text", "") for c in data.get("copyrights", [])
#         ],
#         "tracks": track_entries,
#     }

def get_track_metadata(track_id, headers):
    """
    Fetch a single track to retrieve fields (like ISRC) that the album tracks do not include.
    """
    if not track_id:
        return {}

    url = f"https://api.spotify.com/v1/tracks/{track_id}"
    res = requests.get(url, headers=headers, timeout=10)

    if res.status_code != 200:
        return {}

    data = res.json()
    return {
        "isrc": data.get("external_ids", {}).get("isrc"),
        "url": data.get("external_urls", {}).get("spotify"),
        "artists": [
            artist.get("name")
            for artist in data.get("artists", [])
            if artist.get("name")
        ],
        "duration_ms": data.get("duration_ms"),
        "explicit": data.get("explicit"),
    }


def get_album_metadata(album_id, headers):
    url = f"https://api.spotify.com/v1/albums/{album_id}"
    res = requests.get(url, headers=headers, timeout=10)

    if res.status_code != 200:
        return {
            "explicit": False,
            "label": "N/A",
            "upc": "N/A",
            "copyrights": [],
            "tracks": [],
        }

    data = res.json()
    tracks = data.get("tracks", {}).get("items", [])

    # explicit determination using album track list
    explicit = any(t.get("explicit", False) for t in tracks)

    track_entries = []
    for track in tracks:
        track_id = track.get("id")

        # always fetch track metadata (ISRC is only available here)
        track_meta = get_track_metadata(track_id, headers)

        track_entries.append({
            "track_id": track_id,
            "title": track.get("name"),
            "explicit": track.get("explicit", False),
            "duration_ms": track_meta.get("duration_ms"),
            "isrc": track_meta.get("isrc") or "N/A",
            "url": track_meta.get("url"),
            "artists": track_meta.get("artists", []),
        })

    return {
        "explicit": explicit,
        "label": data.get("label", "N/A"),
        "upc": data.get("external_ids", {}).get("upc", "N/A"),
        "copyrights": [
            c.get("text", "") for c in data.get("copyrights", [])
        ],
        "tracks": track_entries,
    }


def search_album_versions(album_name, artist_name, limit=50):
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
        if album["name"].lower() == album_name.lower()
    ]

    for album in matches:
        meta = get_album_metadata(album["id"], headers)
        album.update(meta)

    return matches
