import requests
from auth import get_token, auth_header

def search_album_versions(album_name, artist_name, limit=50):
    """
    Searches for all versions of a specific album by a specific artist
    using Spotify's Search API.

    Args:
        album_name (str): Name of the album to search.
        artist_name (str): Name of the artist.
        limit (int): Max number of results to search (max 50).

    Returns:
        list of matching album versions (dicts with id, name, release_date, etc.)
    """
    token = get_token()
    headers = auth_header(token)

    url = 'https://api.spotify.com/v1/search'
    params = {
        'q': f'album:"{album_name}" artist:"{artist_name}"',
        'type': 'album',
        'limit': limit
    }

    response = requests.get(url, headers=headers, params=params)
    if response.status_code != 200:
        print(f"Error: {response.status_code} - {response.text}")
        return []

    albums = response.json().get("albums", {}).get("items", [])

    # Filter exact album name matches
    matches = [
        {
            "id": album["id"],
            "name": album["name"],
            "release_date": album["release_date"],
            "total_tracks": album["total_tracks"],
            "url": album["external_urls"]["spotify"]
        }
        for album in albums
        if album["name"].lower() == album_name.lower()
    ]

    return matches
