import requests
from auth import get_token, auth_header

def search_albums(artist_id, limit=50):
    """
    Fetch all albums from an artist using the Artist Albums endpoint.
    Removes duplicates and marks whether the artist is the main artist.
    
    Returns:
        list of album dictionaries.
    """

    token = get_token()
    headers = auth_header(token)

    albums = []
    seen_ids = set()
    offset = 0

    while True:
        url = f'https://api.spotify.com/v1/artists/{artist_id}/albums'
        params = {
            'include_groups': 'album',
            'limit': 50,
            'offset': offset,
            'market': 'US'
        }

        response = requests.get(url, headers=headers, params=params)
        data = response.json()

        items = data.get("items", [])
        if not items:
            break

        for album in items:
            if album["id"] not in seen_ids:
                # Check if this artist is the primary artist
                is_main = (album["artists"][0]["id"] == artist_id)

                albums.append({
                    "name": album["name"],
                    "release_date": album["release_date"],
                    "total_tracks": album["total_tracks"],
                    "id": album["id"],
                    "url": album["external_urls"]["spotify"],
                    "main_artist": is_main,
                })
                seen_ids.add(album["id"])

        offset += limit

    return albums
