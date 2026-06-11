"""
SAFE Financial Data Extractor - Final v5
Uses: XLSX Consolidated P&L (C2=current, C3=prev year) + PDF for Q1 2026/FY 2025
"""
import openpyxl
import fitz
import json
import os
import re
from datetime import datetime, timezone

PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"
OUTPUT = "/financial-dashboard/scrape_results/SAFE.json"
SHARES = 68082700

def parse_val(val):
    """Parse cell value to float, handling Romanian number formatting."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        if isinstance(val, float) and val != val:
            return None
        return float(val)
    if isinstance(val, str):
        val = val.strip()
        is_neg = False
        if val.startswith('(') and val.endswith(')'):
            val = val[1:-1]; is_neg = True
        if val.endswith('-'):
            val = '-' + val[:-1]
        if val.startswith('-'):
            is_neg = True; val = val[1:]
        val = val.replace(' ', '').replace(',', '')
        # Handle Romanian thousands separator: "267.519" = 267519
        if '.' in val:
            parts = val.split('.')
            if len(parts) == 2 and len(parts[1]) == 3:
                try:
                    without_period = float(parts[0] + parts[1])
                    with_decimal = float(val)
                    if with_decimal < 10000 and without_period > 10000:
                        val = parts[0] + parts[1]
                except: pass
        try:
            result = float(val)
        except ValueError:
            return None
        return -result if is_neg else result
    return None

def get_consolidated_pnl(wb):
    """Find Consolidated P&L sheet."""
    for sn in wb.sheetnames:
        if 'conso' in sn.lower():
            return wb[sn]
    # Fallback
    for sn in wb.sheetnames:
        if 'P&L' in sn:
            return wb[sn]
    return wb[wb.sheetnames[0]]

def extract_xlsx_consolidated(fname):
    """Extract Turnover & Net Income from Consolidated P&L.
    Returns: {'C2': (turnover, net_income), 'C3': (turnover, net_income)}"""
    path = os.path.join(PDF_DIR, fname)
    if not os.path.exists(path):
        print(f"  MISSING: {fname}")
        return None
    
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = get_consolidated_pnl(wb)
    
    c2_t, c2_n = None, None  # Current period (C2)
    c3_t, c3_n = None, None  # Previous period (C3)
    
    for row in ws.iter_rows(min_row=1, max_row=min(60, ws.max_row), values_only=True):
        r0 = str(row[0] or '').strip().lower() if row[0] else ''
        r1 = str(row[1] or '').strip().lower() if len(row) > 1 and row[1] else ''
        
        is_turnover = 'cifra de afaceri' in r0 or r1 == 'turnover'
        is_net = ('rezultat net' in r0 or 'net result' in r1 or 
                  'net profit' in r1 or 'profit net' in r0 or
                  'overall result' in r1)
        
        if is_turnover:
            if c2_t is None and len(row) > 2:
                c2_t = parse_val(row[2])
            if c3_t is None and len(row) > 3:
                c3_t = parse_val(row[3])
        
        if is_net:
            if c2_n is None and len(row) > 2:
                c2_n = parse_val(row[2])
            if c3_n is None and len(row) > 3:
                c3_n = parse_val(row[3])
    
    return {'C2': (c2_t, c2_n), 'C3': (c3_t, c3_n), 'fname': fname}

def extract_pdf(fname):
    """Extract Turnover & Net Income from PDF."""
    path = os.path.join(PDF_DIR, fname)
    if not os.path.exists(path):
        return None
    
    doc = fitz.open(path)
    full_text = ""
    for page in doc:
        full_text += page.get_text() + "\n"
    
    turnover = None
    net_income = None
    
    # Table extraction
    for page in doc:
        tables = page.find_tables()
        for table in tables:
            data = table.extract()
            for row in data:
                row_text = ' '.join([str(c).lower() for c in row if c])
                cells = [c for c in row if c]
                
                if not turnover and ('turnover' in row_text or 'cifra de afaceri' in row_text):
                    for cell in cells:
                        val = parse_val(cell)
                        if val and 100000 < val < 200000000:
                            turnover = val
                            break
                
                if not net_income and ('net result' in row_text or 'rezultat net' in row_text or 
                                       'net profit' in row_text):
                    for cell in cells:
                        val = parse_val(cell)
                        if val and 1000 < abs(val) < 50000000:
                            net_income = val
                            break
    
    doc.close()
    return (turnover, net_income)

###
# STEP 1: Extract all XLSX data
###
print("=== Extracting XLSX Consolidated P&L ===")
xlsx_data = {}

for fname in sorted(os.listdir(PDF_DIR)):
    if not fname.endswith('.xlsx'):
        continue
    
    result = extract_xlsx_consolidated(fname)
    if result:
        c2_t, c2_n = result['C2']
        c3_t, c3_n = result['C3']
        print(f"  {fname}: C2=(T={c2_t}, N={c2_n})  C3=(T={c3_t}, N={c3_n})")
        xlsx_data[fname] = result

###
# STEP 2: Build raw cumulative data from XLSX + cross-refs
###
# Map: (year, period) -> (turnover, net_income, source)
raw = {}

# Direct from XLSX (C2 = current)
file_to_period = {
    'SAFE-Q1-2024.xlsx': (2024, 'Q1'),
    'SAFE-H1-2024.xlsx': (2024, 'H1'),
    'SAFE-Q3-2024.xlsx': (2024, 'T3'),
    'SAFE-2024-Annual.xlsx': (2024, 'FY'),
    'SAFE-Q1-2025.xlsx': (2025, 'Q1'),
    'SAFE-H1-2025.xlsx': (2025, 'H1'),
    'SAFE-T3-2025.xlsx': (2025, 'T3'),
    'SAFE-2023-Annual.xlsx': (2023, 'FY'),
}

for fname, (year, period) in file_to_period.items():
    if fname in xlsx_data:
        t, n = xlsx_data[fname]['C2']
        if t is not None or n is not None:
            raw[(year, period)] = (t, n, f'XLSX:{fname}')
            print(f"  DIRECT {year} {period}: T={t}, N={n}")

# Cross-ref: C3 (prev year) from newer XLSX files
cross_refs = [
    ('SAFE-Q1-2024.xlsx', 2023, 'Q1'),
    ('SAFE-H1-2024.xlsx', 2023, 'H1'),
    ('SAFE-Q3-2024.xlsx', 2023, 'T3'),
    ('SAFE-2024-Annual.xlsx', 2023, 'FY'),
    ('SAFE-2023-Annual.xlsx', 2022, 'FY'),
    ('SAFE-Q1-2025.xlsx', 2024, 'Q1'),   # Verify existing
]

for fname, year, period in cross_refs:
    if fname not in xlsx_data:
        continue
    if (year, period) in raw:
        print(f"  SKIP (already have) {year} {period}")
        continue
    t, n = xlsx_data[fname]['C3']
    if t is not None or n is not None:
        raw[(year, period)] = (t, n, f'XLSX-C3:{fname}')
        print(f"  CROSS {year} {period}: T={t}, N={n}")

# From older XLSX files for FY 2021 and FY 2022
if 'SAFE-2022-results-EN_excel.xlsx' in xlsx_data:
    t, n = xlsx_data['SAFE-2022-results-EN_excel.xlsx']['C2']
    if (t is not None or n is not None) and (2022, 'FY') not in raw:
        raw[(2022, 'FY')] = (t, n, 'XLSX:SAFE-2022-results-EN_excel.xlsx')
        print(f"  DIRECT FY 2022 (old XLSX): T={t}, N={n}")
    
    # C3 from 2022-results = FY 2021
    t2, n2 = xlsx_data['SAFE-2022-results-EN_excel.xlsx']['C3']
    if (2021, 'FY') not in raw:
        raw[(2021, 'FY')] = (t2, n2, 'XLSX-C3:SAFE-2022-results-EN_excel.xlsx')
        print(f"  CROSS FY 2021: T={t2}, N={n2}")

if 'SAFE-2021-results-EN_excel.xlsx' in xlsx_data:
    t, n = xlsx_data['SAFE-2021-results-EN_excel.xlsx']['C2']
    if (2021, 'FY') not in raw:
        raw[(2021, 'FY')] = (t, n, 'XLSX:SAFE-2021-results-EN_excel.xlsx')
        print(f"  DIRECT FY 2021: T={t}, N={n}")

###
# STEP 3: PDF extraction for Q1 2026 and FY 2025
###
print("\n=== PDF Extraction ===")
for fname, year, period in [
    ('SAFE-Q1-2026.pdf', 2026, 'Q1'),
    ('SAFE-FY-2025.pdf', 2025, 'FY'),
]:
    if (year, period) in raw:
        continue
    result = extract_pdf(fname)
    if result:
        t, n = result
        raw[(year, period)] = (t, n, f'PDF:{fname}')
        print(f"  PDF {year} {period}: T={t}, N={n}")

###
# STEP 4: Also get FY 2022 from SAFE-FY-2022 PDF if needed
###
if (2022, 'FY') not in raw:
    result = extract_pdf('SAFE-FY-2022.pdf')
    if result:
        t, n = result
        raw[(2022, 'FY')] = (t, n, 'PDF:SAFE-FY-2022.pdf')
        print(f"  PDF FY 2022: T={t}, N={n}")

###
# STEP 5: Display all cumulative data
###
print("\n=== All Cumulative Data ===")
for key in sorted(raw.keys()):
    t, n, src = raw[key]
    print(f"  {key}: T={t}, N={n}  [{src}]")

###
# STEP 6: Derive Individual Quarters
###
q_dates = {'Q1': '03-31', 'Q2': '06-30', 'Q3': '09-30', 'Q4': '12-31'}

def gt(k):
    d = raw.get(k)
    return d[0] if d else None

def gn(k):
    d = raw.get(k)
    return d[1] if d else None

def gs(k):
    d = raw.get(k)
    return d[2] if d else ''

def derive(year, q):
    if q == 'Q1':
        t, n = gt((year, 'Q1')), gn((year, 'Q1'))
        return t, n, f'{year} Q1'
    elif q == 'Q2':
        h1t, h1n = gt((year, 'H1')), gn((year, 'H1'))
        q1t, q1n = gt((year, 'Q1')), gn((year, 'Q1'))
        t = round(h1t - q1t) if h1t is not None and q1t is not None else None
        n = round(h1n - q1n) if h1n is not None and q1n is not None else None
        return t, n, f'{year} H1'
    elif q == 'Q3':
        t3t, t3n = gt((year, 'T3')), gn((year, 'T3'))
        h1t, h1n = gt((year, 'H1')), gn((year, 'H1'))
        t = round(t3t - h1t) if t3t is not None and h1t is not None else None
        n = round(t3n - h1n) if t3n is not None and h1n is not None else None
        return t, n, f'{year} T3'
    elif q == 'Q4':
        fyt, fyn = gt((year, 'FY')), gn((year, 'FY'))
        t3t, t3n = gt((year, 'T3')), gn((year, 'T3'))
        t = round(fyt - t3t) if fyt is not None and t3t is not None else None
        n = round(fyn - t3n) if fyn is not None and t3n is not None else None
        return t, n, f'{year} FY'
    return None, None, ''

# URL mapping for sources
url_base = 'https://safetech.ro/wp-content/uploads'
url_map = {
    'SAFE-Q1-2024.xlsx': f'{url_base}/2024/11/SAFE-Q1-2024.xlsx',
    'SAFE-H1-2024.xlsx': f'{url_base}/2024/11/SAFE-H1-2024.xlsx',
    'SAFE-Q3-2024.xlsx': f'{url_base}/2024/11/SAFE-Q3-2024.xlsx',
    'SAFE-2024-Annual.xlsx': f'{url_base}/2025/06/SAFE-2024-Annual.xlsx',
    'SAFE-Q1-2025.xlsx': f'{url_base}/2025/06/SAFE-Q1-2025.xlsx',
    'SAFE-H1-2025.xlsx': f'{url_base}/2025/09/SAFE-H1-2025.xlsx',
    'SAFE-T3-2025.xlsx': f'{url_base}/2025/12/SAFE-T3-2025.xlsx',
    'SAFE-2023-Annual.xlsx': f'{url_base}/2024/11/SAFE-2023-Annual.xlsx',
    'SAFE-2022-results-EN_excel.xlsx': f'{url_base}/2023/10/SAFE-2022-results-EN_excel.xlsx',
    'SAFE-2021-results-EN_excel.xlsx': f'{url_base}/2023/10/SAFE-2021-results-EN_excel.xlsx',
    'SAFE-Q1-2026.pdf': f'{url_base}/2026/05/SAFE_20260525143048_EN-SAFE-Q1-2026-Report.pdf',
    'SAFE-FY-2025.pdf': f'{url_base}/2026/03/SAFE_20260324182848_SAFE-EN-2025-Annual-Report.pdf',
    'SAFE-FY-2022.pdf': f'{url_base}/2023/08/SAFE_20230424211026_EN-SAFE-Annual-Report-2022-250423-VF.pdf',
}

def make_url(src_str):
    for key, url in url_map.items():
        if key in src_str:
            return url
    return ''

print("\n=== Derived Individual Quarters ===")
quarterly = []
for year, q in [(2023, 'Q3'), (2023, 'Q4'), 
                 (2024, 'Q1'), (2024, 'Q2'), (2024, 'Q3'), (2024, 'Q4'),
                 (2025, 'Q1'), (2025, 'Q2'), (2025, 'Q3'), (2025, 'Q4'),
                 (2026, 'Q1')]:
    t, n, src_label = derive(year, q)
    if t is None and n is None:
        print(f"  Q{q} {year}: NO DATA")
        continue
    
    entry = {
        'date': f'{year}-{q_dates[q]}',
        'items': {}
    }
    if t is not None:
        entry['items']['Total Revenue'] = t
    if n is not None:
        entry['items']['Net Income'] = n
    
    url = make_url(src_label)
    if url:
        entry['source_url'] = url
    
    quarterly.append(entry)
    print(f"  Q{q} {year}: Rev={t}, NI={n}  src={src_label}  url={url}")

print("\n=== Annual ===")
annual = []
for year in [2021, 2022, 2023, 2024, 2025]:
    t, n = gt((year, 'FY')), gn((year, 'FY'))
    src = gs((year, 'FY'))
    entry = {'date': f'{year}-12-31', 'items': {}}
    if t is not None:
        entry['items']['Total Revenue'] = round(t)
    if n is not None:
        entry['items']['Net Income'] = round(n)
    url = make_url(src)
    if url:
        entry['source_url'] = url
    annual.append(entry)
    print(f"  FY {year}: Rev={round(t) if t else 'N/A'}, NI={round(n) if n else 'N/A'}  [{src}]  url={url}")

###
# STEP 7: Verify quarterly sums match annual
###
print("\n=== Validation ===")
for year in range(2023, 2026):
    q_sum_t = sum(e['items'].get('Total Revenue', 0) or 0 
                  for e in quarterly 
                  if e['date'].startswith(str(year)))
    q_sum_n = sum(e['items'].get('Net Income', 0) or 0 
                  for e in quarterly 
                  if e['date'].startswith(str(year)))
    
    ann = next((a for a in annual if a['date'].startswith(str(year))), None)
    if ann:
        ann_t = ann['items'].get('Total Revenue')
        ann_n = ann['items'].get('Net Income')
        
        rev_ok = abs(q_sum_t - ann_t) < 100 if ann_t else True
        ni_ok = abs(q_sum_n - ann_n) < 100 if ann_n else True
        
        status = "✓" if rev_ok and ni_ok else "⚠️"
        print(f"  {year}: Q-sum T={q_sum_t} vs Annual T={ann_t} (diff={q_sum_t - ann_t if ann_t else 'N/A'}) {status}")
        print(f"  {year}: Q-sum N={q_sum_n} vs Annual N={ann_n} (diff={q_sum_n - ann_n if ann_n else 'N/A'}) {status}")

###
# STEP 8: Calculate metrics
###
eps = None
for a in reversed(annual):
    ni = a['items'].get('Net Income')
    if ni:
        eps = round(ni / SHARES, 4)
        break

# TTM EPS: last 4 quarters
last4 = quarterly[-4:]
ttm_ni = sum(e['items'].get('Net Income', 0) or 0 for e in last4)
ttm_eps = round(ttm_ni / SHARES, 4)
print(f"\nEPS (latest annual): {eps}")
print(f"EPS (TTM last 4Q): {ttm_eps}")

###
# STEP 9: Build final JSON
###
output = {
    'symbol': 'SAFE',
    'nume': 'Safetech Innovations',
    'scraped_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    'shares_outstanding': SHARES,
    'metrics': {
        'trailingPE': None,
        'eps': ttm_eps
    },
    'quarterly': quarterly,
    'annual': annual
}

# Sanitize: no NaN
def clean(obj):
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [clean(v) for v in obj]
    elif isinstance(obj, float) and obj != obj:
        return None
    return obj

output = clean(output)

with open(OUTPUT, 'w') as f:
    json.dump(output, f, indent=2, ensure_ascii=False)

print(f"\n✅ Written to {OUTPUT}")
print(json.dumps(output, indent=2, ensure_ascii=False))
