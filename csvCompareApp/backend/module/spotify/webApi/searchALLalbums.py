import requests
from .auth import get_token, auth_header

def _fetch_artist_albums(artist_id: str, include_groups: str) -> list:
    token = get_token()
    headers = auth_header(token)
    releases = []
    seen_ids = set()
    offset = 0

    while True:
        url = f"https://api.spotify.com/v1/artists/{artist_id}/albums"
        params = {
            "include_groups": include_groups,
            "limit": 50,
            "offset": offset,
            "market": "US",
        }
        response = requests.get(url, headers=headers, params=params, timeout=15)
        if response.status_code != 200:
            raise RuntimeError(f"Spotify artist albums failed: {response.text}")
        data = response.json()
        items = data.get("items", [])
        if not items:
            break
        for album in items:
            album_id = album.get("id")
            if not album_id or album_id in seen_ids:
                continue
            releases.append({
                "id": album_id,
                "name": album.get("name"),
                "album_type": album.get("album_type"),
                "release_date": album.get("release_date"),
                "total_tracks": album.get("total_tracks"),
                "images": album.get("images", []),
                "external_url": album.get("external_urls", {}).get("spotify"),
                "main_artist": bool(album.get("artists") and album["artists"][0].get("id") == artist_id),
                "artists": [
                    {
                        "id": artist.get("id"),
                        "name": artist.get("name"),
                    }
                    for artist in album.get("artists", [])
                    if artist.get("id") or artist.get("name")
                ],
            })
            seen_ids.add(album_id)
        offset += 50
    return releases


def fetch_artist_releases(artist_id: str) -> dict:
    """Return dict with 'albums' and 'singles' lists for the artist."""
    albums = _fetch_artist_albums(artist_id, include_groups="album")
    singles = _fetch_artist_albums(artist_id, include_groups="single")
    return {"albums": albums, "singles": singles}
