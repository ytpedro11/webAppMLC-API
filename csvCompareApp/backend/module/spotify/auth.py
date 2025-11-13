import os

try:
    from spotipy import Spotify
    from spotipy.oauth2 import SpotifyClientCredentials
except ModuleNotFoundError as exc:  # pragma: no cover - import guard
    raise ModuleNotFoundError(
        "spotipy is required for Spotify endpoints. Please run 'pip install spotipy python-dotenv'."
    ) from exc

from dotenv import load_dotenv

load_dotenv()

client_id = os.getenv("CLIENT_ID")
client_secret = os.getenv("CLIENT_SECRET")

if not client_id or not client_secret:
    raise RuntimeError(
        "Spotify CLIENT_ID and CLIENT_SECRET environment variables are required. "
        "Create a Spotify application and set these before starting the server."
    )

sp = Spotify(
    auth_manager=SpotifyClientCredentials(
      client_id=client_id,
      client_secret=client_secret,
    )
)
