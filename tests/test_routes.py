import http.client
import json
import threading
import unittest
from unittest.mock import patch

from optimizer.server import Handler, LocalServer, LIMIT
from optimizer.catalog import QUERY, SAMPLE
from optimizer.xplan import EXAMPLE
from optimizer.analysis import analyze
from optimizer import bench


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = LocalServer(("127.0.0.1",0), Handler)
        cls.thread = threading.Thread(target=cls.http.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join()

    def call(self,path,data=None,**headers):
        conn = http.client.HTTPConnection(*self.http.server_address,timeout=8)
        try:
            conn.request("GET" if data is None else "POST",path,
                         None if data is None else json.dumps(data),
                         {"Content-Type":"application/json","X-Workbench":"1",**headers})
            r = conn.getresponse()
            self.assertEqual(r.getheader("Cache-Control"),"no-store")
            self.assertIn("frame-ancestors 'none'",r.getheader("Content-Security-Policy"))
            return r.status,r.read()
        finally:
            conn.close()

    def test_examples(self):
        self.assertIn(b"SQL Optimizer",self.call("/")[1])
        self.assertEqual(len(json.loads(self.call("/examples")[1])["cases"]),6)
        payload=dict(sql=QUERY,schema=json.dumps(SAMPLE),dialect="oracle")
        self.assertEqual(len(json.loads(self.call("/sql",payload)[1])["alternatives"]),2)
        plan=dict(plan=EXAMPLE,schema="")
        self.assertTrue(json.loads(self.call("/plan",plan)[1])["observed"])
        self.assertIn("error",json.loads(self.call("/plan",dict(plan,schema="["))[1]))

    def test_guards(self):
        for headers in [{"Host":"invalid.test"},{"Origin":"https://invalid.test"},{"X-Workbench":""},
                        {"Content-Type":"text/plain"},{"Sec-Fetch-Site":"cross-site"}]:
            self.assertEqual(self.call("/run",{"id":"day"},**headers)[0],403)
        self.assertEqual(self.call("/run",{"id":"day","sql":"select 1"})[0],400)
        self.assertEqual(self.call("/run",{"id":"x"*LIMIT})[0],413)
        self.assertEqual(self.call("/../AGENTS.md")[0],404)
        self.assertEqual(self.call("/run")[0],404)

    def test_localhost_same_origin(self):
        host = 'localhost:' + str(self.http.server_port)
        self.assertEqual(self.call('/', Host=host)[0],200)
        self.assertEqual(self.call('/sql',dict(sql='select 1 from dual',schema='',dialect='oracle'),
                                   Host=host,Origin='http://'+host)[0],200)
        self.assertEqual(self.call('/sql',dict(sql='select 1 from dual',schema='',dialect='oracle'),
                                   Host=host,Origin='http://127.0.0.1:'+str(self.http.server_port))[0],403)
        self.assertEqual(self.call('/',Host=host+'.example')[0],403)

    def test_timeout(self):
        import subprocess
        with patch("subprocess.run",side_effect=subprocess.TimeoutExpired("worker",15)):
            with self.assertRaisesRegex(ValueError,"Не проверено"):
                bench.run("day")

    def test_limits(self):
        for extra in (" FETCH FIRST 1 ROW ONLY"," OFFSET 2 ROWS"):
            self.assertFalse(analyze(QUERY+extra,schema=SAMPLE)["alternatives"])
        self.assertFalse(analyze("select * from orders where customer_id = '4' and rownum <= 1",
                                 schema=SAMPLE)["alternatives"])

    def test_external_access(self):
        import duckdb
        with duckdb.connect(":memory:",config=bench.CONFIG) as db:
            self.assertFalse(db.execute("SELECT current_setting('enable_external_access')").fetchone()[0])
            self.assertFalse(db.execute("SELECT current_setting('autoload_known_extensions')").fetchone()[0])
            self.assertEqual(db.execute("SELECT current_setting('threads')").fetchone()[0],1)
