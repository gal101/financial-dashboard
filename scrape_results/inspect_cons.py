import openpyxl

def inspect_consolidated(fname):
    wb = openpyxl.load_workbook(f"/financial-dashboard/scrape_results/SAFE_pdfs/{fname}", data_only=True)
    
    pnl = None
    for sn in wb.sheetnames:
        if 'conso' in sn.lower() and ('P&L' in sn or 'profit' in sn.lower()):
            pnl = wb[sn]
            break
    
    if pnl is None:
        print(f"  NO CONSOLIDATED P&L in {fname}")
        return
    
    print(f"\n=== {fname} [Consolidated P&L] ===")
    
    for row in pnl.iter_rows(min_row=1, max_row=min(60, pnl.max_row), values_only=True):
        r0 = str(row[0] or '').strip().lower() if row[0] else ''
        r1 = str(row[1] or '').strip().lower() if len(row) > 1 and row[1] else ''
        
        is_turnover = 'cifra de afaceri' in r0 or r1 == 'turnover'
        is_net = ('rezultat net' in r0 or 'net result' in r1 or 
                  'net profit' in r1 or 'overall result' in r1 or
                  'profit net' in r0)
        
        if is_turnover or is_net:
            label = "TURNOVER" if is_turnover else "NET INCOME"
            vals = [f"C{i}={v}" for i, v in enumerate(row) if v is not None][:7]
            print(f"  {label}: {' | '.join(vals)}")

for f in ["SAFE-Q1-2024.xlsx", "SAFE-H1-2024.xlsx", "SAFE-Q3-2024.xlsx", 
          "SAFE-2024-Annual.xlsx", "SAFE-Q1-2025.xlsx", "SAFE-H1-2025.xlsx",
          "SAFE-T3-2025.xlsx", "SAFE-2023-Annual.xlsx"]:
    inspect_consolidated(f)
