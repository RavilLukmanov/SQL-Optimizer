import json
import subprocess
import unittest
from unittest.mock import patch

from optimizer import server
from optimizer.static_worker import check
from optimizer.validation import InputError, read_json
from optimizer.xplan import parse_plan
from tests.inputs_v19 import MARK, run


class InputBoundaries(unittest.TestCase):
    def test_frozen(self):
        self.assertEqual(run(),dict(total=27,passed=27,failed=[]))

    def test_wrong_types_never_enter_runner(self):
        with patch.object(server.bench,'run') as runner:
            for path,body in [('/run',{'sql':MARK}),('/run',{'id':'day','sql':MARK}),
                              ('/sql',dict(sql=[MARK],schema='',dialect='oracle'))]:
                with self.assertRaises(ValueError) as err:
                    server.dispatch(path,body)
                self.assertNotIn(MARK,str(err.exception))
            runner.assert_not_called()

    def test_static_only(self):
        with patch.object(server.bench,'run') as runner:
            for q in ['DELETE FROM '+MARK, 'SELECT * FROM '+MARK+' FOR UPDATE',
                      'SELECT 1 FROM dual; DROP TABLE '+MARK]:
                r=server.dispatch('/sql',dict(sql=q,schema='',dialect='oracle'))
                self.assertFalse(r.get('parsed'))
                self.assertFalse(r.get('alternatives'))
                self.assertNotIn(MARK,r.get('warning','')+r.get('error',''))
            runner.assert_not_called()

    def test_bad_time_no_observation(self):
        n=parse_plan('|Id|Operation|Name|A-Time|\n|0|SELECT|ß|00:98:00|',{'SS':{'columns':{'C':'DATE'}}})['nodes'][0]
        self.assertIn('A-Time',n['missing'])
        self.assertNotIn('DATE',str(n['notes']))
        self.assertIn('не распознан',str(n['notes']))

    def test_nonfinite(self):
        for t in ('NaN','Infinity','-Infinity','1e9999'):
            with self.assertRaises(InputError):
                read_json('{"x":'+t+'}')

    def test_export_and_error_privacy(self):
        marker=MARK+'_ФЕВРАЛЬ'
        raw='|Id|Operation|Name|A-Time|\n|1|TABLE ACCESS FULL|'+marker+'|'+marker+'|\nPredicate Information:\n1 - filter(X=\''+marker+'\')'
        plan=check('/plan',dict(plan=raw,schema=''))
        sql=check('/sql',dict(sql="SELECT DISTINCT '"+marker+"' FROM dual",dialect='oracle',schema=''))
        for mode,r in [('plan',plan),('sql',sql)]:
            self.assertIn(marker,str(r))
            report=subprocess.check_output(['node','-e',"const f=require('./web/evidence.js');console.log(JSON.stringify(f(...JSON.parse(require('fs').readFileSync(0,'utf8')))))"],
                input=json.dumps([mode,dict(result=r,dialect='oracle')]),text=True)
            self.assertNotIn(marker,str(json.loads(report)))
        for fmt,raw in [('csv','TABLE_NAME,COLUMN_NAME\n'+marker+',D,extra'),
                        ('json',json.dumps([{'table_name':marker,'column_name':True}]))]:
            self.assertNotIn(marker,check('/import',dict(fmt=fmt,raw=raw))['error'])
