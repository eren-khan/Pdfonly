#!/usr/bin/env python3
"""PDFonly local server — serves UI + proxies 6 free PDF sources in parallel."""
import http.server, socketserver, json, urllib.parse, urllib.request, re
import concurrent.futures

PORT = 8080

# ---------- arXiv ----------
def search_arxiv(q):
    url = ("http://export.arxiv.org/api/query?search_query=all:"
           + urllib.parse.quote(q) + "&max_results=10")
    try:
        with urllib.request.urlopen(url, timeout=12) as r:
            xml = r.read().decode("utf-8", "ignore")
    except Exception as e:
        print("arXiv error:", e); return []
    out = []
    for entry in re.findall(r"<entry>([\s\S]*?)</entry>", xml):
        def get(tag):
            m = re.search(r"<%s[^>]*>([\s\S]*?)</%s>" % (tag, tag), entry)
            return m.group(1).strip() if m else ""
        pdf  = re.search(r'<link[^>]*title="pdf"[^>]*href="([^"]+)"', entry)
        page = re.search(r"<id>([^<]+)</id>", entry)
        authors = re.findall(r"<name>([^<]+)</name>", entry)[:3]
        out.append({
            "title": re.sub(r"\s+", " ", get("title")),
            "authors": ", ".join(authors),
            "year": get("published")[:4],
            "source": "arXiv",
            "pdf": pdf.group(1) if pdf else "",
            "page": page.group(1) if page else "",
        })
    return out

# ---------- OpenAlex ----------
def search_openalex(q):
    url = ("https://api.openalex.org/works?search=" + urllib.parse.quote(q)
           + "&per-page=10&filter=is_oa:true")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PDFonly/1.0 (mailto:you@example.com)"})
        with urllib.request.urlopen(req, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
    except Exception as e:
        print("OpenAlex error:", e); return []
    out = []
    for w in data.get("results", []):
        pdf = (w.get("open_access") or {}).get("oa_url") or \
              (w.get("primary_location") or {}).get("pdf_url") or ""
        if not pdf: continue
        out.append({
            "title": w.get("title") or "",
            "authors": ", ".join((a.get("author") or {}).get("display_name", "")
                                 for a in (w.get("authorships") or [])[:3]),
            "year": w.get("publication_year") or "",
            "source": "OpenAlex",
            "pdf": pdf,
            "page": w.get("id") or "",
        })
    return out

# ---------- Project Gutenberg (via Gutendex) ----------
def search_gutenberg(q):
    url = "https://gutendex.com/books?search=" + urllib.parse.quote(q)
    try:
        with urllib.request.urlopen(url, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
    except Exception as e:
        print("Gutenberg error:", e); return []
    out = []
    for b in (data.get("results") or [])[:10]:
        formats = b.get("formats") or {}
        pdf = formats.get("application/pdf") or \
              formats.get("text/html") or \
              formats.get("application/epub+zip") or ""
        if not pdf: continue
        authors = ", ".join(a.get("name", "") for a in (b.get("authors") or [])[:2])
        year = ""
        if b.get("authors") and b["authors"][0].get("birth_year"):
            year = str(b["authors"][0]["birth_year"])
        out.append({
            "title": b.get("title") or "",
            "authors": authors,
            "year": year,
            "source": "Gutenberg",
            "pdf": pdf,
            "page": f"https://www.gutenberg.org/ebooks/{b.get('id')}",
        })
    return out

# ---------- Internet Archive ----------
def search_archive(q):
    url = ("https://archive.org/advancedsearch.php?q="
           + urllib.parse.quote(q + " AND mediatype:texts")
           + "&fl[]=identifier&fl[]=title&fl[]=creator&fl[]=year&rows=10&output=json")
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
    except Exception as e:
        print("Archive error:", e); return []
    out = []
    for d in data.get("response", {}).get("docs", []):
        ident = d.get("identifier")
        if not ident: continue
        creator = d.get("creator") or ""
        if isinstance(creator, list):
            creator = ", ".join(creator)
        out.append({
            "title": d.get("title") or "",
            "authors": creator,
            "year": str(d.get("year") or ""),
            "source": "Archive",
            "pdf": f"https://archive.org/download/{ident}/{ident}.pdf",
            "page": f"https://archive.org/details/{ident}",
        })
    return out

# ---------- DOAJ ----------
def search_doaj(q):
    url = "https://doaj.org/api/v2/search/articles/" + urllib.parse.quote(q) + "?pageSize=10"
    try:
        with urllib.request.urlopen(url, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
    except Exception as e:
        print("DOAJ error:", e); return []
    out = []
    for r in data.get("results", []):
        bj = r.get("bibjson") or {}
        pdf = page = ""
        for l in (bj.get("link") or []):
            u = l.get("url", "")
            if u.endswith(".pdf") and not pdf: pdf = u
            if not page: page = u
        if not pdf and not page: continue
        out.append({
            "title": bj.get("title") or "",
            "authors": ", ".join(a.get("name", "") for a in (bj.get("author") or [])[:2]),
            "year": str(bj.get("year") or ""),
            "source": "DOAJ",
            "pdf": pdf,
            "page": page,
        })
    return out

# ---------- Semantic Scholar ----------
def search_semantic(q):
    url = ("https://api.semanticscholar.org/graph/v1/paper/search?query="
           + urllib.parse.quote(q)
           + "&fields=title,authors,year,openAccessPdf,url&limit=10")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PDFonly/1.0"})
        with urllib.request.urlopen(req, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
    except Exception as e:
        print("Semantic error:", e); return []
    out = []
    for p in data.get("data", []):
        oa = p.get("openAccessPdf") or {}
        pdf = oa.get("url") or ""
        if not pdf: continue
        out.append({
            "title": p.get("title") or "",
            "authors": ", ".join(a.get("name", "") for a in (p.get("authors") or [])[:2]),
            "year": str(p.get("year") or ""),
            "source": "Scholar",
            "pdf": pdf,
            "page": p.get("url") or "",
        })
    return out

SOURCES = [search_arxiv, search_openalex, search_gutenberg,
           search_archive, search_doaj, search_semantic]

def search_all(q):
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(SOURCES)) as ex:
        futures = [ex.submit(fn, q) for fn in SOURCES]
        for f in concurrent.futures.as_completed(futures):
            try: results.extend(f.result())
            except Exception as e: print("source error:", e)
    return results

class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/search"):
            qs = urllib.parse.urlparse(self.path).query
            q = urllib.parse.parse_qs(qs).get("q", [""])[0].strip()
            if not q:
                return self._json({"results": []}, 400)
            return self._json({"results": search_all(q)})
        return super().do_GET()

    def _json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a): pass

class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True

if __name__ == "__main__":
    print(f"PDFonly running at http://localhost:{PORT}")
    print("Sources: arXiv · OpenAlex · Gutenberg · Archive · DOAJ · Scholar")
    with ThreadedServer(("", PORT), Handler) as httpd:
        try: httpd.serve_forever()
        except KeyboardInterrupt: print("\nbye")
