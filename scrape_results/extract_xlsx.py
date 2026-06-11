#!/usr/bin/env python3
"""Extract SAFE financial data from XLSX files."""
import openpyxl
import json
import re
from datetime import datetime, date

BASE = "/financial-dashboard/scrape_results/safe_pdfs"

def parse_val(val):
    if val is None:
        return None
    if isinstance(val, (int, float)):
        if isinstance(val, float) and val != val:
            return None
        result = float(val)
        if 0 < result < 10000 and result != int(result):
            candidate = round(result * 1000)
            if candidate > 10000:
                return float(candidate)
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

def extract_bilingual(filepath):
    """Extract from bilingual format (2023+ consolidated P&L)."""
    wb = openpyxl.load_workbook(filepath, data_only=True)
    ws = wb["Consolidated P&L"]
    
    # Determine period from header
    c3_val = ws.cell(row=2, column=3).value
    c4_val = ws.cell(row=2, column=4).value
    
    revenue = None
    net_income = None
    prev_revenue = None
    prev_net_income = None
    
    for r in range(1, ws.max_row + 1):
        ro_label = str(ws.cell(row=r, column=1).value or '').lower().strip()
        en_label = str(ws.cell(row=r, column=2).value or '').lower().strip()
        
        if 'cifra de afaceri' in ro_label or 'turnover' in en_label:
            revenue = parse_val(ws.cell(row=r, column=3).value)
            prev_revenue = parse_val(ws.cell(row=r, column=4).value)
            print(f"  Revenue row {r}: current={revenue}, prev={prev_revenue}")
        
        # Net income rows
        if any(kw in ro_label for kw in ['rezultat net', 'profit net']) and \
           any(kw in en_label for kw in ['net result', 'net profit']):
            # Skip operating result / gross result
            if 'operational' not in ro_label and 'brut' not in ro_label and \
               'gross' not in en_label and 'operating' not in en_label:
                net_income = parse_val(ws.cell(row=r, column=3).value)
                prev_net_income = parse_val(ws.cell(row=r, column=4).value)
                print(f"  Net Income row {r}: current={net_income}, prev={prev_net_income}")
    
    return {
        'revenue': revenue,
        'net_income': net_income,
        'prev_revenue': prev_revenue,
        'prev_net_income': prev_net_income,
        'c3': c3_val,
        'c4': c4_val,
    }

def extract_2022_conso(filepath):
    """Extract from SAFE P&L conso 2022 (IFRS) sheet."""
    wb = openpyxl.load_workbook(filepath, data_only=True)
    ws = wb["SAFE P&L conso 2022 (IFRS)"]
    
    revenue = None
    net_income = None
    
    for r in range(1, ws.max_row + 1):
        label = str(ws.cell(row=r, column=1).value or '').lower().strip()
        if 'turnover' in label:
            revenue = parse_val(ws.cell(row=r, column=4).value)  # Col 4 = CONSOLIDATED
            print(f"  Revenue row {r} (col 4): {revenue}")
        if 'net result' in label or 'overall result' in label:
            ni = parse_val(ws.cell(row=r, column=4).value)
            if ni is not None and net_income is None:
                net_income = ni
                print(f"  Net Income row {r} (col 4): {net_income}")
    
    return {'revenue': revenue, 'net_income': net_income, 'c3': '2022', 'c4': '2021'}

def extract_h1_2022(filepath):
    """Extract from H1 2022 P&L sheet (columns: 2021-H1 | 2022-H1)."""
    wb = openpyxl.load_workbook(filepath, data_only=True)
    ws = wb["H1 2022 P&L"]
    
    revenue = None
    net_income = None
    
    for r in range(1, ws.max_row + 1):
        label = str(ws.cell(row=r, column=1).value or '').lower().strip()
        if 'turnover' in label:
            revenue = parse_val(ws.cell(row=r, column=3).value)  # Col 3 = 2022-H1
            print(f"  Revenue row {r} (col 3): {revenue}")
        if 'net result' in label:
            net_income = parse_val(ws.cell(row=r, column=3).value)
            print(f"  Net Income row {r} (col 3): {net_income}")
    
    return {'revenue': revenue, 'net_income': net_income, 'c3': '2022-06-30', 'c4': '2021-06-30'}

def extract_ifrs_old(filepath, sheet_name, current_col=2):
    """Extract from old IFRS P&L sheets (2021, 2020)."""
    wb = openpyxl.load_workbook(filepath, data_only=True)
    ws = wb[sheet_name]
    
    revenue = None
    net_income = None
    
    for r in range(1, ws.max_row + 1):
        label = str(ws.cell(row=r, column=1).value or '').lower().strip()
        if 'turnover' in label:
            revenue = parse_val(ws.cell(row=r, column=current_col).value)
            print(f"  Revenue row {r} (col {current_col}): {revenue}")
        if 'net result' in label or 'overall result' in label:
            ni = parse_val(ws.cell(row=r, column=current_col).value)
            if ni is not None and net_income is None:
                net_income = ni
                print(f"  Net Income row {r} (col {current_col}): {net_income}")
    
    return {'revenue': revenue, 'net_income': net_income}


# Extract all
results = {}

# Bilingual format (2023+)
bilingual_files = [
    ("SAFE-T3-2025.xlsx", "T3-2025", "T3_2025"),
    ("SAFE-H1-2025.xlsx", "S1-2025", "H1_2025"),
    ("SAFE-Q1-2025.xlsx", "Q1-2025", "Q1_2025"),
    ("SAFE-2024-Annual.xlsx", "FY-2024", "FY_2024"),
    ("SAFE-Q3-2024.xlsx", "T3-2024", "Q3_2024"),
    ("SAFE-H1-2024.xlsx", "S1-2024", "H1_2024"),
    ("SAFE-Q1-2024.xlsx", "Q1-2024", "Q1_2024"),
    ("SAFE-2023-Annual.xlsx", "FY-2023", "FY_2023"),
]

for fname, period_tag, key in bilingual_files:
    print(f"\n=== {fname} ===")
    data = extract_bilingual(f"{BASE}/{fname}")
    data['period_tag'] = period_tag
    results[key] = data

# 2022 CONSO
print(f"\n=== SAFE-2022-results-EN_excel.xlsx ===")
results['FY_2022'] = extract_2022_conso(f"{BASE}/SAFE-2022-results-EN_excel.xlsx")
results['FY_2022']['period_tag'] = 'FY-2022'

# H1 2022
print(f"\n=== H1_2022_results_excel_EN.xlsx ===")
results['H1_2022'] = extract_h1_2022(f"{BASE}/H1_2022_results_excel_EN.xlsx")
results['H1_2022']['period_tag'] = 'S1-2022'

# 2021 IFRS
print(f"\n=== SAFE-2021-results-EN_excel.xlsx (IFRS) ===")
results['FY_2021'] = extract_ifrs_old(f"{BASE}/SAFE-2021-results-EN_excel.xlsx", "SAFE P&L 2021 (IFRS)")
results['FY_2021']['period_tag'] = 'FY-2021'

# 2020 IFRS
print(f"\n=== SAFE-2020-results-EN_excel.xlsx (IFRS) ===")
results['FY_2020'] = extract_ifrs_old(f"{BASE}/SAFE-2020-results-EN_excel.xlsx", "SAFE P&L 2020 (IFRS)")
results['FY_2020']['period_tag'] = 'FY-2020'

# Also extract Q1 2023 from SAFE-Q1-2024.xlsx C4 (prev year column)
print(f"\n=== Q1 2023 from SAFE-Q1-2024 C4 ===")
data_q1_2024 = results['Q1_2024']
q1_2023_rev = data_q1_2024['prev_revenue']
q1_2023_ni = data_q1_2024['prev_net_income']
print(f"  Q1 2023 Revenue={q1_2023_rev}, Net Income={q1_2023_ni}")

# Also extract H1 2023 from SAFE-H1-2024.xlsx C4
print(f"\n=== H1 2023 from SAFE-H1-2024 C4 ===")
data_h1_2024 = results['H1_2024']
h1_2023_rev = data_h1_2024['prev_revenue']
h1_2023_ni = data_h1_2024['prev_net_income']
print(f"  H1 2023 Revenue={h1_2023_rev}, Net Income={h1_2023_ni}")

# T3 2023 from SAFE-Q3-2024.xlsx C4
print(f"\n=== T3 2023 from SAFE-Q3-2024 C4 ===")
data_q3_2024 = results['Q3_2024']
t3_2023_rev = data_q3_2024['prev_revenue']
t3_2023_ni = data_q3_2024['prev_net_income']
print(f"  T3 2023 Revenue={t3_2023_rev}, Net Income={t3_2023_ni}")

print(f"\n=== Full results ===")
print(json.dumps(results, indent=2, default=str))
