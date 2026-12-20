from harness import crawl


class Resp:
    def __init__(self, text, status=200, ctype="text/html", url=None, content=None):
        self.text, self.status_code, self.headers = text, status, {"content-type": ctype}
        self.url, self.history = url, []
        self.content = content if content is not None else text.encode()


HOME = """<html><head><title>Home page title for test</title>
<meta name="description" content="desc"><link rel="canonical" href="https://e.com/"></head>
<body><h1>Hi</h1><a href="/about">About</a><a href="https://other.com/x">x</a><img src=a.png></body></html>"""
ABOUT = "<html><head><title>About</title></head><body><a href='/'>home</a></body></html>"
SITEMAP = """<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://e.com/</loc></url><url><loc>https://e.com/private</loc></url></urlset>"""


class Sess:
    headers = {}
    def get(self, url, **kw):
        pages = {
            "https://e.com/robots.txt": Resp("User-agent: *\nDisallow: /private\nSitemap: https://e.com/sm.xml", ctype="text/plain"),
            "https://e.com/sm.xml": Resp(SITEMAP, ctype="application/xml"),
            "https://e.com/": Resp(HOME, url="https://e.com/"),
            "https://e.com/about": Resp(ABOUT, url="https://e.com/about"),
        }
        return pages.get(url, Resp("", 404, url=url))


def test_crawl(cfg):
    cfg.site_url = "https://e.com"
    cfg.crawl = {"delay_seconds": 0}
    out = crawl.crawl(cfg, session=Sess())
    by = {p["url"]: p for p in out["pages"]}
    assert out["robots_txt_found"] and out["sitemap_url_count"] == 2
    assert by["https://e.com/"]["internal_links"] == ["https://e.com/about"]
    assert by["https://e.com/"]["images_missing_alt"] == 1
    assert by["https://e.com/private"]["error"] == "blocked by robots.txt"
    assert by["https://e.com/about"]["title"] == "About"
