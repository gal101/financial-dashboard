#!/usr/bin/env python3
"""Generate complete SMTL financial data from scraped XLSX files."""
import json, os, sys, requests

SCRIPT_DIR = "/financial-dashboard"
sys.path.insert(0, SCRIPT_DIR)
from db import get_db, upsert_company, upsert_quarterly, upsert_annual, upsert_bvc, export_to_json
from metrics_calculator import calc_metrics

# === KNOWN DATA (verified from XLSX) ===
SMTL = {
    "symbol": "SMTL",
    "nume": "SIMTEL TEAM",
    "shares_outstanding": 8141731,
    
    # Annual data (consolidated IFRS)
    "annual": [
        {
            "date": "2021-12-31",
            "revenue": 56141769,
            "net_income": 3821089,
            "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"
        },
        {
            "date": "2022-12-31",
            "revenue": 54438328,
            "net_income": 3299672,
            "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"
        },
        {
            "date": "2023-12-31",
            "revenue": 297824449,
            "net_income": 27106685,
            "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"
        },
        {
            "date": "2024-12-31",
            "revenue": 354347514,
            "net_income": 36824538,
            "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx"
        },
        {
            "date": "2025-12-31",
            "revenue": 598367107,
            "net_income": 9838751,
            "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx"
        },
    ],
    
    # Quarterly data - individual Q values derived from cumulative reports
    "quarterly": [
        # 2023 quarters (from comparison columns in 2024 XLSX)
        {"date": "2023-03-31", "revenue": 46970920, "net_income": 5132376,
         "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"},
        {"date": "2023-06-30", "revenue": 65555380, "net_income": 6695445,
         "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"},
        {"date": "2023-09-30", "revenue": 79131319, "net_income": 7789081,
         "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"},
        {"date": "2023-12-31", "revenue": 106170830, "net_income": 7489783,
         "source": "https://simtel.ro/wp-content/uploads/2025/03/Situatii-financiare-Consolidate-IFRS-2024_rom.pdf"},
        
        # 2024 quarters (from comparison columns in 2025 XLSX)
        {"date": "2024-03-31", "revenue": 47340873, "net_income": 6146102,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx"},
        {"date": "2024-06-30", "revenue": 59174550, "net_income": 6835503,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx"},
        {"date": "2024-09-30", "revenue": 57478870, "net_income": -4138256,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx"},
        {"date": "2024-12-31", "revenue": 190353221, "net_income": 27983189,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx"},
        
        # 2025 quarters (from XLSX + T3-2025)
        {"date": "2025-03-31", "revenue": 78769121, "net_income": 5773179,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx"},
        {"date": "2025-06-30", "revenue": 125388968, "net_income": -5270301,
         "source": "https://simtel.ro/wp-content/uploads/2025/12/SMTL-FS-T3-2025.xlsx (derived: H1 2025 approx)"},
        {"date": "2025-09-30", "revenue": 117829091, "net_income": 2214160,
         "source": "https://simtel.ro/wp-content/uploads/2025/12/SMTL-FS-T3-2025.xlsx (derived: T3 - approx H1)"},
        {"date": "2025-12-31", "revenue": 276379927, "net_income": 7121713,
         "source": "https://simtel.ro/wp-content/uploads/2026/04/SMTL-FS-2025.xlsx (derived: FY - T3)"},
        
        # 2026 Q1
        {"date": "2026-03-31", "revenue": 152132580, "net_income": -3836819,
         "source": "https://simtel.ro/wp-content/uploads/2026/05/SMTL_20260519165823_RO-SMTL-Raport-T1.pdf"},
    ],
    
    # BVC
    "bvc": {
        "year": 2026,
        "revenue": 907233124,
        "net_income": 33344673,
        "source": "https://simtel.ro/wp-content/uploads/2026/03/SMTL_Buget-de-Venituri-si-Cheltuieli-2026.pdf"
    },
    
    # Calendar events from BVB.ro
    "calendar": [
        {"date": "2026-04-28", "event": "AGEA - Aprobare BVC 2026"},
        {"date": "2026-04-28", "event": "AGOA - Aprobare situatii financiare 2025"},
        {"date": "2025-04-25", "event": "AGEA - Aprobare BVC 2025"},
        {"date": "2025-04-25", "event": "AGOA - Aprobare situatii financiare 2024"},
        {"date": "2024-04-26", "event": "AGOA - Aprobare situatii financiare 2023"},
    ]
}


def main():
    conn = get_db()
    
    # 1. Company
    upsert_company(conn, SMTL["symbol"], name=SMTL["nume"],
                   shares_outstanding=SMTL["shares_outstanding"])
    print(f"✅ Company: {SMTL['nume']} ({SMTL['shares_outstanding']} shares)")
    
    # 2. Quarterly (sorted oldest first)
    quarterly = sorted(SMTL["quarterly"], key=lambda q: q["date"])
    upsert_quarterly(conn, SMTL["symbol"], quarterly)
    print(f"✅ Quarterly: {len(quarterly)} entries ({quarterly[0]['date']} to {quarterly[-1]['date']})")
    
    # 3. Annual
    annual = sorted(SMTL["annual"], key=lambda a: a["date"])
    upsert_annual(conn, SMTL["symbol"], annual)
    print(f"✅ Annual: {len(annual)} entries ({annual[0]['date']} to {annual[-1]['date']})")
    
    # 4. BVC
    upsert_bvc(conn, SMTL["symbol"], SMTL["bvc"])
    print(f"✅ BVC {SMTL['bvc']['year']}: rev={SMTL['bvc']['revenue']:,.0f}, ni={SMTL['bvc']['net_income']:,.0f}")
    
    conn.commit()
    
    # 5. Calculate metrics
    metrics = calc_metrics(conn, SMTL["symbol"])
    print(f"✅ Metrics: trailingPE={metrics.get('trailing_pe')}, EPS={metrics.get('eps')}, forwardPE={metrics.get('forward_pe')}")
    
    conn.commit()
    
    # 6. Export to JSON
    export_to_json("/financial-dashboard/company_data.json")
    print("✅ company_data.json exported")
    
    conn.close()
    
    # 7. Write scrape result file (for callback consistency)
    result = {
        "symbol": SMTL["symbol"],
        "nume": SMTL["nume"],
        "scraped_at": __import__('datetime').datetime.now().isoformat(),
        "shares_outstanding": SMTL["shares_outstanding"],
        "metrics": {},
        "quarterly": [{"date": q["date"], "items": {"Total Revenue": q["revenue"], "Net Income": q["net_income"]},
                       "source_url": q["source"]} for q in quarterly],
        "annual": [{"date": a["date"], "items": {"Total Revenue": a["revenue"], "Net Income": a["net_income"]},
                    "source_url": a["source"]} for a in annual],
        "bvc": {"2026": {"Total Revenue": SMTL["bvc"]["revenue"], "Net Income": SMTL["bvc"]["net_income"],
                         "source_url": SMTL["bvc"]["source"]}},
        "calendar": SMTL["calendar"]
    }
    with open("/financial-dashboard/scrape_results/SMTL.json", "w") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("✅ scrape_results/SMTL.json written")
    
    # 8. POST callback
    callback_body = json.dumps({"symbol": "SMTL", "status": "done", "file": "scrape_results/SMTL.json"}).encode()
    resp = requests.post("http://localhost:8089/scrape-callback",
                         data=callback_body,
                         headers={"Content-Type": "application/json"},
                         timeout=10)
    print(f"✅ Callback: HTTP {resp.status_code}")
    
    print("\n🎉 DONE! SMTL data complete.")


if __name__ == "__main__":
    main()
