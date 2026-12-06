import unittest
from pathlib import Path
import sys,types
from types import SimpleNamespace
pkg=types.ModuleType("eiq_submission_test")
pkg.__path__=[str(Path(__file__).resolve().parents[1]/"custom_components/tado")]
sys.modules[pkg.__name__]=pkg
from eiq_submission_test import eiq_submission as m

class Store:
    def __init__(self):self.data=None
    async def async_load(self):return self.data
    async def async_save(self,data):self.data=data.copy()

class Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.rows=[{"date":"2026-01-01","reading":100,"unit":None}]
        self.day="2026-02-01"
        self.store=Store()
        self.calls=0
        self.c=SimpleNamespace(_async_tado_call=self.call,_tado=None,home_id=1)
    async def call(self,fn,*args):
        if fn is m.request_history:return list(self.rows)
        return fn(*args)
    def post(self,*args):
        self.calls+=1
        self.assertEqual(self.store.data[self.day]["status"],"sending")
        return 200
    async def test_duplicate_and_uncertain(self):
        p=await m.prepare_provider(self.c,self.day,120,self.store)
        self.assertTrue(p["eligible"])
        result=await m.submit(self.c,self.day,120,p["signature"],self.store,self.post)
        self.assertEqual(result["status"],"pending_verification")
        result=await m.submit(self.c,self.day,120,p["signature"],self.store,self.post)
        self.assertEqual(result["status"],"previous_attempt")
        self.assertEqual(self.calls,1)
    async def test_verified(self):
        p=await m.prepare_provider(self.c,self.day,120,self.store)
        def post(*args):
            result=self.post(*args)
            self.rows.append({"date":self.day,"reading":120,"unit":None})
            return result
        r=await m.submit(self.c,self.day,120,p["signature"],self.store,post)
        self.assertTrue(r["independently_verified"])
        r=await m.submit(self.c,self.day,120,p["signature"],self.store,post)
        self.assertEqual(r["status"],"already_recorded")
        self.assertEqual(self.calls,1)
    async def test_stale_and_conflicting(self):
        p=await m.prepare_provider(self.c,self.day,120,self.store)
        self.rows.append({"date":"2026-01-30","reading":120,"unit":None})
        r=await m.submit(self.c,self.day,120,p["signature"],self.store,self.post)
        self.assertEqual(r["status"],"blocked")
        self.assertEqual(len(r["comparison"]["nearby_matches"]),1)
        self.assertEqual(self.calls,0)
        self.assertFalse(m.prepare(self.rows,self.day,90)["eligible"])
    async def test_lost_response(self):
        p=await m.prepare_provider(self.c,self.day,120,self.store)
        def post(*args):
            self.post(*args)
            self.rows.append({"date":self.day,"reading":120,"unit":None})
            raise OSError("synthetic transport failure")
        r=await m.submit(self.c,self.day,120,p["signature"],self.store,post)
        self.assertTrue(r["independently_verified"])
        self.assertEqual(self.calls,1)
