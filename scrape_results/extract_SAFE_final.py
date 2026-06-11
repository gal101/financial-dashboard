"""
SAFE Final Extraction - All corrections applied.
"""
import openpyxl, fitz, json, os, re
from datetime import datetime, timezone

PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"
OUTPUT = "/financial-dashboard/scrape_results/SAFE.json"
SHARES = 68082700
URL_BASE = "https://safetech.ro/wp-content/uploads"

def parse_val(val):
    if val is None: return None
    if isinstance(val, (int, float)):
        if isinstance(val, float) and val != val: return None
        result = float(val)
        # Fix Excel Romanian thousands separator misinterpretation:
        # e.g., 267.519 stored as float (should be 267,519)
        if 0 < result < 10000 and result != int(result):
            candidate = round(result * 1000)
            if candidate > 10000:
                return float(candidate)
        return result
    if isinstance(val, str):
        val = val.strip()
        is_neg = False
        if val.startswith('(') and val.endswith(')'): val = val[1:-1]; is_neg = True
        if val.endswith('-'): val = '-' + val[:-1]
        if val.startswith('-'): is_neg = True; val = val[1:]
        val = val.replace(' ', '').replace(',', '')
        if '.' in val:
            parts = val.split('.')
            if len(parts) == 2 and len(parts[1]) == 3:
                try:
                    without = float(parts[0] + parts[1])
                    with_dot = float(val)
                    if with_dot < 10000 and without > 10000: val = parts[0] + parts[1]
                except: pass
        try: result = float(val)
        except ValueError: return None
        return -result if is_neg else result
    return None

def get_consolidated_pnl(wb):
    for sn in wb.sheetnames:
        if 'conso' in sn.lower() and ('P&L' in sn or 'profit' in sn.lower()):
            return wb[sn]
    for sn in wb.sheetnames:
        if 'conso' in sn.lower(): return wb[sn]
    for sn in wb.sheetnames:
        if 'P&L' in sn: return wb[sn]
    return wb[wb.sheetnames[0]]

def extract_xlsx_standard(fname):
    """Standard bilingual format: C0=RO, C1=EN, C2=current, C3=prev, C4=Δ%"""
    path = os.path.join(PDF_DIR, fname)
    if not os.path.exists(path): return None
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = get_consolidated_pnl(wb)
    c2_t, c2_n, c3_t, c3_n = None, None, None, None
    for row in ws.iter_rows(min_row=1, max_row=min(60, ws.max_row), values_only=True):
        r0 = str(row[0] or '').strip().lower() if row[0] else ''
        r1 = str(row[1] or '').strip().lower() if len(row) > 1 and row[1] else ''
        is_t = 'cifra de afaceri' in r0 or r1 == 'turnover'
        is_n = ('rezultat net' in r0 or 'net result' in r1 or 'net profit' in r1 or
                'profit net' in r0 or 'overall result' in r1)
        if is_t:
            if c2_t is None and len(row) > 2: c2_t = parse_val(row[2])
            if c3_t is None and len(row) > 3: c3_t = parse_val(row[3])
        if is_n:
            if c2_n is None and len(row) > 2: c2_n = parse_val(row[2])
            if c3_n is None and len(row) > 3: c3_n = parse_val(row[3])
    return {'C2': (c2_t, c2_n), 'C3': (c3_t, c3_n)}

def extract_xlsx_old_individual(fname):
    """Old format: C0=EN label, C1=2022, C2=2021, C3=Δ%. Individual only."""
    path = os.path.join(PDF_DIR, fname)
    if not os.path.exists(path): return None
    wb = openpyxl.load_workbook(path, data_only=True)
    # Find individual P&L sheet (NOT conso, NOT BS)
    for sn in wb.sheetnames:
        if 'indiv' in sn.lower() and ('P&L' in sn or 'profit' in sn.lower()):
            ws = wb[sn]
            break
    else:
        return None
    c1_t, c1_n, c2_t, c2_n = None, None, None, None  # C1=2022, C2=2021
    for row in ws.iter_rows(min_row=1, max_row=min(30, ws.max_row), values_only=True):
        r0 = str(row[0] or '').strip().lower() if row[0] else ''
        is_t = r0 == 'turnover'
        is_n = 'net result' in r0 or 'overall result' in r0
        if is_t:
            if c1_t is None and len(row) > 1: c1_t = parse_val(row[1])
            if c2_t is None and len(row) > 2: c2_t = parse_val(row[2])
        if is_n and 'per share' not in r0:
            if c1_n is None and len(row) > 1: c1_n = parse_val(row[1])
            if c2_n is None and len(row) > 2: c2_n = parse_val(row[2])
    return {'FY2022': (c1_t, c1_n), 'FY2021': (c2_t, c2_n)}

def extract_pdf(fname):
    path = os.path.join(PDF_DIR, fname)
    if not os.path.exists(path): return None, None
    doc = fitz.open(path)
    full_text = ""
    for page in doc: full_text += page.get_text() + "\n"
    t, n = None, None
    for page in doc:
        tables = page.find_tables()
        for table in tables:
            for row in table.extract():
                cells = [c for c in row if c]
                row_text = ' '.join([str(c).lower() for c in cells])
                if not t and ('turnover' in row_text or 'cifra de afaceri' in row_text):
                    for cell in cells:
                        v = parse_val(cell)
                        if v and 100000 < v < 200000000: t = v; break
                if not n and ('net result' in row_text or 'rezultat net' in row_text or
                             'net profit' in row_text):
                    for cell in cells:
                        v = parse_val(cell)
                        if v and 1000 < abs(v) < 50000000: n = v; break
    doc.close()
    return t, n

# ============== BUILD RAW CUMULATIVE DATA ==============
raw = {}

# 1. Standard bilingual XLSX files (Consolidated P&L)
std_files = {
    'SAFE-Q1-2024.xlsx': (2024, 'Q1'),
    'SAFE-H1-2024.xlsx': (2024, 'H1'),
    'SAFE-Q3-2024.xlsx': (2024, 'T3'),
    'SAFE-2024-Annual.xlsx': (2024, 'FY'),
    'SAFE-Q1-2025.xlsx': (2025, 'Q1'),
    'SAFE-H1-2025.xlsx': (2025, 'H1'),
    'SAFE-T3-2025.xlsx': (2025, 'T3'),
    'SAFE-2023-Annual.xlsx': (2023, 'FY'),
}

print("=== Standard XLSX ===")
for fname, (year, period) in std_files.items():
    r = extract_xlsx_standard(fname)
    if r and (r['C2'][0] or r['C2'][1]):
        raw[(year, period)] = (r['C2'][0], r['C2'][1], fname)
        print(f"  {year} {period}: T={r['C2'][0]}, N={r['C2'][1]} <- {fname}")

# 2. Cross-refs from C3 (prev year) 
cross = [
    ('SAFE-Q1-2024.xlsx', 2023, 'Q1'),
    ('SAFE-H1-2024.xlsx', 2023, 'H1'),
    ('SAFE-Q3-2024.xlsx', 2023, 'T3'),
    ('SAFE-2024-Annual.xlsx', 2023, 'FY'),  # verify consistency
    ('SAFE-2023-Annual.xlsx', 2022, 'FY'),
]

print("\n=== Cross-refs (C3 prev year) ===")
for fname, year, period in cross:
    if (year, period) in raw:
        print(f"  SKIP {year} {period} (already have)")
        continue
    r = extract_xlsx_standard(fname)
    if r and (r['C3'][0] or r['C3'][1]):
        raw[(year, period)] = (r['C3'][0], r['C3'][1], f'CROSS:{fname}')
        print(f"  {year} {period}: T={r['C3'][0]}, N={r['C3'][1]} <- C3 of {fname}")

# 3. Old individual format for FY2021
print("\n=== Old Format (Individual) ===")
old = extract_xlsx_old_individual('SAFE-2022-results-EN_excel.xlsx')
if old:
    if (2021, 'FY') not in raw:
        t, n = old['FY2021']
        raw[(2021, 'FY')] = (t, n, 'SAFE-2022-results-EN_excel.xlsx (individual)')
        print(f"  FY 2021 (individual): T={t}, N={n}")

# 4. PDF for Q1 2026 and FY 2025
print("\n=== PDF ===")
for fname, year, period in [
    ('SAFE-Q1-2026.pdf', 2026, 'Q1'),
    ('SAFE-FY-2025.pdf', 2025, 'FY'),
]:
    if (year, period) in raw: continue
    t, n = extract_pdf(fname)
    if t or n:
        raw[(year, period)] = (t, n, fname)
        print(f"  {year} {period}: T={t}, N={n} <- {fname}")

# 5. Derive individual quarters
q_dates = {'Q1': '03-31', 'Q2': '06-30', 'Q3': '09-30', 'Q4': '12-31'}

def gt(k):
    d = raw.get(k)
    return round(d[0]) if d and d[0] is not None else None

def gn(k):
    d = raw.get(k)
    return round(d[1]) if d and d[1] is not None else None

def gs(k):
    d = raw.get(k)
    return d[2] if d else ''

def derive(year, q):
    if q == 'Q1':
        return gt((year, 'Q1')), gn((year, 'Q1')), gs((year, 'Q1'))
    h1t, h1n = gt((year, 'H1')), gn((year, 'H1'))
    q1t, q1n = gt((year, 'Q1')), gn((year, 'Q1'))
    if q == 'Q2':
        t = round(h1t - q1t) if h1t is not None and q1t is not None else None
        n = round(h1n - q1n) if h1n is not None and q1n is not None else None
        return t, n, gs((year, 'H1'))
    t3t, t3n = gt((year, 'T3')), gn((year, 'T3'))
    if q == 'Q3':
        t = round(t3t - h1t) if t3t is not None and h1t is not None else None
        n = round(t3n - h1n) if t3n is not None and h1n is not None else None
        return t, n, gs((year, 'T3'))
    fyt, fyn = gt((year, 'FY')), gn((year, 'FY'))
    if q == 'Q4':
        t = round(fyt - t3t) if fyt is not None and t3t is not None else None
        n = round(fyn - t3n) if fyn is not None and t3n is not None else None
        return t, n, gs((year, 'FY'))
    return None, None, ''

# URL map
url_map = {
    'SAFE-Q1-2024.xlsx': f'{URL_BASE}/2024/11/SAFE-Q1-2024.xlsx',
    'SAFE-H1-2024.xlsx': f'{URL_BASE}/2024/11/SAFE-H1-2024.xlsx',
    'SAFE-Q3-2024.xlsx': f'{URL_BASE}/2024/11/SAFE-Q3-2024.xlsx',
    'SAFE-2024-Annual.xlsx': f'{URL_BASE}/2025/06/SAFE-2024-Annual.xlsx',
    'SAFE-Q1-2025.xlsx': f'{URL_BASE}/2025/06/SAFE-Q1-2025.xlsx',
    'SAFE-H1-2025.xlsx': f'{URL_BASE}/2025/09/SAFE-H1-2025.xlsx',
    'SAFE-T3-2025.xlsx': f'{URL_BASE}/2025/12/SAFE-T3-2025.xlsx',
    'SAFE-2023-Annual.xlsx': f'{URL_BASE}/2024/11/SAFE-2023-Annual.xlsx',
    'SAFE-2022-results-EN_excel.xlsx': f'{URL_BASE}/2023/10/SAFE-2022-results-EN_excel.xlsx',
    'SAFE-Q1-2026.pdf': f'{URL_BASE}/2026/05/SAFE_20260525143048_EN-SAFE-Q1-2026-Report.pdf',
    'SAFE-FY-2025.pdf': f'{URL_BASE}/2026/03/SAFE_20260324182848_SAFE-EN-2025-Annual-Report.pdf',
}

def make_url(src):
    if not src: return ''
    clean_src = src.replace('CROSS:', '')
    for key in url_map:
        if key in clean_src:
            return url_map[key]
    return f'{URL_BASE}/{clean_src}'

# Build quarterly (include ALL quarters: Q1-Q4 for 2023-2025, Q1 for 2026)
print("\n=== Derived Quarters ===")
quarterly = []
quarters_spec = [
    (2023, 'Q1'), (2023, 'Q2'), (2023, 'Q3'), (2023, 'Q4'),
    (2024, 'Q1'), (2024, 'Q2'), (2024, 'Q3'), (2024, 'Q4'),
    (2025, 'Q1'), (2025, 'Q2'), (2025, 'Q3'), (2025, 'Q4'),
    (2026, 'Q1'),
]

for year, q in quarters_spec:
    t, n, src = derive(year, q)
    if t is None and n is None:
        print(f"  Q{q} {year}: NO DATA - SKIPPING")
        continue
    entry = {
        'date': f'{year}-{q_dates[q]}',
        'items': {}
    }
    if t is not None: entry['items']['Total Revenue'] = t
    if n is not None: entry['items']['Net Income'] = n
    url = make_url(src)
    if url: entry['source_url'] = url
    quarterly.append(entry)
    print(f"  Q{q} {year}: Rev={t}, NI={n}  [{src}]  url={url}")

# Annual
print("\n=== Annual ===")
annual = []
for year in [2021, 2022, 2023, 2024, 2025]:
    t, n = gt((year, 'FY')), gn((year, 'FY'))
    src = gs((year, 'FY'))
    entry = {'date': f'{year}-12-31', 'items': {}}
    if t is not None: entry['items']['Total Revenue'] = t
    if n is not None: entry['items']['Net Income'] = n
    url = make_url(src)
    if url: entry['source_url'] = url
    annual.append(entry)
    print(f"  FY {year}: Rev={t}, NI={n}  [{src}]  url={url}")

# Validation
print("\n=== Validation ===")
for year in range(2023, 2026):
    q_entries = [e for e in quarterly if e['date'].startswith(str(year))]
    q_sum_t = sum(e['items'].get('Total Revenue', 0) or 0 for e in q_entries)
    q_sum_n = sum(e['items'].get('Net Income', 0) or 0 for e in q_entries)
    ann = next((a for a in annual if a['date'].startswith(str(year))), None)
    if ann:
        ann_t = ann['items'].get('Total Revenue')
        ann_n = ann['items'].get('Net Income')
        rev_diff = q_sum_t - ann_t if ann_t else 'N/A'
        ni_diff = q_sum_n - ann_n if ann_n else 'N/A'
        rev_ok = abs(q_sum_t - ann_t) < 100 if ann_t else True
        ni_ok = abs(q_sum_n - ann_n) < 100 if ann_n else True
        status = "✓" if (rev_ok and ni_ok) else "⚠️ MISMATCH"
        print(f"  {year}: Q-sum T={q_sum_t} vs Annual T={ann_t} (Δ={rev_diff}) {status}")
        print(f"  {year}: Q-sum N={q_sum_n} vs Annual N={ann_n} (Δ={ni_diff}) {status}")

# EPS
ttm_ni = sum(e['items'].get('Net Income', 0) or 0 for e in quarterly[-4:])
ttm_eps = round(ttm_ni / SHARES, 4)
print(f"\nEPS (TTM): {ttm_eps}")

# Build output
output = {
    'symbol': 'SAFE',
    'nume': 'Safetech Innovations',
    'scraped_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    'shares_outstanding': SHARES,
    'metrics': {'trailingPE': None, 'eps': ttm_eps},
    'quarterly': quarterly,
    'annual': annual
}

def clean(obj):
    if isinstance(obj, dict): return {k: clean(v) for k, v in obj.items()}
    elif isinstance(obj, list): return [clean(v) for v in obj]
    elif isinstance(obj, float) and obj != obj: return None
    return obj

output = clean(output)

with open(OUTPUT, 'w') as f:
    json.dump(output, f, indent=2, ensure_ascii=False)

print(f"\n✅ Written {OUTPUT}")
