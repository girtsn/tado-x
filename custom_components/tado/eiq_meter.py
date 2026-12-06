"""Energy IQ meter history and guarded one-shot operations.

The known endpoint is inherited by Tado X in python-tado 0.18.15.
Keep strict parsing until the live GET response is verified.
"""
from datetime import date
import re
from math import isfinite

class HistoryError(ValueError):
    """Sanitized, user-visible diagnostic; never contains response values."""

def describe_shape(raw):
    """Report only structural types and recognized field names, never values."""
    known={"meterReadings","readings","data","items","results","history","values","date",
           "reading","value","unit","meterReading","meterReadingDate","timestamp",
           "measurement","measurementDate","meterReadingValue","readingDate",
           "meterReadingUnit","type","meterType","id","createdAt","updatedAt",
           "message","errors","error","code","status","startDate","endDate",
           "gas","electricity","amount","index","indexRead","meterReadingType",
           "gasMeterReadings","energyType","source","consumption","total","meter",
           "unitOfMeasure","unitOfMeasurement","measurementUnit","readingValue",
           "recordedAt","dateTime","content","result","_embedded"}
    def describe(v,depth=0):
        if depth>=4:return type(v).__name__
        if isinstance(v,dict):
            keys=sorted(k for k in v if k in known)
            fields=", ".join(k+":"+describe(v[k],depth+1) for k in keys[:18])
            # Arbitrary keys may themselves be sensitive (dates, IDs, etc.).
            extra=len(v)-len(keys)
            return "object{"+fields+(", "+str(extra)+" unrecognized field(s)" if extra else "")+"}"
        if isinstance(v,list):
            return "list["+str(len(v))+"]"+(" of "+describe(v[0],depth+1) if v else "")
        return type(v).__name__
    return describe(raw)[:600]

def parse_history(raw):
    if isinstance(raw,dict):
        envelopes=[key for key in ("readings","meterReadings") if key in raw]
        if len(envelopes)!=1 or any(key in raw for key in ("message","errors","error")):
            raise ValueError("Unsupported Energy IQ history response")
        raw=raw[envelopes[0]]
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
        row={"date":d,"reading":v,"unit":unit}
        if "id" in item:
            if not isinstance(item["id"],str) or not item["id"] or len(item["id"])>256:
                raise ValueError("Invalid history record")
            row["id"]=item["id"]
        rows.append(row)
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
    try:
        http._refresh_token()
        auth=http._headers.get("Authorization")
    except Exception:
        raise HistoryError("Authentication refresh failed before GET") from None
    if not isinstance(auth,str) or not auth.startswith("Bearer "):
        raise HistoryError("Authentication unavailable before GET")
    if isinstance(home_id,str) and re.fullmatch(r"[0-9]{1,18}",home_id):
        home_id=int(home_id)
    if type(home_id) is not int or home_id<=0:
        raise HistoryError("Invalid home identifier type")
    # Fresh transport avoids PyTado's response hooks and retry loop.
    try:
        with requests.Session() as session:
            response=session.get(f"https://energy-insights.tado.com/api/homes/{home_id}/meterReadings",
                headers={"Authorization":auth,"Accept":"application/json",
                         "User-Agent":http._headers.get("user-agent","HomeAssistant/tado-x")},
                timeout=(5,15),allow_redirects=False)
            if response.status_code!=200:
                raise HistoryError(f"Meter history GET HTTP {response.status_code}")
            try:
                raw=response.json()
            except ValueError:
                raise HistoryError("Meter history GET HTTP 200; response is not JSON") from None
    except requests.exceptions.Timeout:
        raise HistoryError("Meter history GET timed out") from None
    except requests.exceptions.RequestException:
        raise HistoryError("Meter history GET transport failed") from None
    try:
        return parse_history(raw)
    except ValueError as err:
        reason=str(err)
        if reason not in {"Unsupported Energy IQ history response","Invalid history record","Invalid meter date","Invalid meter index","Unsupported meter unit"}:
            reason="Invalid date or value format"
        raise HistoryError("Meter history GET HTTP 200; "+reason+"; structure: "+describe_shape(raw)) from None
