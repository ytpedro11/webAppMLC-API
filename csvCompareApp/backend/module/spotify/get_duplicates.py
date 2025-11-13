from typing import Any, Dict, List, Tuple

from .auth import sp


def _normalize_release(album_info: Dict[str, Any]) -> Dict[str, Any]:
    tracks = album_info.get("tracks", {}).get("items", [])
    return {
        "id": album_info.get("id"),
        "name": album_info.get("name"),
        "album_type": album_info.get("album_type"),
        "release_date": album_info.get("release_date"),
        "total_tracks": album_info.get("total_tracks"),
        "explicit": any(track.get("explicit") for track in tracks),
        "copyrights": [c.get("text") for c in album_info.get("copyrights", []) if c.get("text")],
        "external_url": album_info.get("external_urls", {}).get("spotify"),
        "images": album_info.get("images", []),
    }


def fetch_release_versions(
    artist_name: str,
    release_name: str,
    release_type: str = "album",
) -> List[Dict[str, Any]]:
    """Return all Spotify releases that match the artist + release name."""
    if not artist_name or not release_name:
        return []

    query = f"album:{release_name} artist:{artist_name}"
    try:
        results = sp.search(q=query, type="album", limit=20)
    except Exception:
        return []

    items = results.get("albums", {}).get("items", [])
    normalized_type = (release_type or "").lower()
    if normalized_type in {"album", "single"}:
        items = [item for item in items if item.get("album_type") == normalized_type]

    versions: List[Dict[str, Any]] = []
    for item in items:
        album_id = item.get("id")
        if not album_id:
            continue
        try:
            album_info = sp.album(album_id)
        except Exception:
            continue
        versions.append(_normalize_release(album_info))
    return versions


def audit_artist_duplicates(
    artist_name: str,
    album_names: List[str],
    single_names: List[str],
    max_items: int = 20,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Given the artist + the list of album/single names, fetch the Spotify versions
    for each unique title (up to max_items to avoid rate limits).
    """
    def _unique_clean(names: List[str]) -> List[str]:
        seen = set()
        cleaned = []
        for name in names:
            if not name:
                continue
            norm = name.strip()
            if not norm:
                continue
            key = norm.lower()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(norm)
        return cleaned[:max_items]

    audits_albums: List[Dict[str, Any]] = []
    for name in _unique_clean(album_names):
        versions = fetch_release_versions(artist_name, name, release_type="album")
        if versions:
            audits_albums.append({"name": name, "versions": versions})

    audits_singles: List[Dict[str, Any]] = []
    for name in _unique_clean(single_names):
        versions = fetch_release_versions(artist_name, name, release_type="single")
        if versions:
            audits_singles.append({"name": name, "versions": versions})

    return audits_albums, audits_singles
