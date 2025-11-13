import os
import time
from spotipy import Spotify
from spotipy.oauth2 import SpotifyClientCredentials
from dotenv import load_dotenv
from .auth import sp
# ------------------------------------------------------------
# 🔐 Spotify Authentication
# ------------------------------------------------------------

# ------------------------------------------------------------
# 💿 Fetch all albums and singles for an artist
# ------------------------------------------------------------
def get_artist_releases(artist_id):
    """
    Fetch all albums and singles for the given artist.
    Returns two lists: albums[], singles[].
    """
    print(f"🎧 Fetching releases for artist ID: {artist_id} ...")
    releases = []

    # Fetch both album + single types
    results = sp.artist_albums(artist_id=artist_id, album_type="album,single", limit=50)
    releases.extend(results["items"])

    # Handle pagination
    while results["next"]:
        time.sleep(0.2)
        results = sp.next(results)
        releases.extend(results["items"])

    # Separate albums and singles
    albums = [r for r in releases if r["album_type"] == "album"]
    singles = [r for r in releases if r["album_type"] == "single"]

    # Remove duplicate names (same title across editions)
    unique_albums = {a["name"]: a for a in albums}.values()
    unique_singles = {s["name"]: s for s in singles}.values()

    print(f"✅ Found {len(unique_albums)} albums and {len(unique_singles)} singles.\n")
    return list(unique_albums), list(unique_singles)

# ------------------------------------------------------------
# 🧾 Optional: pretty print
# ------------------------------------------------------------
def print_releases(title, releases):
    print(f"============================")
    print(f"{title.upper()}")
    print(f"============================")
    for i, rel in enumerate(releases, start=1):
        print(f"{i}. {rel['name']} ({rel['release_date']}) - ID: {rel['id']} - {rel['album_type']}")
    print()

# ------------------------------------------------------------
# 🧪 Test when run directly
# ------------------------------------------------------------
if __name__ == "__main__":
    # Example usage — plug in a real artist ID or integrate with get_artist.py
    artist_id = input("Enter artist ID: ").strip()
    albums, singles = get_artist_releases(artist_id)
    print_releases("Albums", albums)
    print_releases("Singles", singles)
