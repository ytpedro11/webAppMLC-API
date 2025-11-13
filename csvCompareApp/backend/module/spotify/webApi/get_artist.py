from auth import get_token, auth_header
import requests

def get_artist_id_interactive():
    token = get_token()
    headers = auth_header(token)

    artist_name = input("Enter the artist name: ").strip()

    try:
        limit = int(input("How many matching artists to show? (1–50): ").strip() or "10")
        if not 1 <= limit <= 50:
            raise ValueError()
    except ValueError:
        print("Invalid limit. Using default of 10.")
        limit = 10

    params = {
        "q": artist_name,
        "type": "artist",
        "limit": limit
    }

    url = "https://api.spotify.com/v1/search"
    response = requests.get(url, headers=headers, params=params)
    data = response.json()

    items = data.get("artists", {}).get("items", [])
    if not items:
        print("No artists found.")
        return None, None

    print(f"\nSelect an artist from the list below:\n")
    for idx, artist in enumerate(items, 1):
        name = artist["name"]
        followers = artist["followers"]["total"]
        genres = ", ".join(artist.get("genres", [])) or "N/A"
        print(f"{idx}. {name} | Followers: {followers} | Genres: {genres}")

    # User chooses one
    while True:
        try:
            choice = int(input("\nEnter the number of the artist to select: "))
            if 1 <= choice <= len(items):
                selected = items[choice - 1]
                return selected["id"], selected["name"]
            else:
                print("Invalid choice. Try again.")
        except ValueError:
            print("Please enter a number.")
