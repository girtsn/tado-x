"""Guarded Energy IQ submission; never changes Energy IQ mode or units."""
from datetime import date
from hashlib import sha256
import json
import re
from .eiq_meter import comparison,request_history,HistoryError

def prepare(rows,day,value):
    if type(value) is not int or not 0<=value<=10**12:
        raise ValueError("Expected a whole cumulative meter reading")
    result=comparison(rows,day,value)
    target=date.fromisoformat(day)
    nearby=[r for r in rows if r["reading"]==value and r["date"]!=day
            and abs((date.fromisoformat(r["date"])-target).days)<=7]
    result["nearby_matches"]=nearby
    result["eligible"]=(result["status"]=="missing" and not result["counter_conflict"]
                         and not nearby and bool(rows))
    result["signature"]=sha256(json.dumps({"day":day,"value":value,"rows":rows},
        sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    result["unit_confirmed_by_provider"]=bool(rows) and all(r["unit"] is not None for r in rows)
    return result

def post_once(client,home_id,day,value):
    """Use shared OAuth lifecycle under coordinator lock, one bounded POST, no redirect."""
    import requests
    http=client._http
    if isinstance(home_id,str) and re.fullmatch(r"[0-9]{1,18}",home_id):
        home_id=int(home_id)
    if type(home_id) is not int or home_id<=0:
        raise HistoryError("Invalid home identifier type")
    http._refresh_token()
    auth=http._headers.get("Authorization")
    if not isinstance(auth,str) or not auth.startswith("Bearer "):
        raise HistoryError("Energy IQ authentication unavailable")
    # Independent HTTP transport, not independent OAuth login. No PyTado POST retry loop.
    with requests.Session() as session:
        response=session.post(f"https://energy-insights.tado.com/api/homes/{home_id}/meterReadings",
            headers={"Authorization":auth,"Accept":"application/json",
                     "User-Agent":http._headers.get("user-agent","HomeAssistant/tado-x")},
            json={"date":day,"reading":value},timeout=(5,15),allow_redirects=False)
        return response.status_code

async def read(coordinator):
    return await coordinator._async_tado_call(request_history,coordinator._tado,coordinator.home_id)

async def prepare_provider(coordinator,day,value,store):
    result=prepare(await read(coordinator),day,value)
    ledger=await store.async_load()
    if ledger is not None and not isinstance(ledger,dict):
        raise ValueError("Submission ledger unavailable")
    if ledger and day in ledger and result["status"]!="matching":
        result.update(status="previous_attempt",eligible=False)
    return result

async def submit(coordinator,day,value,signature,store,transport=post_once):
    before=prepare(await read(coordinator),day,value)
    if before["status"]=="matching":
        return {"status":"already_recorded","independently_verified":True,"comparison":before}
    if not before["eligible"] or before["signature"]!=signature:
        return {"status":"blocked","independently_verified":False,"comparison":before}
    ledger=await store.async_load()
    if ledger is None:
        ledger={}
    if not isinstance(ledger,dict):
        raise ValueError("Submission ledger unavailable")
    if day in ledger:
        return {"status":"previous_attempt","independently_verified":False,"comparison":before}
    ledger[day]={"signature":signature,"status":"sending"}
    await store.async_save(ledger)
    http_status=None
    try:
        # Store reservation precedes any possible write. Cancellation leaves it intact.
        http_status=await coordinator._async_tado_call(transport,coordinator._tado,coordinator.home_id,day,value)
    except Exception:
        pass
    after=None
    try:
        after=prepare(await read(coordinator),day,value)
    except Exception:
        pass
    verified=bool(after and after["status"]=="matching")
    outcome="verified" if verified else "pending_verification" if http_status in (200,201,202,204) else "uncertain"
    ledger[day]={"signature":signature,"status":outcome,"http_status":http_status}
    await store.async_save(ledger)
    return {"status":outcome,"independently_verified":verified,"http_status":http_status,
            "before":before,"comparison":after}
