import requests

from .auth import get_token, auth_header


def search_artists_api(query: str, limit: int = 5, mode: str = "name"):
    """Call Spotify Web API search endpoint to retrieve artists."""
    if not query:
        return []

    token = get_token()
    headers = auth_header(token)

    if mode == "id":
        url = f"https://api.spotify.com/v1/artists/{query}"
        response = requests.get(url, headers=headers, timeout=15)
        if response.status_code != 200:
            raise RuntimeError(f"Spotify artist lookup failed: {response.text}")
        artist = response.json()
        return [{
            "id": artist.get("id"),
            "name": artist.get("name"),
            "followers": artist.get("followers", {}).get("total", 0),
            "genres": artist.get("genres", []),
            "popularity": artist.get("popularity"),
            "images": artist.get("images", []),
            "external_url": artist.get("external_urls", {}).get("spotify"),
        }]

    limit = max(1, min(limit, 50))
    params = {
        "q": query,
        "type": "artist",
        "limit": limit,
        "market": "US",
    }
    url = "https://api.spotify.com/v1/search"
    response = requests.get(url, headers=headers, params=params, timeout=15)
    if response.status_code != 200:
        raise RuntimeError(f"Spotify artist search failed: {response.text}")

    items = response.json().get("artists", {}).get("items", [])
    return [
        {
            "id": artist.get("id"),
            "name": artist.get("name"),
            "followers": artist.get("followers", {}).get("total", 0),
            "genres": artist.get("genres", []),
            "popularity": artist.get("popularity"),
            "images": artist.get("images", []),
            "external_url": artist.get("external_urls", {}).get("spotify"),
        }
        for artist in items
    ]


def get_artist_id_interactive():
    """Legacy CLI helper preserved for manual testing."""
    artist_name = input("Enter the artist name: ").strip()
    try:
        limit = int(input("How many matching artists to show? (1–50): ").strip() or "10")
    except ValueError:
        limit = 10

    artists = search_artists_api(artist_name, limit=limit)
    if not artists:
        print("No artists found.")
        return None, None

    print(f"\nSelect an artist from the list below:\n")
    for idx, artist in enumerate(artists, 1):
        followers = f"{artist['followers']:,}"
        genres = ", ".join(artist.get("genres") or []) or "N/A"
        print(f"{idx}. {artist['name']} | Followers: {followers} | Genres: {genres}")

    while True:
        try:
            choice = int(input("\nEnter the number of the artist to select: "))
            if 1 <= choice <= len(artists):
                selected = artists[choice - 1]
                return selected["id"], selected["name"]
            else:
                print("Invalid choice. Try again.")
        except ValueError:
            print("Please enter a number.")
