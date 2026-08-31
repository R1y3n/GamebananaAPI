# GamebananaAPI
GameBanana Download URL Crawler

A simple Python crawler that collects download URLs from a GameBanana category using the GameBanana API.

The script fetches mods page by page, retrieves their file information in batches, and saves all discovered download URLs to a text file.

Features:
- Crawls a GameBanana category
- Fetches mods page by page
- Retrieves mod details in batches
- Extracts file download URLs
- Avoids duplicate URLs
- Saves progress automatically
- Can safely stop with "Ctrl+C"
- Resumes from the last saved page
- Handles temporary request failures
- Retries failed requests automatically
- Handles HTTP 429 rate limiting
- Uses delays between requests to reduce rate limiting
- Saves URLs immediately while crawling

Requirements:
Python 3
pip install requests

Configuration:

CATEGORY_ID = 5474

You can change this value to crawl a different GameBanana category.

Other settings include:

PER_PAGE = 50 (maximum number before too many requests error)
DETAIL_BATCH = 15

REQUEST_DELAY = 1.0
DETAIL_DELAY = 1.0

Discovered download URLs are saved to:
download_urls.txt

The current crawl position is saved to:
url_state.txt

If GameBanana returns HTTP "429 Too Many Requests", the script waits and retries automatically using increasing delays.
