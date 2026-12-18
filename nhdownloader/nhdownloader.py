import random
import re
import sys
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import requests
from dotenv import dotenv_values

# ####################################
# Configs
# ####################################

HOME: Path = Path.home()
Downloads_folder: Path = HOME / "Downloads"

def safe_name(name: str) -> str:
    """Remove characters unsuitable for filesystem names."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    return name.strip(" .") or "Untitled"


@dataclass(frozen=True)
class NHConfig:
    apiKey: str = field(repr=False) # n...g, 52 chars api key
    siteUrl: str # www.example.com
    tagType: str # eg. "artist".
    tagValue: str # eg. "ayan daw"
    revDownOrder: bool
    outputDir: Path # eg. "/home/user/Downloads/"
    leastRequestDelay: int # eg. 2
    maxRetries: int # eg. 5
    keepZipFiles: bool
    dryRun: bool

    @property
    def tag(self) -> str:
        # eg. 'artist:"ayan daw"'
        return f"{self.tagType.lower()}:\"{self.tagValue}\"" 
    
    @property
    def baseApiUrl(self) -> str:
        # eg. https://www.example.com/api/v2
        return f"https://{self.siteUrl.strip().removeprefix('https://').removeprefix('http://').strip().strip('/')}/api/v2"

    @property
    def outputTagDir(self) -> Path:
        # eg. ".../artist/ayan daw"
        return self.outputDir / safe_name(self.tagType) / safe_name(self.tagValue)
      

def create_session(apikey) -> requests.Session:
    HEADERS = {
        "Authorization": f"Key {apikey}",
        "User-Agent": "Nhdownloader/version 0.1 (Its for personal fetish Archiving ;b)"
    }

    session = requests.Session()
    session.headers.update(HEADERS)
    return session



def extract_zip(source:Path, destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()

    with zipfile.ZipFile(source, 'r') as archive:
        bad_file = archive.testzip()
        if bad_file:
            raise zipfile.BadZipFile(f"Corrupted member: {bad_file}")

        for member in archive.infolist():
            target = (destination / member.filename).resolve()

            # Prevent ZIP entries from escaping the destination.
            if target != root and root not in target.parents:
                raise ValueError(
                    f"Unsafe ZIP path rejected: {member.filename}"
                )
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source_file, open(target, "wb") as output_file:
                while chunk := source_file.read(1024 * 1024):
                    output_file.write(chunk)

def api_get(url, max_retries, session, params=None):
    for attempt in range(max_retries):
        try:
            response = session.get(
                url,
                params=params,
                timeout=60
            )
            
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                wait = int(retry_after) if retry_after and retry_after.isdigit() else 10 * (attempt + 1)
                print(f"Rate limited. Waiting {wait}s...")
                time.sleep(wait)
                continue

            response.raise_for_status()
            return response

        except requests.RequestException as error:
            print(f"Request failed: {error}")

            if attempt == max_retries - 1:
                raise

            time.sleep(3 * (attempt + 1))

    raise RuntimeError("Maximum retries exceeded.")

def get_all_galleries(artist_tag, api_base, request_delay, max_retries, session):
    print(f"Searching for Artist: {artist_tag}")

    page = 1
    galleries = []

    while True:
        response: requests.Response = api_get(
            f"{api_base}/search",
            max_retries=max_retries,
            session=session,
            params={
                "query": artist_tag
            }
        )

        data = response.json()

        results = data.get("result", [])
        total = data.get("total", 0)
        print(f"Total {total} results found!")
        galleries.extend(results)

        total_pages = data.get("num_pages", 1)

        print(f"Page [{page}/{total_pages}] - {len(results)} galleries")

        if page >= total_pages or not results:
            break

        page += 1
        time.sleep(request_delay)

    return galleries

def get_download_url(max_retries, session, apibase, gallery_id):
    for attempt in range(max_retries):
        try:
            response = session.post(
                f"{apibase}/galleries/{gallery_id}/download",
                params = {"format": "zip"},
                timeout = 60
            )

            if response.status_code == 429:
                time.sleep(10 * (attempt + 1))
                continue

            if response.status_code == 401:
                print("Authentication Needed! Check your API key")
                sys.exit()

            response.raise_for_status()

            data = response.json()
            return data["url"]

        except requests.RequestException as error:
            print(f"Download URL request failed: {error}")

            if attempt == max_retries - 1:
                raise

            time.sleep(3 * (attempt + 1))

        raise RuntimeError("Could not obtain download URL.")

def download_zip(url, destination, max_retries):
    for attempt in range(max_retries):
        try:
            # Do not forward the API key to the download host.
            response = requests.get(
                url,
                stream=True,
                timeout=120
            )
            response.raise_for_status()

            with open(destination, "wb") as file:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        file.write(chunk)

            return

        except requests.RequestException as error:
            print(f"Download failed: {error}")

            if attempt == max_retries - 1:
                raise

            time.sleep(5 * (attempt + 1))

    raise RuntimeError("Download failed after maximum retries.")

def load_configs() -> tuple:
    config = _load_env()
    api_key = str(config.get("API_KEY"))
    API_KEY = api_key if len(api_key) == 52 else sys.exit("Need exact website api key, previously the key len was 52")

    base_url = str(config.get("BASE_URL"))
    BASE_URL = "https://" + base_url if base_url != "" else sys.exit("Recieved no base url") + "/api/v2"
    
    artist = config.get("ARTIST")
    ARTIST =  f"artist:\"{artist}\"" if artist != "" else sys.exit("Exited because no Artist name")

    DOWNLOAD_ORDER = int(config.get("DOWNLOAD_ORDER", 1))

    OUTPUT_DIR = Path(config.get("OUTPUT_DIR", Path.home() / "Downloads" / "Artist Collection" / f"{ARTIST}"))
    
    LEAST_REQUEST_DELAY = int(config.get("LEAST_REQUEST_DELAY", 2))
    
    MAX_RETRIES = int(config.get("MAX_RETRIES", 5))
    
    KEEP_ZIP_FILES = config.get("KEEP_ZIP_FILES", "TRUE").upper() == "TRUE"
    
    DRY_RUN = config.get("DRY_RUN", "FALSE").upper() != "FALSE"

    return (API_KEY, BASE_URL, ARTIST, DOWNLOAD_ORDER, OUTPUT_DIR, LEAST_REQUEST_DELAY, MAX_RETRIES, KEEP_ZIP_FILES, DRY_RUN)

def _load_env() -> dict:
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        print("no env file found! go write your env file first!")
        return {}
    
    return dotenv_values(env_path)

def main():
    api_key, base_url, artist, downl_or, output_dir, least_request_delay, max_retries, keep_zip_files, dry_run = load_configs()
    
    output_dir.mkdir(parents=True, exist_ok=True)

    session = create_session(api_key)

    galleries = get_all_galleries(artist_tag=artist, api_base= base_url, request_delay= least_request_delay, session=session, max_retries=max_retries)

    print(f"\nTotal matching gallaries: {len(galleries)}")

    if not galleries:
        print("No galleries found.")
        return

    # Showing the result first
    for index, gallery in enumerate(galleries, start=1):
        print(
            f"{index}. {gallery.get('english_title', 'Untitled')} "
            f"(ID: {gallery['id']})"
        )
    
    if dry_run:
        print("\nPreview only. Set DRY_RUN = False to download.")
        return

    input("press enter to Continue...")
    
    print("Starting Download...")
    print(f"the download order is{downl_or}")

    if downl_or == 1:
        pass
    elif downl_or == -1:
        galleries.reverse()
    else:
        print("Download order must be set as 1 or -1")
        return

    total_galleries = len(galleries)
    
    for index, gallery in enumerate(galleries, start=1):
        print(f"Downloading: {index}, In Queue: {total_galleries-index}")
        gallery_id = gallery["id"]
        gallery_media_id = gallery.get("media_id", "")
        title = gallery.get("english_title") or gallery.get("japanese_title") or f"Gallery {gallery_id}"
        title = safe_name(title)
        title = title + f"[nHentai {gallery_media_id}]"

        zip_path: Path = output_dir / f"{title}.zip"
        folder_path: Path = output_dir / title

        print(f"\n[{index}/{len(galleries)}] {title}")

        try:
            # Skip galleries already downloaded and extracted.
            if zip_path.exists() and folder_path.exists():
                print("Already downloaded and extracted. Skipping...")
                continue

            if not zip_path.exists():
                print("Requesting ZIP URL...")

                download_url = get_download_url(max_retries= max_retries, session=session, apibase=base_url, gallery_id= gallery_id)

                print("Downloading ZIP...")
                download_zip(download_url, zip_path, max_retries)

                print("ZIP downloaded.")

                # Extract into a folder with the same name.
                if folder_path.exists():
                    choice = input(f"{folder_path} already exist. Do you want to overwrite?")
                    if not choice.lower() in ["", "y"]:
                        continue

                print("Extracting the ZIP file")
                extract_zip(zip_path, folder_path)
                print("Extraction complete.")
            if not keep_zip_files and zip_path.exists():
                zip_path.unlink()
                print("ZIP removed.")
        except Exception as error:  # noqa: BLE001
            print(f"ERROR: {error}")
            print("Moving to the next gallery.")
        sleep = float((random.randint(0, 99) / 10)+least_request_delay)
        time.sleep(sleep)
        print(f"sleeping for {sleep}s...")
    
    print("\nAll galleries processed.")
    
    print("Output directory:", output_dir)

if __name__ == "__main__":
    main()