#!/usr/bin/env python3
"""Complete SAFE financial data extraction and JSON builder."""

import json
import os
import sys
from datetime import datetime, timezone

# Add parse_val function
def parse_val(val):
    if val is None: return None
    if isinstance(val, (int, float)):
        if isinstance(val, float) and val != val: return None
        result = float(val)
        if 0 < result < 10000 and result != int(result):
            candidate = round(result * 1000)
            if candidate > 10000: return float(candidate)
        return result
    if isinstance(val, str):
        val = val.strip()
        is_neg = False
        if val.startswith('(') and val.endswith(')'):
            val = val[1:-1]; is_neg = True
        if val.endswith('-'): val = '-' + val[:-1]
        if val.startswith('-'): is_neg = True; val = val[1:]
        val = val.replace(' ', '').replace(',', '')
        if '.' in val:
            parts = val.split('.')
            if len(parts) == 2 and len(parts[1]) == 3:
                try:
                    without = float(parts[0] + parts[1])
                    with_dot = float(val)
                    if with_dot < 10000 and without > 10000:
                        val = parts[0] + parts[1]
                except: pass
        try: result = float(val)
        except ValueError: return None
        return -result if is_neg else result
    return None


def extract_from_consolidated_xlsx(filepath, current_col=2, prev_col=3):
    """Extract Turnover and Net result from a bilingual Consolidated P&L XLSX."""
    import openpyxl
    wb = openpyxl.load_workbook(filepath, data_only=True)
    
    # Find consolidated sheet
    ws = None
    for sn in wb.sheetnames:
        if 'conso' in sn.lower() or 'consolidated' in sn.lower():
            ws = wb[sn]
            break
    if ws is None:
        for sn in wb.sheetnames:
            if 'p&l' in sn.lower() and 'indiv' not in sn.lower():
                ws = wb[sn]
                break
    if ws is None:
        print(f"  WARN: No consolidated P&L sheet found in {filepath}")
        return None, None
    
    turnover_curr = None
    net_curr = None
    turnover_prev = None
    net_prev = None
    
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 50), values_only=True):
        if len(row) < 2:
            continue
        label_ro = str(row[0] or '').strip().lower()
        label_en = str(row[1] or '').strip().lower() if len(row) > 1 else ''
        
        is_turnover = ('cifra de afaceri' in label_ro or label_en == 'turnover')
        is_net = ('rezultat net' in label_ro or 'net result' in label_en or 
                  'profit net' in label_ro or 'net profit' in label_en)
        
        if is_turnover:
            if turnover_curr is None and len(row) > current_col:
                turnover_curr = parse_val(row[current_col])
            if turnover_prev is None and len(row) > prev_col:
                turnover_prev = parse_val(row[prev_col])
        
        if is_net:
            if net_curr is None and len(row) > current_col:
                net_curr = parse_val(row[current_col])
            if net_prev is None and len(row) > prev_col:
                net_prev = parse_val(row[prev_col])
    
    return (turnover_curr, net_curr), (turnover_prev, net_prev)


def extract_2022_consolidated(filepath):
    """Extract from SAFE-2022-results.xlsx which has special layout: col3=CONSOLIDATED."""
    import openpyxl
    wb = openpyxl.load_workbook(filepath, data_only=True)
    
    ws = None
    for sn in wb.sheetnames:
        if 'conso' in sn.lower():
            ws = wb[sn]
            break
    
    if ws is None:
        return None, None
    
    turnover = None
    net = None
    
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 30), values_only=True):
        label = str(row[0] or '').strip().lower()
        
        if label == 'turnover' and len(row) > 3:
            turnover = parse_val(row[3])  # Col 3 = CONSOLIDATED
        if ('net result' in label or 'net profit' in label) and len(row) > 3:
            net = parse_val(row[3])
    
    return turnover, net


def extract_2021_ifrs(filepath):
    """Extract FY2021 from SAFE-2021-results-EN_excel.xlsx IFRS sheet."""
    import openpyxl
    wb = openpyxl.load_workbook(filepath, data_only=True)
    
    ws = None
    for sn in wb.sheetnames:
        if 'ifrs' in sn.lower() and 'p&l' in sn.lower():
            ws = wb[sn]
            break
    
    if ws is None:
        return None, None
    
    turnover = None
    net = None
    
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 25), values_only=True):
        label = str(row[0] or '').strip().lower()
        
        if label == 'turnover' and len(row) > 1 and turnover is None:
            turnover = parse_val(row[1])  # Col 1 = 2021
        if 'net result' in label and len(row) > 1 and net is None:
            net = parse_val(row[1])
    
    return turnover, net


def extract_from_pdf(filepath):
    """Extract Turnover and Net result from a SAFE PDF using tables."""
    import fitz
    doc = fitz.open(filepath)
    
    turnover = None
    net = None
    
    for page in doc:
        tables = page.find_tables()
        for table in tables:
            data = table.extract()
            for row in data:
                if not row or len(row) < 2:
                    continue
                # First cell is label
                label = str(row[0] or '').strip().lower()
                
                if label == 'turnover' and turnover is None:
                    # Look for numbers in other cells
                    for cell in row[1:]:
                        v = parse_val(cell)
                        if v and v > 100000:
                            turnover = v
                            break
                
                if ('net result' in label or 'net profit' in label) and net is None:
                    for cell in row[1:]:
                        v = parse_val(cell)
                        if v and abs(v) > 1000:
                            net = v
                            break
    
    # Fallback: line-by-line search for the consolidated P&L table
    if turnover is None or net is None:
        for page in doc:
            text = page.get_text()
            lines = text.split('\n')
            for i, line in enumerate(lines):
                lower = line.strip().lower()
                if lower == 'turnover' and turnover is None:
                    # Check next lines for number
                    for j in range(i+1, min(len(lines), i+5)):
                        v = parse_val(lines[j].strip())
                        if v and v > 100000:
                            turnover = v
                            break
                if lower == 'net result' and net is None:
                    for j in range(i+1, min(len(lines), i+5)):
                        v = parse_val(lines[j].strip())
                        if v and abs(v) > 1000:
                            net = v
                            break
    
    return turnover, net


def main():
    PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"
    OUTPUT_PATH = "/financial-dashboard/scrape_results/SAFE.json"
    
    # Data store: (year, period) -> {'Turnover': float, 'Net Income': float, 'source': str}
    data = {}
    
    print("=== Parsing XLSX files ===")
    
    # --- FY 2021: from SAFE-2021-results-EN_excel.xlsx IFRS ---
    fname = 'SAFE-2021-results-EN_excel.xlsx'
    fpath = os.path.join(PDF_DIR, fname)
    if os.path.exists(fpath):
        t, n = extract_2021_ifrs(fpath)
        if t or n:
            data[(2021, 'FY')] = {'Turnover': t, 'Net Income': n, 'source': fname}
            print(f"  FY 2021: T={t}, N={n}  [{fname}]")
    
    # --- FY 2022: from SAFE-2022-results.xlsx (Consolidated column) ---
    fname = 'SAFE-2022-results.xlsx'
    fpath = os.path.join(PDF_DIR, fname)
    if os.path.exists(fpath):
        t, n = extract_2022_consolidated(fpath)
        if t or n:
            data[(2022, 'FY')] = {'Turnover': t, 'Net Income': n, 'source': fname}
            print(f"  FY 2022: T={t}, N={n}  [{fname}]")
    
    # --- Standard bilingual format files: col2=current, col3=prev ---
    standard_files = [
        ('SAFE-2023-Annual.xlsx', 2023, 'FY'),
        ('SAFE-Q1-2024.xlsx', 2024, 'Q1'),
        ('SAFE-H1-2024.xlsx', 2024, 'H1'),
        ('SAFE-Q3-2024.xlsx', 2024, 'T3'),
        ('SAFE-2024-Annual.xlsx', 2024, 'FY'),
        ('SAFE-Q1-2025.xlsx', 2025, 'Q1'),
        ('SAFE-H1-2025.xlsx', 2025, 'H1'),
        ('SAFE-T3-2025.xlsx', 2025, 'T3'),
    ]
    
    for fname, year, period in standard_files:
        fpath = os.path.join(PDF_DIR, fname)
        if not os.path.exists(fpath):
            print(f"  MISSING: {fname}")
            continue
        
        result = extract_from_consolidated_xlsx(fpath)
        if result is None:
            continue
        (t_curr, n_curr), (t_prev, n_prev) = result
        
        if t_curr or n_curr:
            data[(year, period)] = {'Turnover': t_curr, 'Net Income': n_curr, 'source': fname}
            print(f"  {period} {year}: T={t_curr}, N={n_curr}  [{fname}]")
        
        # Also store previous year data if not already present
        if t_prev or n_prev:
            # Determine what period the previous year column represents
            if period == 'Q1':
                prev_period = 'Q1'
            elif period == 'H1':
                prev_period = 'H1'
            elif period == 'T3':
                prev_period = 'T3'
            elif period == 'FY':
                prev_period = 'FY'
            else:
                prev_period = period
            
            prev_key = (year - 1, prev_period)
            if prev_key not in data:
                data[prev_key] = {'Turnover': t_prev, 'Net Income': n_prev, 
                                  'source': f'{fname} (cross-ref prev year)'}
                print(f"  Cross-ref {prev_period} {year-1}: T={t_prev}, N={n_prev}  [from {fname}]")
    
    print("\n=== Parsing PDFs ===")
    
    # --- Q1 2026 PDF ---
    fname = 'SAFE-Q1-2026.pdf'
    fpath = os.path.join(PDF_DIR, fname)
    if os.path.exists(fpath):
        t, n = extract_from_pdf(fpath)
        if t or n:
            data[(2026, 'Q1')] = {'Turnover': t, 'Net Income': n, 'source': fname}
            print(f"  Q1 2026: T={t}, N={n}  [{fname}]")
    
    # --- FY 2025 Annual PDF ---
    fname = 'SAFE-2025-Annual.pdf'
    fpath = os.path.join(PDF_DIR, fname)
    if os.path.exists(fpath):
        t, n = extract_from_pdf(fpath)
        if t or n:
            data[(2025, 'FY')] = {'Turnover': t, 'Net Income': n, 'source': fname}
            print(f"  FY 2025: T={t}, N={n}  [{fname}]")
    
    print(f"\n=== All extracted data ({len(data)} records) ===")
    for key in sorted(data.keys()):
        d = data[key]
        print(f"  {key}: T={d.get('Turnover')}, N={d.get('Net Income')}  [{d.get('source','')}]")
    
    # --- Derive quarters ---
    def gt(k): 
        d = data.get(k)
        return d['Turnover'] if d else None
    def gn(k): 
        d = data.get(k)
        return d['Net Income'] if d else None
    def gs(k):
        return data.get(k, {}).get('source', '')
    
    def derive(year, q):
        if q == 'Q1':
            return (gt((year, 'Q1')), gn((year, 'Q1')), (year, 'Q1'))
        elif q == 'Q2':
            s1t, s1n = gt((year, 'H1')), gn((year, 'H1'))
            q1t, q1n = gt((year, 'Q1')), gn((year, 'Q1'))
            t = s1t - q1t if s1t is not None and q1t is not None else None
            n = s1n - q1n if s1n is not None and q1n is not None else None
            return (t, n, (year, 'H1'))
        elif q == 'Q3':
            t3t, t3n = gt((year, 'T3')), gn((year, 'T3'))
            s1t, s1n = gt((year, 'H1')), gn((year, 'H1'))
            t = t3t - s1t if t3t is not None and s1t is not None else None
            n = t3n - s1n if t3n is not None and s1n is not None else None
            return (t, n, (year, 'T3'))
        elif q == 'Q4':
            fyt, fyn = gt((year, 'FY')), gn((year, 'FY'))
            t3t, t3n = gt((year, 'T3')), gn((year, 'T3'))
            t = fyt - t3t if fyt is not None and t3t is not None else None
            n = fyn - t3n if fyn is not None and t3n is not None else None
            return (t, n, (year, 'FY'))
        return (None, None, None)
    
    # URL mapping
    url_map = {
        'SAFE-2021-results-EN_excel.xlsx': '2023/10/SAFE-2021-results-EN_excel.xlsx',
        'SAFE-2022-results.xlsx': '2024/11/SAFE-2022-results.xlsx',
        'SAFE-2023-Annual.xlsx': '2024/11/SAFE-2023-Annual.xlsx',
        'SAFE-Q1-2024.xlsx': '2024/11/SAFE-Q1-2024.xlsx',
        'SAFE-H1-2024.xlsx': '2024/11/SAFE-H1-2024.xlsx',
        'SAFE-Q3-2024.xlsx': '2024/11/SAFE-Q3-2024.xlsx',
        'SAFE-2024-Annual.xlsx': '2025/06/SAFE-2024-Annual.xlsx',
        'SAFE-Q1-2025.xlsx': '2025/06/SAFE-Q1-2025.xlsx',
        'SAFE-H1-2025.xlsx': '2025/09/SAFE-H1-2025.xlsx',
        'SAFE-T3-2025.xlsx': '2025/12/SAFE-T3-2025.xlsx',
        'SAFE-Q1-2026.pdf': '2026/05/SAFE_20260525143048_EN-SAFE-Q1-2026-Report.pdf',
        'SAFE-2025-Annual.pdf': '2026/03/SAFE_20260324182848_SAFE-EN-2025-Annual-Report.pdf',
    }
    
    def make_url(src):
        if not src:
            return ''
        # Handle cross-ref notation
        fname = src.split(' (cross-ref')[0] if ' (cross-ref' in src else src
        path = url_map.get(fname)
        if path:
            return f'https://safetech.ro/wp-content/uploads/{path}'
        return f'https://safetech.ro/wp-content/uploads/{fname}'
    
    # Build quarterly
    q_dates = {'Q1': '-03-31', 'Q2': '-06-30', 'Q3': '-09-30', 'Q4': '-12-31'}
    quarters_spec = [
        (2023, 'Q1'), (2023, 'Q2'), (2023, 'Q3'), (2023, 'Q4'),
        (2024, 'Q1'), (2024, 'Q2'), (2024, 'Q3'), (2024, 'Q4'),
        (2025, 'Q1'), (2025, 'Q2'), (2025, 'Q3'), (2025, 'Q4'),
        (2026, 'Q1'),
    ]
    
    quarterly = []
    print("\n=== Derived Quarters ===")
    for year, q in quarters_spec:
        t, n, src_key = derive(year, q)
        if t is None and n is None:
            print(f"  WARN: No data for Q{q} {year}")
            continue
        
        entry = {'date': f'{year}{q_dates[q]}', 'items': {}}
        if t is not None: entry['items']['Total Revenue'] = round(t)
        if n is not None: entry['items']['Net Income'] = round(n)
        
        url = make_url(gs(src_key))
        if url: entry['source_url'] = url
        
        quarterly.append(entry)
        print(f"  Q{q} {year}: Rev={round(t) if t else 'N/A'}, NI={round(n) if n else 'N/A'}")
    
    # Build annual
    annual = []
    print("\n=== Annual ===")
    for year in [2021, 2022, 2023, 2024, 2025]:
        t, n = gt((year, 'FY')), gn((year, 'FY'))
        entry = {'date': f'{year}-12-31', 'items': {}}
        if t is not None: entry['items']['Total Revenue'] = round(t)
        if n is not None: entry['items']['Net Income'] = round(n)
        url = make_url(gs((year, 'FY')))
        if url: entry['source_url'] = url
        annual.append(entry)
        print(f"  FY {year}: Rev={round(t) if t else 'N/A'}, NI={round(n) if n else 'N/A'}")
    
    # EPS from latest annual
    eps = None
    for a in reversed(annual):
        ni = a['items'].get('Net Income')
        if ni:
            eps = round(ni / 68082700, 4)
            break
    
    # Validation: sum Q1+Q2+Q3+Q4 == FY for each year
    print("\n=== Validation ===")
    for year in [2023, 2024, 2025]:
        fy_t = gt((year, 'FY'))
        fy_n = gn((year, 'FY'))
        q_sum_t = 0
        q_sum_n = 0
        for q in ['Q1', 'Q2', 'Q3', 'Q4']:
            qt, qn, _ = derive(year, q)
            if qt is not None: q_sum_t += qt
            if qn is not None: q_sum_n += qn
        if fy_t is not None:
            diff_t = abs(round(fy_t) - round(q_sum_t))
            status = "OK" if diff_t <= 1 else "MISMATCH"
            print(f"  {year} Turnover: FY={round(fy_t)}, Sum Qs={round(q_sum_t)}, Diff={diff_t} [{status}]")
        if fy_n is not None:
            diff_n = abs(round(fy_n) - round(q_sum_n))
            status = "OK" if diff_n <= 1 else "MISMATCH"
            print(f"  {year} Net Income: FY={round(fy_n)}, Sum Qs={round(q_sum_n)}, Diff={diff_n} [{status}]")
    
    # Build output
    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    output = {
        'symbol': 'SAFE',
        'nume': 'Safetech Innovations',
        'scraped_at': now,
        'shares_outstanding': 68082700,
        'metrics': {
            'trailingPE': None,
            'eps': eps
        },
        'quarterly': quarterly,
        'annual': annual,
        'bvc': {},
        'dividends': []
    }
    
    # Write JSON
    json_str = json.dumps(output, indent=2, ensure_ascii=False)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        f.write(json_str)
    print(f"\n=== Wrote {OUTPUT_PATH} ===")
    print(f"File size: {len(json_str)} chars")
    
    # Quick sanity check
    with open(OUTPUT_PATH) as f:
        check = json.load(f)
    assert check['symbol'] == 'SAFE'
    assert len(check['quarterly']) == 13
    assert len(check['annual']) == 5
    print(f"JSON validated: {len(check['quarterly'])} quarters, {len(check['annual'])} annual entries")
    
    # Check for NaN
    def check_nan(obj, path=""):
        if isinstance(obj, float) and obj != obj:
            print(f"  NaN at {path}")
            return True
        if isinstance(obj, dict):
            for k, v in obj.items():
                if check_nan(v, f"{path}.{k}"):
                    return True
        if isinstance(obj, list):
            for i, v in enumerate(obj):
                if check_nan(v, f"{path}[{i}]"):
                    return True
        return False
    
    has_nan = check_nan(check)
    if has_nan:
        print("  WARNING: NaN values found!")
    else:
        print("  No NaN values - clean!")
    
    return output


if __name__ == '__main__':
    main()
