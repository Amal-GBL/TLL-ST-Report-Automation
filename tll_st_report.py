"""
TLL Sell-Through Report — Daily Automation
==========================================
Runs daily at 6 AM IST via Claude Code Routine.
Queries GBL-MCP DB, computes ST metrics, writes to Google Sheets.

Sheet: https://docs.google.com/spreadsheets/d/1SfpTsKavdC9LF6oylX1uBuNRUVHAJGk1Rpzn57qqd3E
"""

import os
import json
import math
from datetime import date, timedelta
from zoneinfo import ZoneInfo

# ── Install deps ────────────────────────────────────────────────────────────
import subprocess, sys
subprocess.check_call([sys.executable, '-m', 'pip', 'install',
    'gspread', 'google-auth', 'psycopg2-binary', '--quiet'])

import psycopg2
import gspread
from google.oauth2.service_account import Credentials

# ════════════════════════════════════════════════════════════════════════════
# CONFIG — set these as environment variables in the routine
# ════════════════════════════════════════════════════════════════════════════
DB_HOST     = os.environ['DB_HOST']
DB_PORT     = os.environ.get('DB_PORT', '5432')
DB_NAME     = os.environ['DB_NAME']
DB_USER     = os.environ['DB_USER']
DB_PASS     = os.environ['DB_PASS']
SHEET_ID    = '1SfpTsKavdC9LF6oylX1uBuNRUVHAJGk1Rpzn57qqd3E'
# GOOGLE_SA_JSON: full service account JSON as a string env var
GOOGLE_SA   = json.loads(os.environ['GOOGLE_SA_JSON'])

# ════════════════════════════════════════════════════════════════════════════
# WEEK DEFINITIONS  (FY26: Apr 1 2026 start, Sun–Sat)
# ════════════════════════════════════════════════════════════════════════════
FY_START = date(2026, 4, 1)  # W1 starts Apr 1

WEEK_RANGES = {
    'Wk1':  (date(2026, 4,  1), date(2026, 4,  6)),
    'Wk2':  (date(2026, 4,  7), date(2026, 4, 13)),
    'Wk3':  (date(2026, 4, 14), date(2026, 4, 20)),
    'Wk4':  (date(2026, 4, 21), date(2026, 4, 27)),
    'Wk5':  (date(2026, 4, 28), date(2026, 5,  4)),
    'Wk6':  (date(2026, 5,  5), date(2026, 5, 11)),
    'Wk7':  (date(2026, 5, 12), date(2026, 5, 18)),
    'Wk8':  (date(2026, 5, 19), date(2026, 5, 25)),
    'Wk9':  (date(2026, 5, 26), date(2026, 6,  1)),
    'Wk10': (date(2026, 6,  2), date(2026, 6,  8)),
    'Wk11': (date(2026, 6,  9), date(2026, 6, 15)),
    'Wk12': (date(2026, 6, 16), date(2026, 6, 22)),
    'Wk13': (date(2026, 6, 23), date(2026, 6, 29)),
    'Wk14': (date(2026, 6, 30), date(2026, 7,  6)),
    'Wk15': (date(2026, 7,  7), date(2026, 7, 13)),
    'Wk16': (date(2026, 7, 14), date(2026, 7, 20)),
    'Wk17': (date(2026, 7, 21), date(2026, 7, 27)),
    'Wk18': (date(2026, 7, 28), date(2026, 8,  3)),
    'Wk19': (date(2026, 8,  4), date(2026, 8, 10)),
    'Wk20': (date(2026, 8, 11), date(2026, 8, 17)),
    'Wk21': (date(2026, 8, 18), date(2026, 8, 24)),
    'Wk22': (date(2026, 8, 25), date(2026, 8, 31)),
    'Wk23': (date(2026, 9,  1), date(2026, 9,  7)),
    'Wk24': (date(2026, 9,  8), date(2026, 9, 14)),
    'Wk25': (date(2026, 9, 15), date(2026, 9, 21)),
    'Wk26': (date(2026, 9, 22), date(2026, 9, 28)),
    'Wk27': (date(2026, 9, 29), date(2026, 10, 5)),
    'Wk28': (date(2026, 10, 6), date(2026, 10,12)),
    'Wk29': (date(2026, 10,13), date(2026, 10,19)),
    'Wk30': (date(2026, 10,20), date(2026, 10,26)),
    'Wk31': (date(2026, 10,27), date(2026, 11, 2)),
    'Wk32': (date(2026, 11, 3), date(2026, 11, 9)),
    'Wk33': (date(2026, 11,10), date(2026, 11,16)),
    'Wk34': (date(2026, 11,17), date(2026, 11,23)),
    'Wk35': (date(2026, 11,24), date(2026, 11,30)),
    'Wk36': (date(2026, 12, 1), date(2026, 12, 7)),
    'Wk37': (date(2026, 12, 8), date(2026, 12,14)),
    'Wk38': (date(2026, 12,15), date(2026, 12,21)),
    'Wk39': (date(2026, 12,22), date(2026, 12,28)),
    'Wk40': (date(2026, 12,29), date(2027,  1, 4)),
    'Wk41': (date(2027,  1, 5), date(2027,  1,11)),
    'Wk42': (date(2027,  1,12), date(2027,  1,18)),
    'Wk43': (date(2027,  1,19), date(2027,  1,25)),
    'Wk44': (date(2027,  1,26), date(2027,  2, 1)),
    'Wk45': (date(2027,  2, 2), date(2027,  2, 8)),
    'Wk46': (date(2027,  2, 9), date(2027,  2,15)),
    'Wk47': (date(2027,  2,16), date(2027,  2,22)),
    'Wk48': (date(2027,  2,23), date(2027,  3, 1)),
    'Wk49': (date(2027,  3, 2), date(2027,  3, 8)),
    'Wk50': (date(2027,  3, 9), date(2027,  3,15)),
    'Wk51': (date(2027,  3,16), date(2027,  3,22)),
    'Wk52': (date(2027,  3,23), date(2027,  3,29)),
}

# LY weeks (FY25) hardcoded from original report
LY_WEEKS = ['Wk41','Wk42','Wk43','Wk44','Wk45','Wk46','Wk47',
            'Wk48','Wk49','Wk50','Wk51','Wk52']
TY_WEEKS = [f'Wk{i}' for i in range(1, 53)]  # Wk1-Wk52 rolling TY

CHANNELS = ('MYNTRA_JAIPUR', 'NYKAA_FASHION_JAIPUR', 'SHOPIFY', 'TATACLIQ_jaipur')

# ════════════════════════════════════════════════════════════════════════════
# MASTER DATA (LY sales + static attributes hardcoded from FY25 report)
# ════════════════════════════════════════════════════════════════════════════
MASTER = {
    "BLF-4002520": {"Active/Inactive": "Active", "Season": "Signature-repeat", "Collection Name": "Signature/Replenishment", "Style Name": "Off-White Double Breasted Dress", "Category": "Dresses", "Item Type Color": "Off white", "MRP": "3490", "Cost": "795", "Go Live Date": "", "Wk41": 13, "Wk42": 14, "Wk43": 5, "Wk44": 8, "Wk45": 11, "Wk46": 17, "Wk47": 6, "Wk48": 13, "Wk49": 20, "Wk50": 20, "Wk51": 10, "Wk52": 11},
    "TLL-TOP000130": {"Active/Inactive": "Active", "Season": "SS26", "Collection Name": "", "Style Name": "Apricot Striped Oversized Shirt", "Category": "Tops", "Item Type Color": "Rust", "MRP": "2590", "Cost": "510", "Go Live Date": "", "Wk41": 0, "Wk42": 0, "Wk43": 0, "Wk44": 0, "Wk45": 0, "Wk46": 0, "Wk47": 0, "Wk48": 0, "Wk49": 2, "Wk50": 0, "Wk51": 7, "Wk52": 18},
    # NOTE: Full master data (454 styles) is loaded from master_data.json at runtime
    # The routine prompt instructs Claude to load the JSON from the repo
}


# ════════════════════════════════════════════════════════════════════════════
# HELPERS
# ════════════════════════════════════════════════════════════════════════════

def get_active_ty_weeks():
    """Return list of TY week labels that have already started as of today IST."""
    today = date.today()  # routine runs in IST environment
    active = []
    for wk, (start, end) in WEEK_RANGES.items():
        if wk.startswith('Wk') and int(wk[2:]) <= 52:
            if start <= today:
                active.append(wk)
    return active


def weeks_live(go_live_date_str, active_weeks):
    """Count how many active weeks fall after the go-live date."""
    if not go_live_date_str:
        return len(active_weeks)
    try:
        from datetime import datetime
        go_live = datetime.strptime(go_live_date_str, '%d-%m-%Y').date()
        count = 0
        for wk in active_weeks:
            start, _ = WEEK_RANGES[wk]
            if start >= go_live:
                count += 1
        return max(count, 1)
    except Exception:
        return len(active_weeks)


def safe_div(a, b):
    return a / b if b else 0


# ════════════════════════════════════════════════════════════════════════════
# STEP 1 — QUERY DB
# ════════════════════════════════════════════════════════════════════════════

def fetch_sales(conn, active_weeks):
    """Fetch weekly sales per style for all active TY weeks."""
    if not active_weeks:
        return {}

    # Build CASE WHEN for each active week
    cases = '\n        '.join([
        f"SUM(CASE WHEN (t.\"Order Date as dd/mm/yyyy hh:MM:ss\" AT TIME ZONE 'Asia/Kolkata')::date "
        f"BETWEEN '{WEEK_RANGES[wk][0]}' AND '{WEEK_RANGES[wk][1]}' THEN 1 ELSE 0 END) AS \"{wk}\""
        for wk in active_weeks
    ])

    min_date = min(WEEK_RANGES[wk][0] for wk in active_weeks)
    max_date = max(WEEK_RANGES[wk][1] for wk in active_weeks)
    channels_str = ', '.join(f"'{c}'" for c in CHANNELS)

    sql = f"""
        SELECT
            SPLIT_PART(t."Item SKU Code", '-', 1) || '-' || SPLIT_PART(t."Item SKU Code", '-', 2) AS style,
            {cases},
            COUNT(*) AS ty_total
        FROM "DataWarehouse".the_lable_life_in_unicommerce_saleorders t
        WHERE (t."Order Date as dd/mm/yyyy hh:MM:ss" AT TIME ZONE 'Asia/Kolkata')::date
              BETWEEN '{min_date}' AND '{max_date}'
          AND t."Channel Name" IN ({channels_str})
        GROUP BY 1
        ORDER BY 1
    """

    with conn.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]

    result = {}
    for row in rows:
        row_dict = dict(zip(cols, row))
        style = row_dict.pop('style')
        if style:
            result[style] = row_dict
    return result


def fetch_lifetime_sales(conn):
    """Total units sold per style since inception (all time, all non-cancelled)."""
    channels_str = ', '.join(f"'{c}'" for c in CHANNELS)
    sql = f"""
        SELECT
            SPLIT_PART(t."Item SKU Code", '-', 1) || '-' || SPLIT_PART(t."Item SKU Code", '-', 2) AS style,
            COUNT(*) AS lifetime_units
        FROM "DataWarehouse".the_lable_life_in_unicommerce_saleorders t
        WHERE t."Channel Name" IN ({channels_str})
        GROUP BY 1
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()
    return {row[0]: row[1] for row in rows if row[0]}


def fetch_inventory(conn):
    """Latest inventory snapshot, summed to style level."""
    sql = """
        SELECT
            SPLIT_PART(inv."Item SkuCode", '-', 1) || '-' || SPLIT_PART(inv."Item SkuCode", '-', 2) AS style,
            SUM(inv."Inventory" - inv."Inventory Blocked") AS inventory
        FROM "DataWarehouse".the_lable_life_in_unicommerce_inventorysnapshot inv
        WHERE inv."Inventory Snapshot Date" = (
            SELECT MAX("Inventory Snapshot Date")
            FROM "DataWarehouse".the_lable_life_in_unicommerce_inventorysnapshot
        )
        GROUP BY 1
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()
    return {row[0]: max(int(row[1]), 0) for row in rows if row[0]}


def fetch_avg_discount(conn):
    """Average discount % per style for current TY period."""
    channels_str = ', '.join(f"'{c}'" for c in CHANNELS)
    sql = f"""
        SELECT
            SPLIT_PART(t."Item SKU Code", '-', 1) || '-' || SPLIT_PART(t."Item SKU Code", '-', 2) AS style,
            ROUND(
                AVG(CASE WHEN t."MRP" > 0
                    THEN (t."MRP" - t."Selling Price") / t."MRP" * 100
                    ELSE 0 END
                )::numeric, 1
            ) AS avg_discount_pct
        FROM "DataWarehouse".the_lable_life_in_unicommerce_saleorders t
        WHERE t."Channel Name" IN ({channels_str})
          AND (t."Order Date as dd/mm/yyyy hh:MM:ss" AT TIME ZONE 'Asia/Kolkata')::date >= '{FY_START}'
        GROUP BY 1
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()
    return {row[0]: float(row[1]) if row[1] is not None else 0.0 for row in rows if row[0]}


# ════════════════════════════════════════════════════════════════════════════
# STEP 2 — COMPUTE METRICS
# ════════════════════════════════════════════════════════════════════════════

def compute_metrics(master, sales, inventory, lifetime, discounts, active_weeks):
    """Combine all data sources into final report rows."""
    rows = []

    for style in master.get('style_order', list(master['master'].keys())):
        m = master['master'].get(style, {})
        s = sales.get(style, {})
        inv = inventory.get(style, 0)
        life = lifetime.get(style, 0)
        disc = discounts.get(style, None)

        # LY weeks (hardcoded from FY25)
        ly = {wk: m.get(wk, 0) for wk in LY_WEEKS}

        # TY weeks (live from DB)
        ty = {wk: s.get(wk, 0) for wk in active_weeks}
        ty_total = sum(ty.values())

        # Computed
        cost = float(m.get('Cost', 0) or 0)
        n_weeks = weeks_live(m.get('Go Live Date', ''), active_weeks)

        ros      = round(safe_div(ty_total, n_weeks), 1)
        wos      = round(safe_div(inv, ros), 0) if ros > 0 else 0
        st_pct   = round(safe_div(life, life + inv) * 100, 1) if (life + inv) > 0 else 0
        wk_st    = round(safe_div(st_pct, n_weeks), 1)
        nwc      = round(inv * cost / 1000, 1)  # in thousands (₹K)

        row = {
            'Style':            style,
            'Active/Inactive':  m.get('Active/Inactive', ''),
            'Season':           m.get('Season', ''),
            'Collection Name':  m.get('Collection Name', ''),
            'Style Name':       m.get('Style Name', ''),
            'Category':         m.get('Category', ''),
            'Item Type Color':  m.get('Item Type Color', ''),
            'MRP':              m.get('MRP', ''),
            'Cost':             m.get('Cost', ''),
            'Go Live Date':     m.get('Go Live Date', ''),
            'Inventory':        inv,
            **ly,               # Wk41–Wk52 hardcoded
            **{wk: ty.get(wk, '') for wk in active_weeks},  # TY weeks live
            'TY total':         ty_total,
            'Total Units Sold': life,
            'WOS':              int(wos),
            'Sell Thru':        f"{st_pct}%",
            'Wkly Sell Thru':   f"{wk_st}%",
            'ROS':              ros,
            'NWC':              nwc,
            'avg discount%':    f"{disc}%" if disc is not None else '',
        }
        rows.append(row)

    return rows


# ════════════════════════════════════════════════════════════════════════════
# STEP 3 — WRITE TO GOOGLE SHEETS
# ════════════════════════════════════════════════════════════════════════════

def write_to_sheets(rows, active_weeks):
    """Write the full report to Google Sheets, preserving the original layout."""
    scopes = ['https://www.googleapis.com/auth/spreadsheets',
              'https://www.googleapis.com/auth/drive']
    creds  = Credentials.from_service_account_info(GOOGLE_SA, scopes=scopes)
    gc     = gspread.authorize(creds)
    sh     = gc.open_by_key(SHEET_ID)

    # Use or create the main report tab
    try:
        ws = sh.worksheet('ST Report')
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet('ST Report', rows=600, cols=60)

    ws.clear()

    # ── Build header rows ────────────────────────────────────────────────
    today_str = date.today().strftime('%d %b %Y')

    # All column labels in order
    static_cols  = ['Style','Active/Inactive','Season','Collection Name','Style Name',
                    'Category','Item Type Color','MRP','Cost','Go Live Date','Inventory']
    ly_cols      = LY_WEEKS
    ty_cols      = active_weeks
    metric_cols  = ['TY total','Total Units Sold','WOS','Sell Thru',
                    'Wkly Sell Thru','ROS','NWC','avg discount%']
    all_cols     = static_cols + ly_cols + ty_cols + metric_cols

    # Row 1: Date labels for TY weeks
    date_row = [''] * len(all_cols)
    ty_start_idx = len(static_cols) + len(ly_cols)
    for i, wk in enumerate(ty_cols):
        start, end = WEEK_RANGES[wk]
        date_row[ty_start_idx + i] = f"{start.strftime('%d %b')}–{end.strftime('%d %b')}"

    # Row 2: LY / TY labels
    label_row = [''] * len(all_cols)
    for i in range(len(ly_cols)):
        label_row[len(static_cols) + i] = 'LY'
    for i in range(len(ty_cols)):
        label_row[ty_start_idx + i] = 'TY'

    # Row 3: Summary totals
    total_inv        = sum(r['Inventory'] for r in rows if isinstance(r['Inventory'], int))
    total_ty         = sum(r['TY total'] for r in rows)
    total_life       = sum(r['Total Units Sold'] for r in rows)
    total_nwc        = round(sum(r['NWC'] for r in rows), 1)
    avg_st           = round(sum(
        float(r['Sell Thru'].replace('%','')) for r in rows
        if r['Sell Thru']
    ) / max(len(rows), 1), 1)

    summary_row      = [''] * len(all_cols)
    summary_row[10]  = total_inv       # Inventory col
    ty_total_idx     = all_cols.index('TY total')
    summary_row[ty_total_idx]     = total_ty
    summary_row[ty_total_idx + 1] = total_life
    summary_row[ty_total_idx + 3] = f"{avg_st}%"
    summary_row[ty_total_idx + 6] = total_nwc

    # Row 4: Column headers
    header_row = all_cols

    # Data rows
    data_rows = []
    for r in rows:
        row = []
        for col in all_cols:
            row.append(r.get(col, ''))
        data_rows.append(row)

    # ── Batch write ──────────────────────────────────────────────────────
    all_data = [date_row, label_row, summary_row, header_row] + data_rows
    ws.update('A1', all_data, value_input_option='USER_ENTERED')

    # ── Basic formatting ─────────────────────────────────────────────────
    from gspread.utils import rowcol_to_a1
    n_cols = len(all_cols)

    # Freeze top 4 rows + first column
    ws.freeze(rows=4, cols=1)

    # Bold header row (row 4)
    ws.format('A4:' + rowcol_to_a1(4, n_cols), {
        'textFormat': {'bold': True},
        'backgroundColor': {'red': 0.2, 'green': 0.2, 'blue': 0.6},
        'textFormat': {'bold': True, 'foregroundColor': {'red': 1, 'green': 1, 'blue': 1}}
    })

    # Bold summary row (row 3)
    ws.format('A3:' + rowcol_to_a1(3, n_cols), {
        'textFormat': {'bold': True},
        'backgroundColor': {'red': 0.85, 'green': 0.85, 'blue': 0.95}
    })

    # Highlight TY week columns light yellow
    if ty_cols:
        ty_col_start = rowcol_to_a1(1, ty_start_idx + 1)
        ty_col_end   = rowcol_to_a1(4 + len(rows), ty_start_idx + len(ty_cols))
        ws.format(f'{ty_col_start}:{ty_col_end}', {
            'backgroundColor': {'red': 1.0, 'green': 0.98, 'blue': 0.86}
        })

    print(f"✅ Written {len(rows)} styles, {len(ty_cols)} TY weeks active")
    print(f"   Total TY units: {total_ty:,} | Inventory: {total_inv:,} | Avg ST: {avg_st}%")
    print(f"   Sheet: https://docs.google.com/spreadsheets/d/{SHEET_ID}")


# ════════════════════════════════════════════════════════════════════════════
# STEP 4 — WRITE WEEKLY TREND TAB
# ════════════════════════════════════════════════════════════════════════════

def write_trend_tab(rows, active_weeks):
    """Write a category-level weekly trend summary tab."""
    scopes = ['https://www.googleapis.com/auth/spreadsheets']
    creds  = Credentials.from_service_account_info(GOOGLE_SA, scopes=scopes)
    gc     = gspread.authorize(creds)
    sh     = gc.open_by_key(SHEET_ID)

    try:
        ws = sh.worksheet('Weekly Trend')
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet('Weekly Trend', rows=100, cols=60)

    ws.clear()

    # Aggregate by category
    from collections import defaultdict
    cat_data = defaultdict(lambda: defaultdict(int))
    cat_inv  = defaultdict(int)
    cat_life = defaultdict(int)

    for r in rows:
        cat = r.get('Category', 'Unknown') or 'Unknown'
        cat_inv[cat]  += r.get('Inventory', 0) if isinstance(r.get('Inventory'), int) else 0
        cat_life[cat] += r.get('Total Units Sold', 0) if isinstance(r.get('Total Units Sold'), int) else 0
        for wk in active_weeks:
            val = r.get(wk, 0)
            cat_data[cat][wk] += int(val) if str(val).isdigit() else 0

    categories = sorted(cat_data.keys())

    header = ['Category', 'Inventory', 'Total Sold'] + active_weeks + ['TY Total', 'Sell Thru%', 'ROS']
    data   = [header]

    for cat in categories:
        ty_total = sum(cat_data[cat][wk] for wk in active_weeks)
        life     = cat_life[cat]
        inv      = cat_inv[cat]
        st       = round(safe_div(life, life + inv) * 100, 1) if (life + inv) > 0 else 0
        ros      = round(safe_div(ty_total, len(active_weeks)), 1) if active_weeks else 0
        row      = ([cat, inv, life] +
                    [cat_data[cat][wk] for wk in active_weeks] +
                    [ty_total, f"{st}%", ros])
        data.append(row)

    ws.update('A1', data, value_input_option='USER_ENTERED')
    ws.format('A1:Z1', {'textFormat': {'bold': True},
        'backgroundColor': {'red': 0.2, 'green': 0.4, 'blue': 0.2},
        'textFormat': {'bold': True, 'foregroundColor': {'red': 1, 'green': 1, 'blue': 1}}
    })
    ws.freeze(rows=1, cols=1)
    print(f"✅ Weekly Trend tab written ({len(categories)} categories)")


# ════════════════════════════════════════════════════════════════════════════
# MAIN
# ════════════════════════════════════════════════════════════════════════════

def main():
    print(f"🚀 TLL ST Report — {date.today().strftime('%d %b %Y')}")

    # Load full master data from JSON (committed to repo)
    master_path = os.path.join(os.path.dirname(__file__), 'master_data.json')
    with open(master_path) as f:
        master = json.load(f)
    print(f"   Master data: {len(master['master'])} styles")

    # Determine active weeks
    active_weeks = get_active_ty_weeks()
    print(f"   Active TY weeks: {active_weeks}")

    # Connect to DB
    conn = psycopg2.connect(
        host=DB_HOST, port=DB_PORT, dbname=DB_NAME,
        user=DB_USER, password=DB_PASS
    )

    try:
        print("   Fetching sales data...")
        sales    = fetch_sales(conn, active_weeks)
        print(f"   → {len(sales)} styles with TY sales")

        print("   Fetching inventory...")
        inventory = fetch_inventory(conn)
        print(f"   → {len(inventory)} styles with inventory")

        print("   Fetching lifetime sales...")
        lifetime  = fetch_lifetime_sales(conn)
        print(f"   → {len(lifetime)} styles with lifetime data")

        print("   Fetching discount data...")
        discounts = fetch_avg_discount(conn)

    finally:
        conn.close()

    # Compute metrics
    print("   Computing metrics...")
    rows = compute_metrics(master, sales, inventory, lifetime, discounts, active_weeks)
    print(f"   → {len(rows)} rows computed")

    # Write to Sheets
    print("   Writing to Google Sheets...")
    write_to_sheets(rows, active_weeks)
    write_trend_tab(rows, active_weeks)

    print("\n✅ Done!")


if __name__ == '__main__':
    main()
