from typing import List, Dict, Any

from .auth import sp


def format_artist(artist: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize the artist payload returned by Spotify."""
    return {
        "id": artist.get("id"),
        "name": artist.get("name"),
        "followers": artist.get("followers", {}).get("total", 0),
        "genres": artist.get("genres", []),
        "popularity": artist.get("popularity"),
        "images": artist.get("images", []),
        "external_url": artist.get("external_urls", {}).get("spotify"),
    }


def search_artists(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Search Spotify for artists matching a query string.

    Args:
        query: Text to search (artist name, keyword, etc.).
        limit: Max number of artists to return (Spotify max 50).

    Returns:
        A list of normalized artist dictionaries.
    """
    if not query:
        return []

    limit = max(1, min(limit, 50))
    results = sp.search(q=query, type="artist", limit=limit)
    items = results.get("artists", {}).get("items", [])
    return [format_artist(item) for item in items]


def get_artist_cli():
    """Console helper kept for backwards compatibility/testing."""
    artist_name = input("Enter artist name: ").strip()
    artists = search_artists(artist_name, limit=5)

    if not artists:
        print("❌ No artists found.")
        return None

    print("\n🎵 Search Results:\n")
    for i, artist in enumerate(artists, start=1):
        followers = f"{artist['followers']:,}"
        print(f"{i}. {artist['name']} (Followers: {followers}) - ID: {artist['id']}")

    try:
        choice = int(input("\nSelect artist number: ")) - 1
        return artists[choice]
    except (ValueError, IndexError):
        print("❌ Invalid selection.")
        return None


if __name__ == "__main__":
    artist = get_artist_cli()
    if artist:
        print(f"Returned -> Name: {artist['name']}, ID: {artist['id']}")
