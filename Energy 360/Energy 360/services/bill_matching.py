"""Match an uploaded utility-bill PDF to a property, utility account, meter and commodity.

Pure Python + pandas (no Streamlit, no Databricks), so it can be tested on its own.

The catalog is a DataFrame with one row per account/meter combination:
property_id, property_name, property_code, address_line_1, utility_account_id, account_number,
vendor_id, vendor_name, commodity_id, commodity_name, meter_id, meter_number
(account columns are empty for a meter that has no account, meter columns are empty for an
account that has no meter).
"""
import re

import pandas as pd


def _norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _text(value):
    return "" if value is None or (not isinstance(value, str) and pd.isna(value)) else str(value).strip()


def _tokens(text):
    return {_norm(t) for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-_/#.]*", text) if _norm(t)}


def _found(value, tokens, squashed, min_len):
    key = _norm(value)
    if len(key) < min_len:
        return False
    return key in tokens or (len(key) >= 8 and key in squashed)


def detect_commodity(text, usage_unit=""):
    """Rough guess of the commodity from words and units in the bill. Returns 'electric', 'gas', 'water' or ''."""
    low = text.lower()
    score = {
        "electric": 2 * len(re.findall(r"\bk?wh\b|\bmwh\b|\bkw\b", low)) + low.count("electric"),
        "gas": 2 * len(re.findall(r"\btherms?\b|\bdekatherms?\b|\bmcf\b", low)) + low.count("natural gas") * 2 + low.count(" gas "),
        "water": 2 * len(re.findall(r"\bgallons?\b|\bkgal\b|\bccf\b|\bhcf\b", low)) + low.count("water") + low.count("sewer"),
    }
    unit = (usage_unit or "").lower()
    if unit in ("kwh", "mwh"):
        score["electric"] += 5
    elif unit.startswith("therm"):
        score["gas"] += 5
    elif unit in ("gal", "gallon", "gallons", "ccf", "m3"):
        score["water"] += 3
    best = max(score, key=score.get)
    return best if score[best] > 0 else ""


def _commodity_matches(commodity_name, kind):
    name = _text(commodity_name).lower()
    return bool(kind) and {"electric": "electric", "gas": "gas", "water": "water"}[kind] in name


def match_bill(filename, pdf_text, fields, catalog, properties):
    """Return the best property / account / meter / commodity for one bill, plus why and what is unclear."""
    fields = fields or {}
    issues, how = [], []
    result = {"property_id": "", "account_id": "", "meter_id": "", "commodity_id": "", "commodity_name": "",
              "vendor_id": "", "vendor_name": "", "how": "", "issues": issues}
    text = f"{filename or ''} {pdf_text or ''}"
    tokens, squashed = _tokens(text), _norm(text)

    cat = catalog if catalog is not None else pd.DataFrame()
    acct_rows = cat[cat["utility_account_id"].notna()].drop_duplicates("utility_account_id") if len(cat) else cat
    meter_rows = cat[cat["meter_id"].notna()].drop_duplicates("meter_id") if len(cat) else cat

    def hits(rows, columns, min_len):
        """Rows whose printed number or database ID shows up in the bill, longest match first."""
        if not len(rows):
            return rows
        mask, longest = [], []
        for _, r in rows.iterrows():
            found = [len(_norm(r[c])) for c in columns if _found(r[c], tokens, squashed, min_len)]
            mask.append(bool(found))
            longest.append(max(found) if found else 0)
        out = rows[mask].assign(_len=[n for n, k in zip(longest, mask) if k])
        return out.sort_values("_len", ascending=False)

    acct_hits = hits(acct_rows, ["account_number", "utility_account_id"], 5)
    meter_hits = hits(meter_rows, ["meter_number", "meter_id"], 4)

    # An account number that sits right next to the words "account" in the bill is the most reliable.
    extracted_account = _norm(fields.get("account_number"))
    if extracted_account and len(acct_hits):
        exact = acct_hits[acct_hits["account_number"].map(_norm) == extracted_account]
        if len(exact):
            acct_hits = exact

    property_id = ""
    if len(acct_hits):
        pids = acct_hits["property_id"].unique()
        if len(pids) == 1:
            property_id = str(pids[0])
            how.append(f"account {_text(acct_hits.iloc[0]['account_number'])} found in the PDF")
        else:
            issues.append("The account numbers in this PDF belong to more than one property")
    if not property_id and len(meter_hits):
        pids = meter_hits["property_id"].unique()
        if len(pids) == 1:
            property_id = str(pids[0])
            how.append(f"meter {_text(meter_hits.iloc[0]['meter_number'])} found in the PDF")
        elif not issues:
            issues.append("The meter numbers in this PDF belong to more than one property")
    if not property_id and properties is not None and len(properties):
        low = re.sub(r"\s+", " ", text.lower())
        named = []
        for _, p in properties.iterrows():
            name = _text(p.get("property_name")).lower()
            code = _text(p.get("property_code"))
            addr = _text(p.get("address_line_1")).lower()
            if (name and name in low) or (addr and len(addr) > 6 and addr in low) or (len(_norm(code)) >= 3 and _norm(code) in tokens) \
                    or (len(_norm(p.get("property_id"))) >= 5 and _found(p.get("property_id"), tokens, squashed, 5)):
                named.append(str(p["property_id"]))
        named = list(dict.fromkeys(named))
        if len(named) == 1:
            property_id = named[0]
            how.append("property name or address found in the PDF")
        elif len(named) > 1:
            issues.append("More than one property name appears in this PDF")
    if not property_id:
        if not issues:
            issues.append("No account, meter or property in this PDF matches your data")
        return result
    result["property_id"] = property_id

    at_property = cat[cat["property_id"].astype(str) == property_id] if len(cat) else cat
    p_accounts = at_property[at_property["utility_account_id"].notna()].drop_duplicates("utility_account_id") if len(at_property) else at_property
    p_meters = at_property[at_property["meter_id"].notna()].drop_duplicates("meter_id") if len(at_property) else at_property

    kind = detect_commodity(pdf_text or "", fields.get("usage_unit", ""))

    # Account
    account = None
    in_prop = acct_hits[acct_hits["property_id"].astype(str) == property_id] if len(acct_hits) else acct_hits
    if len(in_prop):
        account = in_prop.iloc[0]
    else:
        mh = meter_hits[meter_hits["property_id"].astype(str) == property_id] if len(meter_hits) else meter_hits
        if len(mh) and pd.notna(mh.iloc[0]["utility_account_id"]):
            acc = p_accounts[p_accounts["utility_account_id"] == mh.iloc[0]["utility_account_id"]]
            if len(acc):
                account = acc.iloc[0]
                how.append("account taken from the matched meter")
    if account is None and len(p_accounts):
        same_kind = p_accounts[[_commodity_matches(c, kind) for c in p_accounts["commodity_name"]]]
        if len(same_kind) == 1:
            account = same_kind.iloc[0]
            how.append(f"only {_text(account['commodity_name'])} account at this property")
        elif len(p_accounts) == 1:
            account = p_accounts.iloc[0]
            how.append("only account at this property")
    if account is not None:
        result["account_id"] = str(account["utility_account_id"])
        result["vendor_id"] = _text(account["vendor_id"])
        result["vendor_name"] = _text(account["vendor_name"])
        result["commodity_id"] = _text(account["commodity_id"])
        result["commodity_name"] = _text(account["commodity_name"])
    else:
        issues.append("Choose the utility account")

    # Meter
    meter = None
    mh = meter_hits[meter_hits["property_id"].astype(str) == property_id] if len(meter_hits) else meter_hits
    if account is not None and len(mh):
        same_acct = mh[mh["utility_account_id"] == account["utility_account_id"]]
        mh = same_acct if len(same_acct) else mh
    if len(mh):
        meter = mh.iloc[0]
        how.append(f"meter {_text(meter['meter_number'])} found in the PDF")
    elif account is not None:
        on_account = p_meters[p_meters["utility_account_id"] == account["utility_account_id"]]
        if len(on_account) == 1:
            meter = on_account.iloc[0]
            how.append("only meter on this account")
        elif len(on_account) > 1:
            # The bill may print the meter number a little differently, or only the meter's name.
            extracted = _norm(fields.get("meter_number"))
            partial = on_account[[
                bool(extracted) and len(extracted) >= 5 and (_norm(n).endswith(extracted) or extracted.endswith(_norm(n)) or extracted in _norm(n))
                for n in on_account["meter_number"]]]
            names = on_account["meter_name"] if "meter_name" in on_account else pd.Series([""] * len(on_account), index=on_account.index)
            named = on_account[[len(_norm(n)) >= 8 and _norm(n) in squashed for n in names]]
            for found, why in ((partial, "meter number on the bill"), (named, "meter name found in the PDF")):
                if len(found) == 1:
                    meter = found.iloc[0]
                    how.append(why)
                    break
            if meter is None:
                how.append(f"the account has {len(on_account)} meters and the bill does not say which, so it is filed on the account")
    if meter is not None:
        result["meter_id"] = str(meter["meter_id"])
        if not result["commodity_id"]:
            result["commodity_id"] = _text(meter.get("commodity_id"))
            result["commodity_name"] = _text(meter.get("commodity_name"))
    result["how"] = "; ".join(how)
    return result
