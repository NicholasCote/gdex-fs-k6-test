#!/usr/bin/env python3
"""Build a large, varied list of gdex-fs files for k6 load testing.

Crawls product directories below the dataset roots (which serve legacy index.html
instead of a listing), samples months spread across the record, and writes one
path per line to files.txt. Stdlib only.

  python3 build_file_list.py --months-per-product 12 --min-size 100M --max-files 1500
"""
import argparse, random, re, sys, time, urllib.error, urllib.parse, urllib.request

BASE = "https://gdex-fs.k8s.ucar.edu"
# ERA5 (ds633.0) product directories; missing ones are skipped.
DEFAULT_PRODUCTS = [
    "/d633000/e5.oper.an.sfc/",
    "/d633000/e5.oper.an.pl/",
    "/d633000/e5.oper.fc.sfc.accumu/",
    "/d633000/e5.oper.fc.sfc.instan/",
    "/d633000/e5.oper.fc.sfc.meanflux/",
    "/d633000/e5.oper.an.ml/",
]
ROW = re.compile(r'<a href="([^"?]+)">[^<]*</a>\s+\d{2}-\w{3}-\d{4} \d{2}:\d{2}\s+(\S+)')
UNITS = {"K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4}


def size(s):
    if s == "-":
        return None
    return int(float(s[:-1]) * UNITS[s[-1]]) if s[-1] in UNITS else int(s)


def listing(path):
    with urllib.request.urlopen(BASE + path, timeout=120) as r:
        html = r.read().decode("utf-8", "replace")
    if "<title>Index of" not in html:
        raise ValueError("not an autoindex page (legacy index.html?)")
    for href, sz in ROW.findall(html):
        if not href.startswith("../"):
            yield urllib.parse.urljoin(path, href), size(sz)


def human(n):
    for u in "BKMGT":
        if n < 1024:
            return f"{n:.1f}{u}"
        n /= 1024
    return f"{n:.1f}P"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--product", action="append", help="product dir to crawl (repeatable)")
    ap.add_argument("--months-per-product", type=int, default=12)
    ap.add_argument("--min-size", default="100M", help="skip files smaller than this")
    ap.add_argument("--max-files", type=int, default=1500)
    ap.add_argument("--delay", type=float, default=0.2)
    ap.add_argument("--out", default="files.txt")
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()
    random.seed(a.seed)
    min_size = size(a.min_size)

    files = []
    for prod in a.product or DEFAULT_PRODUCTS:
        try:
            months = [p for p, s in listing(prod) if s is None]
        except (urllib.error.HTTPError, ValueError) as e:
            print(f"skip {prod}: {e}", file=sys.stderr)
            continue
        picked = random.sample(months, min(a.months_per_product, len(months)))
        print(f"{prod}: {len(months)} subdirs, sampling {len(picked)}", file=sys.stderr)
        for m in picked:
            try:
                got = [(s, p) for p, s in listing(m) if s and s >= min_size]
            except Exception as e:
                print(f"  ! {m}: {e}", file=sys.stderr)
                continue
            files.extend(got)
            time.sleep(a.delay)

    if not files:
        sys.exit("no files found")
    random.shuffle(files)
    files = files[: a.max_files]
    with open(a.out, "w") as f:
        f.writelines(p + "\n" for _, p in files)

    sizes = sorted(s for s, _ in files)
    pct = lambda q: human(sizes[int(q * (len(sizes) - 1))])
    print(f"\nwrote {len(files)} paths to {a.out}", file=sys.stderr)
    print(f"working set {human(sum(sizes))}; size p10 {pct(.1)}  p50 {pct(.5)}  "
          f"p90 {pct(.9)}  max {human(sizes[-1])}", file=sys.stderr)


if __name__ == "__main__":
    main()