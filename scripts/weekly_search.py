#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Weekly Literature Search & Zotero Import

Usage:
    1. Edit search_config.json with your API keys, search queries, and Zotero collections.
    2. Run: python weekly_search.py
    Output: JSON of found papers for the agent to use in report generation.
"""

import sys, io, os, json, re, urllib.request, urllib.error, urllib.parse, time, ssl
from datetime import datetime, timezone
import xml.etree.ElementTree as ET

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "search_config.json")
with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    CFG = json.load(f)

TAVILY_KEY = CFG.get("tavily_api_key", "")
ZOTERO_KEY = CFG.get("zotero_api_key", "")
ZOTERO_UID = CFG.get("zotero_user_id", "")
SECTIONS = CFG.get("sections", [])
HIGH_IF_JOURNALS = CFG.get("high_if_journals", [])
KEYWORDS = CFG.get("relevance_keywords", [])
COLLECTIONS = CFG.get("zotero_collections", {})
TARGET_PER_SECTION = CFG.get("papers_per_section", 3)
MAX_YEARS_BACK = CFG.get("max_years_back", 5)

ssl_ctx = ssl.create_default_context()
ssl_ctx.check_hostname = False
ssl_ctx.verify_mode = ssl.CERT_NONE


def http_get(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers=headers or {})
    req.add_header("User-Agent", "WeeklyLitSearch/1.0")
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
        return resp.read().decode("utf-8", errors="replace")


def http_post(url, data, headers=None, timeout=15):
    hdrs = headers or {}
    hdrs["User-Agent"] = "WeeklyLitSearch/1.0"
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
        return resp.read().decode("utf-8", errors="replace")


def get_existing_dois():
    dois = set()
    start = 0
    while True:
        url = f"https://api.zotero.org/users/{ZOTERO_UID}/items?limit=100&start={start}"
        try:
            data = http_get(url, {"Zotero-API-Key": ZOTERO_KEY})
            items = json.loads(data)
            if not items: break
            for item in items:
                doi = item.get("data", {}).get("DOI", "")
                if doi: dois.add(doi.lower().strip())
            start += 100
        except Exception as e:
            print(f"  Warning: {e}"); break
    return dois


def is_high_if_journal(journal_name):
    if not journal_name: return False
    jn = journal_name.lower().strip()
    for hj in HIGH_IF_JOURNALS:
        if hj.replace(" ", "") in jn.replace(" ", ""): return True
    return False


def is_relevant(title, abstract=""):
    combined = (title + " " + abstract).lower()
    for kw in KEYWORDS:
        if kw.lower() in combined: return True
    return False


def pubmed_search(query, max_results=10):
    params = urllib.parse.urlencode({
        "db": "pubmed", "term": query, "retmax": max_results,
        "retmode": "json", "sort": "date",
        "mindate": f"{datetime.now().year - MAX_YEARS_BACK}/01/01",
        "maxdate": f"{datetime.now().year + 1}/12/31", "datetype": "pdat",
    })
    url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?{params}"
    return json.loads(http_get(url)).get("esearchresult", {}).get("idlist", [])


def pubmed_fetch(pmids):
    if not pmids: return []
    params = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"})
    url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?{params}"
    root = ET.fromstring(http_get(url))
    articles = []
    for pa in root.findall(".//PubmedArticle"):
        article = pa.find(".//Article")
        if article is None: continue
        title = article.findtext(".//ArticleTitle", "")
        journal = article.findtext(".//Journal/Title", "")
        doi = ""
        for eloc in article.findall(".//ELocationID"):
            if eloc.get("EIdType") == "doi": doi = eloc.text or ""
        pub_date = article.find(".//Journal/JournalIssue/PubDate")
        year = pub_date.findtext("Year", "") if pub_date is not None else ""
        authors = []
        for auth in article.findall(".//Author"):
            ln = auth.findtext("LastName", ""); fn = auth.findtext("ForeName", "")
            if ln: authors.append({"lastName": ln, "firstName": fn})
        abstract_parts = []
        for ab in article.findall(".//Abstract/AbstractText"):
            text = "".join(ab.itertext()).strip()
            if text: abstract_parts.append(text)
        articles.append({
            "pmid": pa.findtext(".//PMID", ""), "title": title, "journal": journal,
            "doi": doi, "year": year, "authors": authors,
            "abstract": " ".join(abstract_parts)[:5000],
        })
    return articles


def zotero_import(article, col_key):
    item = {
        "itemType": "journalArticle",
        "title": article["title"],
        "DOI": article["doi"],
        "url": f"https://doi.org/{article['doi']}" if article["doi"] else "",
        "publicationTitle": article["journal"],
        "date": article.get("year", ""),
        "extra": f"PMID: {article['pmid']}" if article.get("pmid") else "",
        "creators": [{"creatorType": "author", **a} for a in article.get("authors", [])[:20]],
        "collections": [col_key],
        "tags": [{"tag": "WeeklyLitSearch"}],
    }
    body = json.dumps([item]).encode("utf-8")
    headers = {"Content-Type": "application/json", "Zotero-API-Key": ZOTERO_KEY, "Zotero-API-Version": "3"}
    try:
        resp = http_post(f"https://api.zotero.org/users/{ZOTERO_UID}/items", body, headers)
        key = json.loads(resp).get("successful", {}).get("0", {}).get("key", "?")
        return True, key
    except Exception as e:
        return False, str(e)


def search_section(queries):
    all_articles = []; seen_titles = set()
    for query in queries:
        try:
            pmids = pubmed_search(query, 10)
            for a in pubmed_fetch(pmids):
                t = a["title"].lower()
                if t in seen_titles: continue
                seen_titles.add(t)
                if a["doi"] and is_high_if_journal(a["journal"]) and is_relevant(a["title"], a.get("abstract", "")):
                    all_articles.append(a)
            time.sleep(0.5)
        except Exception as e:
            print(f"  Query error: {e}")
    seen_dois = set(); unique = []
    for a in all_articles:
        d = a["doi"].lower()
        if d and d not in seen_dois: seen_dois.add(d); unique.append(a)
    return unique[:TARGET_PER_SECTION]


def main():
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print(f"[{date_str}] Starting weekly search...")
    existing_dois = get_existing_dois()
    total_imported = 0
    imported_papers = {}

    for section in SECTIONS:
        sec_key = section.get("key", "unknown")
        sec_name = section.get("name", sec_key)
        queries = section.get("queries", [])
        col_key = COLLECTIONS.get(sec_key, "")
        print(f"\n[{date_str}] === {sec_name} ===")
        articles = search_section(queries)
        print(f"  Found {len(articles)} papers")
        imported_papers[sec_key] = []
        for article in articles:
            doi = article["doi"]
            title = article["title"]
            if doi and doi.lower() in existing_dois:
                print(f"  Skip: {title[:60]}")
                imported_papers[sec_key].append(article)
                continue
            print(f"  Import: {title[:60]}...")
            success, msg = zotero_import(article, col_key)
            if success:
                total_imported += 1; print(f"  OK ({msg})")
            else:
                print(f"  FAIL: {msg}")
            imported_papers[sec_key].append(article)
            time.sleep(1)

    print(f"\n[{date_str}] Done. Imported {total_imported} new papers.")
    output = {
        "date": date_str, "total_imported": total_imported,
        "papers": {k: [{"pmid": a["pmid"], "title": a["title"], "journal": a["journal"],
                         "doi": a["doi"], "year": a["year"],
                         "authors": [f"{x['lastName']} {x['firstName']}".strip() for x in a.get("authors", [])],
                         "abstract": a.get("abstract", "")} for a in v] for k, v in imported_papers.items()}
    }
    print("\n---PAPERS_JSON---")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    print("---END_PAPERS_JSON---")

if __name__ == "__main__":
    main()