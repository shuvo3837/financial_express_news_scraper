# probe_completeness.py
import os, time, requests, re
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

BASE = "https://today.thefinancialexpress.com.bd"
email = os.getenv("FE_CONTACT_EMAIL", "")
assert email, "set FE_CONTACT_EMAIL first"
s = requests.Session()
s.headers["User-Agent"] = f"Academic research, contact: {email}"

def links(url):
    r = s.get(url, timeout=30); time.sleep(3)
    soup = BeautifulSoup(r.text, "html.parser")
    out = []
    for a in soup.find_all("a", href=True):
        p = urlparse(urljoin(url, a["href"])).path
        if p.count("/") >= 2 and not p.startswith(("/page", "/archive", "/search", "/uploads")):
            out.append(p)
    return r.status_code, list(dict.fromkeys(out))

print("robots.txt:", s.get(BASE + "/robots.txt", timeout=30).text[:600]); time.sleep(3)

# (क) section-এ pagination আছে কি
for u in [f"{BASE}/stock-corporate", f"{BASE}/stock-corporate?page=2", f"{BASE}/stock-corporate?date=15-02-2015"]:
    st, ls = links(u); print(u, st, len(ls), ls[:3])

# (খ) search?page=N এর ক্রম: প্রতিটার প্রথম ৩ link-এর শেষ ১০ অঙ্ক (epoch) দেখুন
for n in [1, 3000, 9000, 12000]:
    st, ls = links(f"{BASE}/search?page={n}")
    ep = [re.search(r"-(\d{10})$", p).group(1) for p in ls if re.search(r"-(\d{10})$", p)][:3]
    print("search page", n, st, len(ls), "epochs:", ep)