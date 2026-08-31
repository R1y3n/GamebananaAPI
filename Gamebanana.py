#!/usr/bin/env python3

import os
import signal
import sys
import time
import requests

CATEGORY_ID = 5474

PER_PAGE = 50
DETAIL_BATCH = 15

# Increased delays to prevent 429 Too Many Requests errors
REQUEST_DELAY = 1.0   # Delay between pages (was 0.35)
DETAIL_DELAY = 1.0    # Delay between detail batches (was 0.10)

OUTPUT_FILE = "download_urls.txt"
STATE_FILE = "url_state.txt"

INDEX_URL = "https://gamebanana.com/apiv13/Mod/Index"
CORE_URL = "https://api.gamebanana.com/Core/Item/Data"

MAX_RETRIES = 5

stop_requested = False


def signal_handler(signum, frame):
    global stop_requested
    stop_requested = True
    print("\n[!] Stop requested. Finishing current operation and saving state...")


signal.signal(signal.SIGINT, signal_handler)


session = requests.Session()

session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 12) "
        "AppleWebKit/537.36 "
        "Chrome/137.0.0.0 Mobile Safari/537.36"
    ),
    "Accept": "*/*",
})


def request_json(url, params=None):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = session.get(
                url,
                params=params,
                timeout=45
            )
            r.raise_for_status()
            return r.json()
            
        except requests.exceptions.HTTPError as e:
            # Specifically handle 429 Rate Limiting with exponential backoff
            if e.response.status_code == 429:
                wait_time = attempt * 3
                print(f"    [!] Rate limited (429). Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
                continue
            
            print(f"    [!] Request failed ({attempt}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES:
                time.sleep(attempt * 2)
                
        except Exception as e:
            print(f"    [!] Request failed ({attempt}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES:
                time.sleep(attempt * 2)
                
    return None


def load_state():
    if not os.path.exists(STATE_FILE):
        return 1
    try:
        with open(STATE_FILE, "r") as f:
            return int(f.read().strip())
    except Exception:
        return 1


def save_state(page):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        f.write(str(page))
    os.replace(tmp, STATE_FILE)


def fetch_index(page):
    params = {
        "_nPerpage": PER_PAGE,
        "_aFilters[Generic_Category]": CATEGORY_ID,
        "_nPage": page
    }
    return request_json(INDEX_URL, params)


def get_mod_ids(data):
    if not isinstance(data, dict):
        return []
    records = data.get("_aRecords", [])
    ids = []
    for record in records:
        if not isinstance(record, dict):
            continue
        mod_id = record.get("_idRow")
        if mod_id is not None:
            ids.append(int(mod_id))
    return ids


FIELDS = (
    "name,"
    "catid,"
    "Category().name,"
    "RootCategory().id,"
    "RootCategory().name,"
    "Game().name,"
    "Files().aFiles()"
)


def fetch_details(mod_ids):
    params = []
    for i, mod_id in enumerate(mod_ids):
        params.append((f"itemtype[{i}]", "Mod"))
        params.append((f"itemid[{i}]", str(mod_id)))
        params.append((f"fields[{i}]", FIELDS))
    
    params.append(("return_keys", "true"))
    params.append(("format", "json"))
    
    return request_json(CORE_URL, params)


def extract_urls(details, batch):
    urls = []
    if not isinstance(details, list):
        return urls
    
    for index, mod_data in enumerate(details):
        if index >= len(batch):
            break
        if not isinstance(mod_data, dict):
            continue
        if "error_code" in mod_data:
            continue
        
        files = mod_data.get("Files().aFiles()", {})
        if not isinstance(files, dict):
            continue
        
        for file_data in files.values():
            if not isinstance(file_data, dict):
                continue
            url = file_data.get("_sDownloadUrl")
            if url:
                urls.append(url)
    return urls


def main():
    print("=" * 46)
    print(" GameBanana Download URL crawler")
    print("=" * 46)
    print(f"Category    : {CATEGORY_ID}")
    print(f"Per page    : {PER_PAGE}")
    print(f"Detail batch: {DETAIL_BATCH}")
    print(f"Output      : {OUTPUT_FILE}")

    page = load_state()
    print(f"Resume page : {page}")
    print()

    existing = set()
    if os.path.exists(OUTPUT_FILE):
        print("[*] Reading existing URLs...")
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            for line in f:
                url = line.strip()
                if url:
                    existing.add(url)
        print(f"[+] Existing URLs: {len(existing)}")

    output = open(OUTPUT_FILE, "a", encoding="utf-8")
    total_urls = len(existing)
    aborted_due_to_error = False

    try:
        while not stop_requested:
            print(f"[*] Fetching Mod page {page}...")
            index_data = fetch_index(page)

            if stop_requested:
                save_state(page)
                break

            if index_data is None:
                print("[!] Index request failed completely after retries.")
                print("[*] Saving state at current page to retry on next run.")
                save_state(page)
                break

            mod_ids = get_mod_ids(index_data)
            print(f"[+] Received {len(mod_ids)} Mod IDs")

            if not mod_ids:
                print("[+] No more records.")
                save_state(page)
                break

            batches = [
                mod_ids[i:i + DETAIL_BATCH]
                for i in range(0, len(mod_ids), DETAIL_BATCH)
            ]

            page_urls = 0
            page_completed_successfully = True

            for batch_number, batch in enumerate(batches, 1):
                if stop_requested:
                    print("\n[!] Stop requested during batch processing.")
                    page_completed_successfully = False
                    break

                print(f"    [>] Details batch {batch_number}/{len(batches)} ({len(batch)} mods)")
                details = fetch_details(batch)

                if details is None:
                    print("    [!] Details request failed completely after retries.")
                    print("    [*] Aborting current page to ensure no data is missed. It will be retried on next run.")
                    page_completed_successfully = False
                    break

                urls = extract_urls(details, batch)
                new_urls = 0

                for url in urls:
                    if url in existing:
                        continue
                    output.write(url + "\n")
                    output.flush()
                    existing.add(url)
                    new_urls += 1
                    total_urls += 1

                page_urls += new_urls
                
                # Only sleep if there are more batches to process in this page
                if batch_number < len(batches):
                    time.sleep(DETAIL_DELAY)

            # If the page didn't finish successfully, save current page and break
            if not page_completed_successfully:
                aborted_due_to_error = True
                print(f"[*] Saving state at page {page} (page will be retried on next run).")
                save_state(page)
                break

            print(f"[+] Page {page}: {page_urls} new URLs")
            print(f"[+] Total URLs: {total_urls}")

            # Only increment page if the ENTIRE page was processed successfully
            save_state(page + 1)
            page += 1
            time.sleep(REQUEST_DELAY)

    except Exception as e:
        print(f"\n[!] Unexpected error: {e}")
        print(f"[*] Saving state at page {page} before exit...")
        save_state(page)
    finally:
        output.close()

    print()
    print("=" * 46)
    if stop_requested or aborted_due_to_error:
        print(" Stopped safely")
        print(f" Resume page: {page}")
    else:
        print(" Crawl complete")
    print("=" * 46)
    print(f"URLs found : {total_urls}")
    print(f"Output     : {OUTPUT_FILE}")
    print(f"State      : {STATE_FILE}")


if __name__ == "__main__":
    main()
