#!/usr/bin/env python3
"""Generate SMTL data with ONLY verified values. No estimates."""
import json, os, sys, requests

SCRIPT_DIR = "/financial-dashboard"
sys.path.insert(0, SCRIPT_DIR)
from db import get_db, upsert_company, upsert_quarterly, upsert_annual, upsert_bvc, upsert_calendar, export_to_json
from metrics_calculator import calc_metrics

SMTL = {
    "symbol": "SMTL",
    "nume": "SIMTEL TEAM",
    "shares_outstanding": 8141731,
    
    "annual": [
        {"date": "2021-12-31", "revenue": 56141769, "net_income": 3821089,
         "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"},
        {"date": "2022-12-31", "revenue": 54438328, "net_income": 3299672,
         "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"},
        {"date": "2023-12-31", "revenue": 297824449, "net_income": 27106685,
         "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"},
        {"date": "2024-12-31", "revenue": 354347514, "net_income": 36824538,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx (comparison col)"},
        {"date": "2025-12-31", "revenue": 598367107, "net_income": 9838751,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx"},
    ],
    
    # Only VERIFIED quarterly values (derived from actual XLSX)
    "quarterly": [
        # 2024 quarters (derived from FS-2025 comparison cols + T3-2025)
        {"date": "2024-03-31", "revenue": 47340873, "net_income": 6146102,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx (T1 2024 from comparison)"},
        {"date": "2024-06-30", "revenue": 59174550, "net_income": 6835503,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx (S1 2024 comparison - T1)"},
        {"date": "2024-09-30", "revenue": 57478870, "net_income": -4138256,
         "source": "https://simtel.ro/wp-content/uploads/2025/12/SMTL-FS-T3-2025.xlsx (T3 2024 comparison - S1)"},
        {"date": "2024-12-31", "revenue": 190353221, "net_income": 27983189,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx (FY2024 comparison - T3 2024)"},
        
        # 2025 quarters
        {"date": "2025-03-31", "revenue": 78769121, "net_income": 5773179,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx (comparison col)"},
        {"date": "2025-12-31", "revenue": 276379927, "net_income": 7121713,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx (FY2025 - T3_2025)"},
        
        # 2026 Q1
        {"date": "2026-03-31", "revenue": 152132580, "net_income": -3836819,
         "source": "https://simtel.ro/wp-content/uploads/2026/05/SMTL_20260519165823_RO-SMTL-Raport-T1.pdf"},
    ],
    
    "bvc": {
        "year": 2026, "revenue": 907233124, "net_income": 33344673,
        "source": "https://simtel.ro/wp-content/uploads/2026/03/SMTL_Buget-de-Venituri-si-Cheltuieli-2026.pdf"
    },
    
    "calendar": [
        {"date": "2026-04-28", "event": "AGEA - Aprobare BVC 2026"},
        {"date": "2026-04-28", "event": "AGOA - Aprobare situatii financiare 2025"},
        {"date": "2025-04-25", "event": "AGOA - Aprobare situatii financiare 2024"},
        {"date": "2024-04-26", "event": "AGOA - Aprobare situatii financiare 2023"},
    ]
}

def main():
    conn = get_db()
    
    upsert_company(conn, SMTL["symbol"], name=SMTL["nume"],
                   shares_outstanding=SMTL["shares_outstanding"])
    
    quarterly = sorted(SMTL["quarterly"], key=lambda q: q["date"])
    upsert_quarterly(conn, SMTL["symbol"], quarterly)
    
    annual = sorted(SMTL["annual"], key=lambda a: a["date"])
    upsert_annual(conn, SMTL["symbol"], annual)
    
    upsert_bvc(conn, SMTL["symbol"], SMTL["bvc"])
    
    if SMTL.get("calendar"):
        upsert_calendar(conn, SMTL["symbol"], SMTL["calendar"])
    
    conn.commit()
    
    # Calculate TTM properly: use FY2025 - Q1_2025 + Q1_2026
    fy = [a for a in annual if a["date"] == "2025-12-31"][0]
    q1 = [q for q in quarterly if q["date"] == "2025-03-31"][0]
    q1_2026 = [q for q in quarterly if q["date"] == "2026-03-31"][0]
    
    ttm_rev = fy["revenue"] - q1["revenue"] + q1_2026["revenue"]
    ttm_ni = fy["net_income"] - q1["net_income"] + q1_2026["net_income"]
    
    market_cap = 40.5 * SMTL["shares_outstanding"]
    pe = market_cap / ttm_ni if ttm_ni and ttm_ni != 0 else None
    eps = ttm_ni / SMTL["shares_outstanding"] if ttm_ni else None
    fwd_pe = market_cap / SMTL["bvc"]["net_income"] if SMTL["bvc"]["net_income"] else None
    margin = ttm_ni / ttm_rev if ttm_rev else None
    
    print(f"TTM: rev={ttm_rev:,.0f} ni={ttm_ni:,.0f}")
    print(f"P/E: {pe}")
    print(f"Fwd P/E: {fwd_pe}")
    print(f"EPS: {eps}")
    
    # Store TTM as metric
    from db import upsert_metrics
    metrics_to_store = {
        "ttm_net_income": round(ttm_ni, 2),
        "trailing_pe": round(pe, 2) if pe else None,
        "forward_pe": round(fwd_pe, 2) if fwd_pe else None,
        "eps": round(eps, 6) if eps else None,
        "profit_margin": round(margin, 4) if margin else None,
    }
    upsert_metrics(conn, SMTL["symbol"], metrics_to_store)
    conn.commit()
    
    export_to_json("/financial-dashboard/company_data.json")
    
    conn.close()
    
    print(f"✅ Done. {len(quarterly)}Q, {len(annual)}Y, BVC {SMTL['bvc']['year']}")
    
    # Also write scrape result and POST callback  
    result = {
        "symbol": SMTL["symbol"], "nume": SMTL["nume"],
        "scraped_at": __import__('datetime').datetime.now().isoformat(),
        "shares_outstanding": SMTL["shares_outstanding"],
        "metrics": {},
        "quarterly": [{"date": q["date"], "items": {"Total Revenue": q["revenue"], "Net Income": q["net_income"]},
                       "source_url": q["source"]} for q in quarterly],
        "annual": [{"date": a["date"], "items": {"Total Revenue": a["revenue"], "Net Income": a["net_income"]},
                    "source_url": a["source"]} for a in annual],
        "bvc": {"2026": {"Total Revenue": SMTL["bvc"]["revenue"], "Net Income": SMTL["bvc"]["net_income"],
                         "source_url": SMTL["bvc"]["source"]}},
        "calendar": SMTL.get("calendar", [])
    }
    with open("/financial-dashboard/scrape_results/SMTL.json", "w") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    callback = json.dumps({"symbol": "SMTL", "status": "done", "file": "scrape_results/SMTL.json"}).encode()
    resp = requests.post("http://localhost:8089/scrape-callback",
                         data=callback, headers={"Content-Type": "application/json"}, timeout=10)
    print(f"Callback: HTTP {resp.status_code}")

if __name__ == "__main__":
    main()
