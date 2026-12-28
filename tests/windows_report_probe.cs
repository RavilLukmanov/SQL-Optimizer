// Development-only reflection probe. Run separately against V27 or V28.
using System;
using System.Reflection;
class ReportProbe {
    static void Main(string[] args) {
        var t=Assembly.LoadFrom(args[0]).GetType("SqlOptimizerOffline.Review",true);
        const BindingFlags flags=BindingFlags.NonPublic|BindingFlags.Static;
        var sql=t.GetMethod("Sql",flags);
        Console.WriteLine(t.GetMethod("Tests",flags).Invoke(null,null));
        int tp=0,fp=0,fn=0,tn=0;
        Action<string,string,bool> test=(text,marker,want)=>{
            object[] input={text,false,null,""};
            var result=(string)sql.Invoke(null,input);
            if ((string)input[2]!="") throw new Exception("Unexpected candidate");
            bool found=result.Contains(marker);
            if (want && found) tp++; else if (want) fn++; else if(found) fp++; else tn++;
        };
        test("select &p7, &p8 from dual","SQL*Plus",true);
        test("select :bind from dual","Bind",true);
        test("select '&p7' from dual -- &p8","SQL*Plus",false);
        test("select ':x' from dual /* :b */","Bind",false);
        test("select x.d from t x where trunc(x.d)=:d","TRUNC.",true);
        test("select trunc(42) from dual","TRUNC.",false);
        test("select trunc(:n) from dual","TRUNC.",false);
        test("select pkg.trunc(o.d) from orders o","TRUNC.",false);
        foreach(string f in new[]{"TO_DATE","TO_CHAR","SUBSTR","NVL"}) {
            test("select "+f+"(o.c,"+(f=="NVL"||f=="SUBSTR"?"1":"'YYYY'")+") from orders o",f+".",true);
            test("select "+f+"(:p,"+(f=="NVL"||f=="SUBSTR"?"1":"'YYYY'")+") from dual",f+".",false);
        }
        test("with q as (select 1 n from dual) select n from q","CTE",true);
        test("select 'WITH X AS (' from dual","CTE",false);
        test("select 1 from dual union all select 2 from dual","Ветви UNION ALL",true);
        test("select 1 from dual union select 2 from dual","Ветви UNION ALL",false);
        test("select o.id from orders o where exists (select 1 from items i where i.id=o.id)","корреляция",true);
        test("select o.id from orders o where exists (select 1 from items o where o.id=o.id)","корреляция",false);
        Console.WriteLine("TP={0} FP={1} FN={2} TN={3}",tp,fp,fn,tn);
        if (args[0].EndsWith("V28.exe") && (fp+fn!=0)) Environment.ExitCode=1;
    }
}
