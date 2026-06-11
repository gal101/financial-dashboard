#!/usr/bin/env python3
"""Download and parse SMTL financial XLSX files via browserless CDP."""
import json, os, re, sys, requests, time

# Bootstrap to venv
VENV_PYTHON = "/opt/data/.venv/bin/python3"
if sys.executable != VENV_PYTHON:
    import subprocess
    result = subprocess.run([VENV_PYTHON, __file__] + sys.argv[1:])
    sys.exit(result.returncode)

import openpyxl
import asyncio
from playwright.async_api import async_playwright

BASE_URL = "https://simtel.ro"
PDF_DIR = "/financial-dashboard/scrape_results/SMTL_pdfs"
os.makedirs(PDF_DIR, exist_ok=True)

async def get_xlsx_urls():
    """Navigate to investor page, extract all XLSX download URLs."""
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("ws://localhost:3000")
        page = await browser.new_page()
        await page.goto(f"{BASE_URL}/investitori/", timeout=20000, wait_until="domcontentloaded")
        await page.wait_for_timeout(3000)

        # Get all links from the page
        xlsx_urls = await page.evaluate("""
            () => {
                const links = Array.from(document.querySelectorAll('a[href$=".xlsx"]'));
                return links.map(a => ({ url: a.href, text: a.textContent.trim() }));
            }
        """)
        print(f"Found {len(xlsx_urls)} XLSX links on page")

        # Also try WordPress pagination
        for page_num in range(2, 6):
            paginated = f"{BASE_URL}/investitori/page/{page_num}/"
            try:
                await page.goto(paginated, timeout=15000, wait_until="domcontentloaded")
                await page.wait_for_timeout(2000)
                more = await page.evaluate("""
                    () => {
                        const links = Array.from(document.querySelectorAll('a[href$=".xlsx"]'));
                        return links.map(a => ({ url: a.href, text: a.textContent.trim() }));
                    }
                """)
                if more:
                    xlsx_urls.extend(more)
                    print(f"  Page {page_num}: {len(more)} more XLSX links")
                else:
                    break
            except:
                break

        await browser.close()
        return xlsx_urls


async def get_calendar():
    """Extract calendar events from the investor page."""
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("ws://localhost:3000")
        page = await browser.new_page()
        await page.goto(f"{BASE_URL}/investitori/", timeout=20000, wait_until="domcontentloaded")
        await page.wait_for_timeout(3000)

        # Look for calendar tab/table
        calendar_events = await page.evaluate("""
            () => {
                const events = [];
                // Try to find calendar tables or lists
                const tables = document.querySelectorAll('table');
                tables.forEach(t => {
                    const rows = t.querySelectorAll('tr');
                    rows.forEach(r => {
                        const cells = r.querySelectorAll('td, th');
                        const text = Array.from(cells).map(c => c.textContent.trim()).join(' | ');
                        if (text) events.push(text);
                    });
                });
                return events;
            }
        """)
        await browser.close()
        return calendar_events


def parse_xlsx(filepath):
    """Parse a SMTL XLSX file and extract period, revenue, net income."""
    try:
        wb = openpyxl.load_workbook(filepath, data_only=True)
    except Exception as e:
        print(f"    FAILED to open: {e}")
        return None

    results = []
    for sn in wb.sheetnames:
        ws = wb[sn]
        rows = list(ws.iter_rows(values_only=True))
        print(f"    Sheet '{sn}': {len(rows)} rows")

        # Print first 8 rows to understand layout
        for i, row in enumerate(rows[:8]):
            vals = [str(v)[:30] if v else '' for v in row[:6]]
            print(f"      Row {i}: {vals}")

        # Find period from header (look for date in row 1-3)
        period_label = None
        for r_idx in range(min(4, len(rows))):
            for c in rows[r_idx]:
                if c and isinstance(c, (int, float)) and 2020 < c < 2030:
                    period_label = int(c)
                    break
                if c and isinstance(c, str) and re.search(r'20\d{2}', str(c)):
                    m = re.search(r'(20\d{2})', str(c))
                    if m:
                        period_label = m.group(1)
                    break
            if period_label:
                break

        # Find revenue and net income rows
        revenue = net_income = None
        for row in rows:
            label = str(row[0] or '').lower().strip()
            if not label:
                continue
            vals = row[1:] if len(row) > 1 else []

            if 'venituri din exploatare' in label or 'operating revenue' in label or 'cifra de afaceri' in label or 'total revenue' in label:
                # Find the current year column (usually second-to-last non-null)
                nums = [v for v in vals if isinstance(v, (int, float))]
                if len(nums) >= 2:
                    revenue = nums[-2]  # second to last = current year
                elif len(nums) == 1:
                    revenue = nums[0]
                print(f"      Revenue row: {label} -> {revenue}")

            if 'rezultat net' in label or 'net profit' in label or 'net income' in label or 'profitul perioadei' in label:
                nums = [v for v in vals if isinstance(v, (int, float))]
                if len(nums) >= 2:
                    net_income = nums[-2]
                elif len(nums) == 1:
                    net_income = nums[0]
                print(f"      NI row: {label} -> {net_income}")

        if revenue is not None or net_income is not None:
            results.append({
                'sheet': sn,
                'period': period_label,
                'revenue': revenue,
                'net_income': net_income,
                'source': filepath
            })

    return results


async def main():
    print("=== Step 1: Get XLSX URLs from simtel.ro ===")
    xlsx_links = await get_xlsx_urls()
    for l in xlsx_links:
        print(f"  {l['url']}")

    print("\n=== Step 2: Download XLSX files ===")
    downloaded = []
    for l in xlsx_links:
        url = l['url']
        fname = url.split('/')[-1].split('?')[0]
        fpath = os.path.join(PDF_DIR, fname)
        if os.path.exists(fpath) and os.path.getsize(fpath) > 1000:
            print(f"  {fname} — already exists")
            downloaded.append(fpath)
            continue
        try:
            r = requests.get(url, timeout=30, headers={'User-Agent': 'Mozilla/5.0'})
            with open(fpath, 'wb') as f:
                f.write(r.content)
            print(f"  {fname} — {len(r.content)} bytes")
            downloaded.append(fpath)
            time.sleep(1)
        except Exception as e:
            print(f"  {fname} — FAILED: {e}")

    print(f"\n=== Step 3: Parse XLSX files ===")
    all_data = {}
    for fp in sorted(downloaded):
        fname = os.path.basename(fp)
        print(f"\n  Parsing {fname}...")
        results = parse_xlsx(fp)
        if results:
            for r in results:
                period = r['period'] or fname
                if period not in all_data:
                    all_data[period] = []
                all_data[period].append(r)
                print(f"    -> period={r['period']} rev={r['revenue']} ni={r['net_income']}")
        else:
            print(f"    No data extracted")

    print(f"\n=== Step 4: Get Calendar ===")
    try:
        calendar = await get_calendar()
        print(f"Calendar events: {len(calendar)}")
        for c in calendar[:20]:
            print(f"  {c}")
    except Exception as e:
        print(f"Calendar FAILED: {e}")

    print("\n=== DONE ===")


if __name__ == "__main__":
    asyncio.run(main())
