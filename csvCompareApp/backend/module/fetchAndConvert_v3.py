import requests
import pandas as pd
import unicodedata
import os
import json

# ------------ Config ------------
BASE_URL = "https://api.ptl.themlc.com/api2v/public/search/works"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json"
}
OUTPUT_DIR = "downloads"
os.makedirs(OUTPUT_DIR, exist_ok=True)


# ------------ Normalize Text ------------
def normalize(text):
    if not isinstance(text, str):
        return ''
    return ''.join(
        c for c in unicodedata.normalize('NFD', text)
        if unicodedata.category(c) != 'Mn'
    ).strip()


# ------------ Step 1: Get size value ------------
def get_size_value(writer_name_number: str):
    """Get the 'size' field from the first API call."""
    url = f"{BASE_URL}?page=0&size=1"
    body = {"writerNameNumbers": writer_name_number}
    resp = requests.post(url, headers=HEADERS, json=body)

    if resp.status_code != 200:
        raise Exception(f"❌ Failed to get size: {resp.status_code}\n{resp.text}")

    data = resp.json()
    size_value = data.get("size", 0)
    print(f"📏 Size (number of results) for {writer_name_number}: {size_value}")
    return size_value


# ------------ Step 2: Fetch ALL results using size ------------
def fetch_all_works(writer_name_number: str):
    size_value = get_size_value(writer_name_number)
    if size_value == 0:
        print("⚠️ No results found for that IPI.")
        return None

    url = f"{BASE_URL}?page=0&size={size_value}"
    body = {"writerNameNumbers": writer_name_number}

    print(f"📡 Fetching all {size_value} results...")
    resp = requests.post(url, headers=HEADERS, json=body)
    if resp.status_code != 200:
        raise Exception(f"❌ Failed to fetch full data: {resp.status_code}\n{resp.text}")

    data = resp.json()
    works = data.get("content", [])
    print(f"✅ Retrieved {len(works)} works successfully.")
    return works


# ------------ Step 3: Flatten JSON → CSV ------------
def flatten_to_csv(works, output_file):
    flattened_rows = []

    for song in works:
        row = {
            'id': song.get('id'),
            'title': normalize(song.get('title')),
            'song_code': song.get('songCode'),
            'is_complete': song.get('isComplete'),
            'language_code': song.get('languageCode'),
            'iswc': song.get('iswc'),
            'last_updated': song.get('lastUpdated'),
            'property_id': song.get('propertyId')
        }

        # Writers
        writers = song.get('writers', [])
        writer_names, writer_ipis = [], []
        for w in writers:
            full_name = normalize(f"{w.get('firstName', '')} {w.get('lastName', '')}")
            if full_name.strip():
                writer_names.append(full_name)
            if w.get('ipiNumber'):
                writer_ipis.append(w['ipiNumber'])
        row['writers'] = ' | '.join(writer_names)
        row['writer_ipi_numbers'] = ' | '.join(writer_ipis)
        row['writers_count'] = len(writers)

        # Publishers
        pubs = song.get('originalPublishers', [])
        pub_names, pub_shares = [], []
        for p in pubs:
            pub_names.append(normalize(p.get('publisherName', '')))
            if p.get('publisherShare'):
                pub_shares.append(str(p['publisherShare']))
        row['publishers'] = ' | '.join(pub_names)
        row['publisher_shares'] = ' | '.join(pub_shares)
        row['publishers_count'] = len(pubs)

        # Recordings
        matched = song.get('matchedRecordings', {})
        row['matched_recordings_count'] = matched.get('count', 0)
        recs = matched.get('recordings', [])
        if recs:
            dsps = list(set([r.get('dsp', '') for r in recs if r.get('dsp')]))
            row['dsps'] = ' | '.join(dsps)
            artists = list(set([
                normalize(r.get('recordingDisplayArtistName', ''))
                for r in recs if r.get('recordingDisplayArtistName')
            ]))
            row['recording_artists'] = ' | '.join(artists[:3])
        else:
            row['dsps'] = ''
            row['recording_artists'] = ''

        # Alternative Titles
        alt_titles = song.get('alternativeTitles', [])
        row['alternative_titles_count'] = len(alt_titles)

        flattened_rows.append(row)

    df = pd.DataFrame(flattened_rows)
    df = df.sort_values(by='title', ascending=True)
    df.to_csv(output_file, index=False, encoding='utf-8-sig')

    print(f"💾 CSV created: {output_file}")
    print(f"📊 {len(df)} rows exported.")
    return output_file


# ------------ Step 4: Main Process ------------
def main():
    writer_name_number = input("Enter writerNameNumbers (IPI): ").strip()
    works = fetch_all_works(writer_name_number)
    if not works:
        return

    output_file = os.path.join(OUTPUT_DIR, f"mlc_{writer_name_number}.csv")
    flatten_to_csv(works, output_file)


if __name__ == "__main__":
    main()
