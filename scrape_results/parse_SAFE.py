#!/usr/bin/env python3
"""Parse SAFE financial reports - v3 with fixed column selection and cross-extract."""

import fitz
import openpyxl
import json
import re
import os
from datetime import datetime, timezone

PDF_DIR = "/financial-dashboard/scrape_results/SAFE_pdfs"
OUTPUT_PATH = "/financial-dashboard/scrape_results/SAFE.json"

def parse_number(val):
    """Parse number from cell value, handling commas and Romanian formatting."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        if isinstance(val, float) and val != val:  # NaN check
            return None
        return float(val)
    if isinstance(val, str):
        val = val.strip()
        # Remove parentheses (accounting negative)
        is_neg = False
        if val.startswith('(') and val.endswith(')'):
            val = val[1:-1]
            is_neg = True
        if val.endswith('-'):
            val = '-' + val[:-1]
        if val.startswith('-'):
            is_neg = True
            val = val[1:]
        val = val.replace(' ', '')
        if val in ('', '-', 'None'):
            return None
        # Remove commas
        val_clean = val.replace(',', '')
        # Handle Romanian period-as-thousands: "267.519" meaning 267519
        if '.' in val_clean:
            parts = val_clean.split('.')
            if len(parts) == 2 and len(parts[1]) == 3 and parts[1].isdigit() and parts[0].isdigit():
                with_decimal = float(val_clean)
                without_period = float(parts[0] + parts[1])
                # If decimal form is absurdly small for financial data
                if with_decimal < 1000 and without_period > 1000:
                    val_clean = parts[0] + parts[1]
        try:
            result = float(val_clean)
        except ValueError:
            return None
        return -result if is_neg else result
    return None


def find_pnl_sheet(wb):
    """Find best P&L sheet - prefer Consolidated IFRS."""
    priorities = ['Consolidated P&L', 'SAFE P&L conso', 'Consolidated',
                  'Individual P&L', 'SAFE P&L indiv', 'SAFE P&L 2021 (IFRS)',
                  'SAFE P&L 2020 (IFRS)', 'SAFE P&L 2021 (RAS)', 'SAFE P&L 2020 (RAS)',
                  'H1 2022 P&L']
    for p in priorities:
        for sn in wb.sheetnames:
            if p.lower() in sn.lower():
                return wb[sn]
    # Fallback
    for sn in wb.sheetnames:
        if 'P&L' in sn or 'profit' in sn.lower():
            return wb[sn]
    return None


def detect_current_col(ws, target_year):
    """Determine which column (0-indexed) holds current period data."""
    # Check first few rows for header with year
    for row_idx in range(min(5, ws.max_row)):
        for col_idx in range(min(10, ws.max_column)):
            cell = ws.cell(row=row_idx+1, column=col_idx+1)
            val = str(cell.value or '')
            if str(target_year) in val:
                return col_idx
    
    # Check data rows: the column with values that best match target_year patterns
    # For most files: col 2 (0-indexed) is current period
    # But for 2022-results: col 4 (CONSOLIDATED)
    # For H1_2022: col 3 (2022-06-30)
    
    # Default: col 2
    return 2


def extract_xlsx(filepath, fname, target_year):
    """Extract Turnover and Net Income from one XLSX."""
    try:
        wb = openpyxl.load_workbook(filepath, data_only=True)
    except Exception as e:
        print(f"  ERROR: {fname}: {e}")
        return None
    
    ws = find_pnl_sheet(wb)
    if ws is None:
        print(f"  No P&L sheet: {fname}")
        return None
    
    # Determine current column
    current_col = detect_current_col(ws, target_year)
    
    # Also check for "CONSOLIDATED" in header (2022-results layout)
    has_consolidated = False
    cons_col = None
    for col_idx in range(min(10, ws.max_column)):
        cell = ws.cell(row=1, column=col_idx+1)
        if cell.value and 'consolidated' in str(cell.value).lower():
            has_consolidated = True
            cons_col = col_idx
        # Also check row 2 for consolidated layout
        cell2 = ws.cell(row=2, column=col_idx+1)
        if cell2.value and 'consolidated' in str(cell2.value).lower():
            has_consolidated = True
            cons_col = col_idx
    
    if has_consolidated and cons_col is not None:
        current_col = cons_col
    
    turnover = None
    net_income = None
    
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 50), values_only=True):
        label_ro = str(row[0] or '').strip().lower()
        label_en = str(row[1] or '').strip().lower() if len(row) > 1 else ''
        
        # Turnover detection
        is_turnover = ('cifra de afaceri' in label_ro or 
                       (label_en == 'turnover' and 'total' not in label_ro))
        
        if is_turnover and turnover is None:
            val = parse_number(row[current_col]) if len(row) > current_col else None
            if val is not None:
                turnover = val
        
        # Net result
        is_net = ('rezultat net' in label_ro or 'net result' in label_en or
                  'profit net' in label_ro or 'net profit' in label_en or
                  'the overall result' in label_en)
        
        if is_net and net_income is None:
            val = parse_number(row[current_col]) if len(row) > current_col else None
            if val is not None:
                net_income = val
    
    if turnover is not None or net_income is not None:
        print(f"  XLSX {fname}: col={current_col} T={turnover} N={net_income}")
        return {'Turnover': turnover, 'Net Income': net_income}
    
    return None


def parse_pdf(filepath, fname):
    """Parse PDF for Turnover and Net Income."""
    try:
        doc = fitz.open(filepath)
    except Exception as e:
        print(f"  ERROR: {fname}: {e}")
        return None
    
    full_text = ""
    for page in doc:
        full_text += page.get_text() + "\n"
    
    # Try table extraction
    turnover = None
    net_income = None
    
    for page in doc:
        tables = page.find_tables()
        for table in tables:
            data = table.extract()
            for row in data:
                row_text = ' '.join([str(c) for c in row if c]).lower()
                cells = [c for c in row if c]
                
                if not turnover and ('turnover' in row_text or 'cifra de afaceri' in row_text):
                    for cell in cells:
                        val = parse_number(cell)
                        if val and 100000 < val < 100000000:
                            turnover = val
                            break
                
                if not net_income and ('net result' in row_text or 'rezultat net' in row_text or 
                                        'net profit' in row_text):
                    for cell in cells:
                        val = parse_number(cell)
                        if val and 1000 < abs(val) < 50000000:
                            net_income = val
                            break
    
    # Fallback: line-by-line
    if turnover is None or net_income is None:
        lines = full_text.split('\n')
        for i, line in enumerate(lines):
            lower = line.strip().lower()
            
            if turnover is None and 'turnover' in lower and 'total' not in lower:
                for offset in range(3):
                    idx = i + offset
                    if idx < len(lines):
                        nums = re.findall(r'[\d,]+\.?\d{0,3}', lines[idx])
                        for n in nums:
                            val = parse_number(n)
                            if val and 100000 < val < 100000000:
                                turnover = val
                                break
                    if turnover:
                        break
            
            if net_income is None:
                if 'net result' in lower or 'rezultat net' in lower:
                    for offset in range(3):
                        idx = i + offset
                        if idx < len(lines):
                            nums = re.findall(r'[\d,]+\.?\d{0,3}', lines[idx])
                            for n in nums:
                                val = parse_number(n)
                                if val and 1000 < abs(val) < 50000000:
                                    net_income = val
                                    break
                        if net_income:
                            break
    
    if turnover is not None or net_income is not None:
        print(f"  PDF {fname}: T={turnover} N={net_income}")
        return {'Turnover': turnover, 'Net Income': net_income}
    
    return None


def classify(fname):
    """Classify file -> (year, period) or None."""
    n = fname.lower()
    
    # Q1
    if 'q1-2026' in n: return (2026, 'Q1')
    if 'q1-2025' in n: return (2025, 'Q1')
    if 'q1-2024' in n: return (2024, 'Q1')
    if 'q1-2023' in n: return (2023, 'Q1')
    if 'q1-2022' in n: return (2022, 'Q1')
    
    # H1
    if 'h1-2025' in n: return (2025, 'H1')
    if 'h1-2024' in n: return (2024, 'H1')
    if 'h1-2023' in n: return (2023, 'H1')
    if 'h1-2022' in n or ('h1_2022' in n and '.xlsx' in n): return (2022, 'H1')
    if 'h1-2021' in n: return (2021, 'H1')
    
    # T3/Q3
    if 't3-2025' in n or 'q3-2025' in n: return (2025, 'T3')
    if 'q3-2024' in n or ('q3-2023-13-11-2024' in n): return (2024, 'T3')
    if 'q3-2023' in n and 'annual' not in n and '2024' not in n: return (2023, 'T3')
    if 't3-2022' in n: return (2022, 'T3')
    if 'q3-2021' in n: return (2021, 'T3')
    
    # Annual
    if '2025-annual' in n or 'en-2025-annual' in n: return (2025, 'FY')
    if '2024-annual' in n: return (2024, 'FY')
    if '2023-annual' in n: return (2023, 'FY')
    if '2022-annual' in n or ('2022-results' in n and '.xlsx' in n): return (2022, 'FY')
    if '2021-annual' in n or ('2021-results' in n and '.xlsx' in n): return (2021, 'FY')
    if '2020-annual' in n or ('2020-results' in n and '.xlsx' in n): return (2020, 'FY')
    
    # Preliminary (FY fallback)
    if 'preliminary-report-24-02-2026' in n: return (2025, 'FY')
    if 'preliminary-2024' in n: return (2024, 'FY')
    if 'preliminary-results-2023' in n: return (2023, 'FY')
    if 'preliminary-results-2022' in n: return (2022, 'FY')
    if '2021-preliminary' in n: return (2021, 'FY')
    
    # Direct XLSX matches
    if '2024-annual.xlsx' in n: return (2024, 'FY')
    if '2023-annual.xlsx' in n: return (2023, 'FY')
    
    return None


def main():
    all_files = sorted(f for f in os.listdir(PDF_DIR) if f.endswith(('.pdf', '.xlsx')))
    
    # Parse all files
    all_data = {}
    
    for fname in all_files:
        c = classify(fname)
        if c is None:
            continue
        
        year, period = c
        key = (year, period)
        if key in all_data:
            continue
        
        filepath = os.path.join(PDF_DIR, fname)
        
        if fname.endswith('.xlsx'):
            data = extract_xlsx(filepath, fname, year)
        else:
            data = parse_pdf(filepath, fname)
        
        if data:
            data['source'] = fname
            all_data[key] = data
    
    # Cross-extract from comparison columns in XLSX files
    # These files have PREVIOUS year data in specific columns
    cross_defs = [
        # (filename, sheet_pattern, prev_col_idx, target_year, target_period)
        ('SAFE-Q1-2024.xlsx', 'Consolidated P&L', 3, 2023, 'Q1'),    # col 3 = 2023 Q1
        ('SAFE-H1-2024.xlsx', 'Consolidated P&L', 3, 2023, 'H1'),    # col 3 = 2023 H1
        ('SAFE-Q3-2024.xlsx', 'Consolidated P&L', 3, 2023, 'T3'),   # col 3 = 2023 T3
        ('SAFE-2024-Annual.xlsx', 'Consolidated P&L', 3, 2023, 'FY'), # col 3 = 2023 FY
        ('SAFE-2023-Annual.xlsx', 'Consolidated P&L', 3, 2022, 'FY'), # col 3 = 2022 FY
    ]
    
    for fname, sheet_pat, col_idx, tgt_year, tgt_period in cross_defs:
        key = (tgt_year, tgt_period)
        if key in all_data:
            continue
        
        filepath = os.path.join(PDF_DIR, fname)
        if not os.path.exists(filepath):
            continue
        
        try:
            wb = openpyxl.load_workbook(filepath, data_only=True)
            ws = None
            for sn in wb.sheetnames:
                if sheet_pat.lower() in sn.lower():
                    ws = wb[sn]
                    break
            if ws is None:
                continue
            
            turnover = None
            net_income = None
            
            for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 50), values_only=True):
                label_ro = str(row[0] or '').strip().lower()
                label_en = str(row[1] or '').strip().lower() if len(row) > 1 else ''
                
                if ('cifra de afaceri' in label_ro or label_en == 'turnover') and len(row) > col_idx:
                    if turnover is None:
                        turnover = parse_number(row[col_idx])
                
                if ('rezultat net' in label_ro or 'net result' in label_en or
                    'profit net' in label_ro or 'net profit' in label_en) and len(row) > col_idx:
                    if net_income is None:
                        net_income = parse_number(row[col_idx])
            
            if turnover is not None or net_income is not None:
                print(f"Cross-extract {fname} col{col_idx} -> Y{tgt_year} {tgt_period}: T={turnover} N={net_income}")
                all_data[key] = {'Turnover': turnover, 'Net Income': net_income,
                                 'source': f'{fname} (cross-ref col {col_idx})'}
        except Exception as e:
            print(f"  Cross-extract error {fname}: {e}")
    
    print(f"\n=== All Data ({len(all_data)} records) ===")
    for key in sorted(all_data.keys()):
        d = all_data[key]
        print(f"  {key}: T={d.get('Turnover')}, N={d.get('Net Income')}  [{d.get('source','')}]")
    
    # --- Derive quarters ---
    def gt(k): 
        d = all_data.get(k)
        return d['Turnover'] if d else None
    def gn(k): 
        d = all_data.get(k)
        return d['Net Income'] if d else None
    def gs(k):
        return all_data.get(k, {}).get('source', '')
    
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
        'SAFE_20260525143048_EN-SAFE-Q1-2026-Report.pdf': '2026/05/SAFE_20260525143048_EN-SAFE-Q1-2026-Report.pdf',
        'SAFE_20260324182848_SAFE-EN-2025-Annual-Report.pdf': '2026/03/SAFE_20260324182848_SAFE-EN-2025-Annual-Report.pdf',
        'SAFE_20260223153557_EN-SAFE-Preliminary-Report-24-02-2026.pdf': '2026/02/SAFE_20260223153557_EN-SAFE-Preliminary-Report-24-02-2026.pdf',
        'SAFE_20251107151342_EN-SAFE-Q3-2025-10-11-2025.pdf': '2025/11/SAFE_20251107151342_EN-SAFE-Q3-2025-10-11-2025.pdf',
        'SAFE_20250901143916_EN-SAFE-H1-2025.pdf': '2025/09/SAFE_20250901143916_EN-SAFE-H1-2025.pdf',
        'SAFE_20250512213439_EN-SAFE-Q1-2025.pdf': '2025/05/SAFE_20250512213439_EN-SAFE-Q1-2025.pdf',
        'SAFE_20250425105301_EN-SAFE-2024-Annual-Report.pdf': '2025/04/SAFE_20250425105301_EN-SAFE-2024-Annual-Report.pdf',
        'SAFE_20250221151315_EN-SAFE-Preliminary-2024-Final.pdf': '2025/02/SAFE_20250221151315_EN-SAFE-Preliminary-2024-Final.pdf',
        'SAFE_20241112104220_EN-SAFE-Q3-2023-13-11-2024.pdf': '2024/11/SAFE_20241112104220_EN-SAFE-Q3-2023-13-11-2024.pdf',
        'EN-SAFE-H1-2024.pdf': '2024/09/EN-SAFE-H1-2024.pdf',
        'SAFE_20240510182928_EN-SAFE-Q1-2024.pdf': '2024/05/SAFE_20240510182928_EN-SAFE-Q1-2024.pdf',
        'SAFE_20240418185858_EN-SAFE-Annual-Report-2023.pdf': '2024/04/SAFE_20240418185858_EN-SAFE-Annual-Report-2023.pdf',
        'SAFE_20240226172656_EN-SAFE-Preliminary-results-2023-27022024.pdf': '2024/02/SAFE_20240226172656_EN-SAFE-Preliminary-results-2023-27022024.pdf',
        'SAFE_20231106183849_EN-SAFE-Q3-2023-07-11-2023.pdf': '2023/11/SAFE_20231106183849_EN-SAFE-Q3-2023-07-11-2023.pdf',
        'SAFE_20230821221610_SAFE-H1-2023-EN.pdf': '2023/08/SAFE_20230821221610_SAFE-H1-2023-EN.pdf',
        'Q1-2023-Report-SAFE-.pdf': '2023/08/Q1-2023-Report-SAFE-.pdf',
        'SAFE_20230424211026_EN-SAFE-Annual-Report-2022-250423-VF.pdf': '2023/08/SAFE_20230424211026_EN-SAFE-Annual-Report-2022-250423-VF.pdf',
        'EN-SAFE-T3-2022.pdf': '2023/08/EN-SAFE-T3-2022.pdf',
        'SAFE_20220902144057_EN-SAFE-H1-2022.pdf': '2023/08/SAFE_20220902144057_EN-SAFE-H1-2022.pdf',
        'EN-SAFE-Q1-2022.pdf': '2023/08/EN-SAFE-Q1-2022.pdf',
        'SAFE_20220418194639_EN-SAFE-Annual-Report-2021.pdf': '2023/08/SAFE_20220418194639_EN-SAFE-Annual-Report-2021.pdf',
        'SAFE_20211107140550_EN-SAFE-Q3-2021.pdf': '2023/08/SAFE_20211107140550_EN-SAFE-Q3-2021.pdf',
        'EN-SAFE-H1-2021.pdf': '2023/08/EN-SAFE-H1-2021.pdf',
        'EN-SAFE-Raport-Annual-2020.pdf': '2023/08/EN-SAFE-Raport-Annual-2020.pdf',
        'SAFE-T3-2025.xlsx': '2025/12/SAFE-T3-2025.xlsx',
        'SAFE-H1-2025.xlsx': '2025/09/SAFE-H1-2025.xlsx',
        'SAFE-Q1-2025.xlsx': '2025/06/SAFE-Q1-2025.xlsx',
        'SAFE-2024-Annual.xlsx': '2025/06/SAFE-2024-Annual.xlsx',
        'SAFE-Q3-2024.xlsx': '2024/11/SAFE-Q3-2024.xlsx',
        'SAFE-H1-2024.xlsx': '2024/11/SAFE-H1-2024.xlsx',
        'SAFE-Q1-2024.xlsx': '2024/11/SAFE-Q1-2024.xlsx',
        'SAFE-2023-Annual.xlsx': '2024/11/SAFE-2023-Annual.xlsx',
        'SAFE-2022-results-EN_excel.xlsx': '2023/10/SAFE-2022-results-EN_excel.xlsx',
        'SAFE-2021-results-EN_excel.xlsx': '2023/10/SAFE-2021-results-EN_excel.xlsx',
        'SAFE-2020-results-EN_excel.xlsx': '2023/10/SAFE-2020-results-EN_excel.xlsx',
        'H1_2022_results_excel_EN.xlsx': '2023/08/H1_2022_results_excel_EN.xlsx',
    }
    
    def make_url(src):
        if not src:
            return ''
        fname = src.split(' (cross-ref')[0] if ' (cross-ref' in src else src
        path = url_map.get(fname)
        if path:
            return f'https://safetech.ro/wp-content/uploads/{path}'
        return f'https://safetech.ro/wp-content/uploads/{fname}'
    
    # Build quarterly
    q_dates = {'Q1': '-03-31', 'Q2': '-06-30', 'Q3': '-09-30', 'Q4': '-12-31'}
    quarters_spec = [
        (2023, 'Q3'), (2023, 'Q4'),
        (2024, 'Q1'), (2024, 'Q2'), (2024, 'Q3'), (2024, 'Q4'),
        (2025, 'Q1'), (2025, 'Q2'), (2025, 'Q3'), (2025, 'Q4'),
        (2026, 'Q1')
    ]
    
    quarterly = []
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
    
    # Build output
    output = {
        'symbol': 'SAFE',
        'nume': 'Safetech Innovations',
        'scraped_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'shares_outstanding': 68082700,
        'metrics': {'trailingPE': None, 'eps': eps},
        'quarterly': quarterly,
        'annual': annual
    }
    
    json_str = json.dumps(output, indent=2, ensure_ascii=False)
    json_str = re.sub(r':\s*NaN\b', ': null', json_str)
    
    with open(OUTPUT_PATH, 'w') as f:
        f.write(json_str)
    
    print(f"\n=== Output: {OUTPUT_PATH} ===")
    print(f"Quarterly: {len(quarterly)}, Annual: {len(annual)}, EPS: {eps}")
    
    # Cross-check
    prior_q = {
        ('2023-06-30', 'Total Revenue'): 7503145, ('2023-06-30', 'Net Income'): 1219680,
        ('2023-09-30', 'Total Revenue'): 6582067, ('2023-09-30', 'Net Income'): -42252,
        ('2023-12-31', 'Total Revenue'): 11030695, ('2023-12-31', 'Net Income'): 2385628,
        ('2024-03-31', 'Total Revenue'): 11937871, ('2024-03-31', 'Net Income'): 1362587,
        ('2024-06-30', 'Total Revenue'): 11290801, ('2024-06-30', 'Net Income'): 2888086,
        ('2024-09-30', 'Total Revenue'): 7509882, ('2024-09-30', 'Net Income'): 2709337,
        ('2024-12-31', 'Total Revenue'): 12138830, ('2024-12-31', 'Net Income'): 4113087,
        ('2025-03-31', 'Total Revenue'): 9384270, ('2025-03-31', 'Net Income'): 2512835,
        ('2025-06-30', 'Total Revenue'): 9829343, ('2025-06-30', 'Net Income'): 3038615,
        ('2025-09-30', 'Total Revenue'): 7631375, ('2025-09-30', 'Net Income'): 2766802,
        ('2025-12-31', 'Total Revenue'): 8705974, ('2025-12-31', 'Net Income'): 2931761,
        ('2026-03-31', 'Total Revenue'): 12143909, ('2026-03-31', 'Net Income'): 3605471,
    }
    prior_a = {
        ('2021-12-31', 'Total Revenue'): 22979966, ('2021-12-31', 'Net Income'): 6031236,
        ('2022-12-31', 'Total Revenue'): 31763519, ('2022-12-31', 'Net Income'): 6029156,
        ('2023-12-31', 'Total Revenue'): 31126916, ('2023-12-31', 'Net Income'): 3830575,
        ('2024-12-31', 'Total Revenue'): 42877384, ('2024-12-31', 'Net Income'): 11073097,
        ('2025-12-31', 'Total Revenue'): 35550962, ('2025-12-31', 'Net Income'): 11250013,
    }
    
    print("\n=== Cross-check ===")
    any_diff = False
    for e in quarterly:
        d = e['date']
        for item, val in e['items'].items():
            p = prior_q.get((d, item))
            if p is not None and val != p:
                print(f"  DIFF {d} {item}: got={val} prior={p} (Δ={val-p})")
                any_diff = True
    for e in annual:
        d = e['date']
        for item, val in e['items'].items():
            p = prior_a.get((d, item))
            if p is not None and val != p:
                print(f"  DIFF {d} {item}: got={val} prior={p} (Δ={val-p})")
                any_diff = True
    if not any_diff:
        print("  All match prior data!")


if __name__ == '__main__':
    main()
