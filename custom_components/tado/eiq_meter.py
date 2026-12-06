"""Energy IQ meter history and guarded one-shot operations.

The known endpoint is inherited by Tado X in python-tado 0.18.15.
Keep strict parsing until the live GET response is verified.
"""
from datetime import date
from hashlib import sha256
import json
from math import isfinite

def parse_history(raw):
    if isinstance(raw,dict):
        if "meterReadings" not in raw or "message" in raw or "errors" in raw:
            raise ValueError("Unsupported Energy IQ history response")
        raw=raw["meterReadings"]
    if not isinstance(raw,list):
        raise ValueError("Unsupported Energy IQ history response")
    rows=[]
    for item in raw:
        if not isinstance(item,dict):
            raise ValueError("Invalid history record")
        d=item.get("date")
        v=item.get("reading")
        if not isinstance(d,str) or date.fromisoformat(d).isoformat()!=d:
            raise ValueError("Invalid meter date")
        if type(v) not in (int,float) or not isfinite(v) or v<0:
            raise ValueError("Invalid meter index")
        unit=item.get("unit")
        if unit is not None and unit not in ("m3","m³","M_3"):
            raise ValueError("Unsupported meter unit")
        rows.append({"date":d,"reading":v,"unit":unit})
    return sorted(rows,key=lambda x:(x["date"],x["reading"]))

def comparison(rows,day,value):
    if date.fromisoformat(day).isoformat()!=day or type(value) is not int or value<0:
        raise ValueError("Invalid date or whole meter reading")
    observed=[r["reading"] for r in rows if r["date"]==day]
    status="matching" if observed==[value] else "discrepancy" if observed else "missing"
    conflict=any((r["date"]<day and r["reading"]>value) or (r["date"]>day and r["reading"]<value) for r in rows)
    return {"date":day,"expected":value,"observed":observed,"status":status,
            "counter_conflict":conflict,"recent":rows[-12:]}

def request_history(client,home_id):
    """Bounded GET using existing auth; run under coordinator API lock."""
    import requests
    http=client._http
    http._refresh_token()
    auth=http._headers.get("Authorization")
    if not isinstance(auth,str) or not auth.startswith("Bearer "):
        raise ValueError("Energy IQ authentication unavailable")
    if type(home_id) is not int or home_id<=0:
        raise ValueError("Invalid home")
    # Fresh transport avoids PyTado's response hooks and retry loop.
    with requests.Session() as session:
        response=session.get(f"https://energy-insights.tado.com/api/homes/{home_id}/meterReadings",
            headers={"Authorization":auth,"Accept":"application/json"},
            timeout=(5,15),allow_redirects=False)
        if response.status_code!=200:
            raise ValueError(f"Energy IQ history HTTP {response.status_code}")
        raw=response.json()
    return parse_history(raw)
