#!/usr/bin/env python3
"""
Scarica automaticamente i midterm, i compiti d'esame e le relative soluzioni
dalle sezioni 2024/2025 e 2025/2026 della wiki di Algorithm Engineering.
"""

import argparse
import html
import re
import urllib.parse
import urllib.request
from pathlib import Path

BASE_WIKI_URL = (
    "https://github.com/ferragina/AlgorithmEngineering/wiki/"
    "Algorithm-Engineering-(a.a.-2026%E2%80%9027)"
)
TARGET_YEARS = ("2024", "2025")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AE-Exam-Downloader/1.0)"}


def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def find_year_pages(main_url: str) -> dict[str, str]:
    """Trova nella pagina principale i link alle pagine wiki 2024-25 e 2025-26."""
    page = fetch_html(main_url)
    year_pages: dict[str, str] = {}

    for match in re.finditer(r'href="([^"]*Algorithm-Engineering-\(a\.a\.-[^"]+)"', page):
        href = html.unescape(match.group(1))
        full_url = urllib.parse.urljoin("https://github.com", href)
        decoded = urllib.parse.unquote(full_url)
        if "2024" in decoded:
            year_pages["2024-2025"] = full_url
        elif "2025" in decoded:
            year_pages["2025-2026"] = full_url

    return dict(sorted(year_pages.items()))


def extract_exam_section(page_html: str) -> str:
    """Estrae il blocco HTML compreso tra la sezione Exam e la sezione successiva."""
    exam_anchor = re.search(r'id="user-content-exam"', page_html, re.IGNORECASE)
    if not exam_anchor:
        return page_html

    start = exam_anchor.start()
    next_h2 = re.search(r"<div[^>]*class=\"markdown-heading\"[^>]*><h2", page_html[start + 50 :])
    if not next_h2:
        next_h2 = re.search(r"<h2\b", page_html[start + 50 :])

    if next_h2:
        return page_html[start : start + 50 + next_h2.start()]
    return page_html[start:]


def to_direct_download_url(url: str) -> str:
    """Converte i link Dropbox (dl=0 -> dl=1) per il download diretto."""
    parsed = urllib.parse.urlparse(url)
    if "dropbox.com" not in parsed.netloc:
        return url
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    query["dl"] = ["1"]
    new_query = urllib.parse.urlencode(query, doseq=True)
    return urllib.parse.urlunparse(parsed._replace(query=new_query))


def extract_exam_links(page_html: str, include_results: bool = False) -> list[tuple[str, str]]:
    """Restituisce una lista di (filename, direct_url) dalla sezione Exam."""
    section = extract_exam_section(page_html)
    seen_urls: set[str] = set()
    results: list[tuple[str, str]] = []

    for match in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', section, re.S):
        raw_href = html.unescape(match.group(1)).strip()
        label = re.sub(r"<[^>]+>", "", html.unescape(match.group(2))).strip().lower()

        if "dropbox.com" not in raw_href:
            continue
        if not include_results and "result" in label:
            continue

        direct_url = to_direct_download_url(raw_href)
        if direct_url in seen_urls:
            continue
        seen_urls.add(direct_url)

        filename = Path(urllib.parse.urlparse(direct_url).path).name
        if not filename:
            continue
        results.append((filename, direct_url))

    return results


def download_file(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp, dest.open("wb") as out:
        while chunk := resp.read(65536):
            out.write(chunk)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scarica midterm e compiti passati (2024/2025 e 2025/2026) dalla wiki AE."
    )
    parser.add_argument(
        "-o",
        "--out",
        type=Path,
        default=Path("exams"),
        help="Cartella di destinazione (default: ./exams)",
    )
    parser.add_argument(
        "--include-results",
        action="store_true",
        help="Include anche i PDF dei risultati/graduatorie",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Mostra i file trovati senza scaricarli",
    )
    args = parser.parse_args()

    print(f"Lettura indice wiki: {BASE_WIKI_URL}")
    year_pages = find_year_pages(BASE_WIKI_URL)
    if not year_pages:
        print("Nessuna pagina 2024/2025 o 2025/2026 trovata.")
        return 1

    for year_label, page_url in year_pages.items():
        print(f"\n=== Anno Accademico {year_label} ===")
        print(f"Pagina: {page_url}")
        page_html = fetch_html(page_url)
        links = extract_exam_links(page_html, include_results=args.include_results)

        target_dir = args.out / year_label
        if not args.dry_run:
            target_dir.mkdir(parents=True, exist_ok=True)

        for filename, direct_url in links:
            dest = target_dir / filename
            if args.dry_run:
                print(f"  [DRY-RUN] {filename} <- {direct_url}")
                continue
            if dest.exists() and dest.stat().st_size > 0:
                print(f"  [SKIP] {dest} (già presente)")
                continue
            print(f"  [DOWN] {dest} ...")
            try:
                download_file(direct_url, dest)
                print(f"         OK ({dest.stat().st_size} byte)")
            except Exception as exc:
                print(f"         ERRORE: {exc}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
