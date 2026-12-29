// SQL Optimizer V32 | Windows Forms | .NET Framework 4.8 | C# 7.3
// Complete file. No database, network, file access or query execution.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace SqlOptimizerOffline
{
    internal static class Program
    {
        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new Workbench());
        }
    }

    internal static class Review
    {
        internal const int Limit = 96000;
        internal const string Example =
            "SELECT o.id FROM demo.orders o\r\nWHERE TRUNC(o.placed_at, 'MM') = DATE '2024-02-01'";
        internal const string Trap =
            "SELECT f.n FROM f f LEFT JOIN r r ON r.c = f.n\r\n" +
            "WHERE f.n NOT IN (SELECT k FROM blocked)\r\n" +
            "AND NOT EXISTS (SELECT COUNT(*) FROM items i WHERE i.k = f.n)";
        internal const string SamplePlan =
            "| Id | Operation | Name | Starts | E-Rows | A-Rows | Buffers |\r\n" +
            "| 0 | SELECT STATEMENT | | 1 | | 400 | 60 |\r\n" +
            "|* 1 |  TABLE ACCESS FULL | ORDERS | 2 | 5 | 400 | 60 |\r\n" +
            "| 2 |  INDEX RANGE SCAN | IX_DEMO | | 5 | 30 | 8 |";

        private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
        private static Regex Pattern(string text)
        {
            return new Regex(text, RegexOptions.CultureInvariant, TimeSpan.FromMilliseconds(150));
        }

        // Keep positions intact, hide comments, quoted names and string contents.
        // The remaining text supports hints only. It is not an Oracle parser.
        private static string Mask(string text)
        {
            char[] a = text.ToCharArray();
            int depth = 0;
            for (int i = 0; i < a.Length; i++)
            {
                char ch = a[i], next = i + 1 < a.Length ? a[i + 1] : '\0';
                if (ch == '-' && next == '-')
                {
                    while (i < a.Length && a[i] != '\n' && a[i] != '\r') a[i++] = ' ';
                    i--;
                }
                else if (ch == '/' && next == '*')
                {
                    int end = text.IndexOf("*/", i + 2, StringComparison.Ordinal);
                    if (end < 0) throw new FormatException("Не закрыт комментарий.");
                    for (; i <= end + 1; i++) if (a[i] != '\n') a[i] = ' ';
                    i--;
                }
                else if (ch == '\'' || ch == '"')
                {
                    if (ch == '\'' && i > 0 && (a[i-1] == 'q' || a[i-1] == 'Q'))
                        throw new FormatException("Литералы q с альтернативными кавычками не поддерживаются.");
                    int start = i;
                    a[i] = ch == '"' ? '_' : '\'';
                    bool closed = false;
                    while (++i < a.Length)
                    {
                        char c = a[i];
                        if (c == ch && i + 1 < a.Length && a[i+1] == ch)
                        {
                            a[i] = '_'; a[++i] = '_'; continue;
                        }
                        if (c == ch) { closed = true; break; }
                        if (c != '\n') a[i] = '_';
                    }
                    if (!closed) throw new FormatException("Не закрыты кавычки.");
                    if (ch == '"') a[i] = '_';
                    if (i == start + 1 && ch == '"') throw new FormatException("Пустое имя в кавычках.");
                }
                else if (ch == '(' && ++depth > 80) throw new FormatException("Слишком много уровней скобок.");
                else if (ch == ')' && --depth < 0) throw new FormatException("Лишняя закрывающая скобка.");
            }
            if (depth != 0) throw new FormatException("Проверьте баланс скобок.");
            return new string(a).ToUpperInvariant();
        }

        private static void Hint(StringBuilder output, string sql, string rule, string info)
        {
            int line = 1, cursor = 0, count = 0, lineStart = 0;
            foreach (Match m in Pattern(rule).Matches(sql))
            {
                if (++count > 60)
                {
                    output.AppendLine("Показано только 60 срабатываний этого правила.").AppendLine();
                    break;
                }
                Group keyword = m.Groups["position"];
                int position = keyword.Success ? keyword.Index : m.Index;
                for (; cursor < position; cursor++) if (sql[cursor] == '\n' ||
                    (sql[cursor] == '\r' && (cursor+1 == sql.Length || sql[cursor+1] != '\n')))
                    { line++; lineStart = cursor+1; }
                output.AppendLine("Строка " + line + ", позиция " + (position-lineStart+1) + "  ·  " + info).AppendLine();
            }
        }

        internal const string CsvHeader="OWNER,TABLE_NAME,COLUMN_NAME,DATA_TYPE,NULLABLE";
        internal const string SampleCsv=CsvHeader+"\r\nDEMO,ORDERS,ID,NUMBER,N\r\nDEMO,ORDERS,PLACED_AT,DATE,Y";
        private const string IdText=@"[A-Z][A-Z0-9_$#]{0,29}";
        // Same conservative unquoted-name guard as optimizer/verify.py.
        // Oracle 12.2 SQL Reserved Words (including contextual keywords):
        // https://docs.oracle.com/en/database/oracle/oracle-database/12.2/sqlrf/Oracle-SQL-Reserved-Words.html
        private static readonly HashSet<string> ReservedNames = new HashSet<string>((
            "ACCESS ADD ALL ALTER AND ANY AS ASC AUDIT " +
            "BETWEEN BY CHAR CHECK CLUSTER COLUMN COLUMN_VALUE COMMENT COMPRESS " +
            "CONNECT CREATE CURRENT CURRENT_DATE CURRENT_TIMESTAMP CURRENT_USER CURRVAL DATE DBTIMEZONE " +
            "DECIMAL DEFAULT DELETE DESC DISTINCT DROP ELSE EXCLUSIVE EXISTS " +
            "FALSE FETCH FILE FIRST FLOAT FOR FROM FULL GRANT " +
            "GROUP HAVING IDENTIFIED IMMEDIATE IN INCREMENT INDEX INITIAL INNER " +
            "INSERT INTEGER INTERSECT INTO IS JOIN LEFT LEVEL LHS " +
            "LIKE LOCALTIMESTAMP LOCK LONG MAXEXTENTS MINUS MLSLABEL MODE MODIFY " +
            "NESTED_TABLE_ID NEXTVAL NOAUDIT NOCOMPRESS NOT NOWAIT NULL NULLIF NUMBER " +
            "OF OFFLINE ON ONLINE ONLY OPTION OR ORDER PCTFREE " +
            "PRIOR PUBLIC RAW RENAME RESOURCE REVOKE RHS RIGHT ROW " +
            "ROWID ROWNUM ROWS SELECT SESSION SESSIONTIMEZONE SESSION_USER SET SHARE " +
            "SIZE SMALLINT SQLMVP_A SQLMVP_B SQLMVP_N SQLMVP_POS START SUCCESSFUL SYNONYM " +
            "SYSDATE SYSTIMESTAMP TABLE THEN TO TRIGGER TRUE TRUNC UID " +
            "UNION UNIQUE UPDATE USER VALIDATE VALUES VARCHAR VARCHAR2 VIEW " +
            "WHENEVER WHERE WITH "
            ).Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries),StringComparer.Ordinal);
        private static readonly Regex CsvLine=Pattern(@"\A"+IdText+@","+IdText+@","+IdText+
            @",(?:DATE|NUMBER|VARCHAR2|NVARCHAR2|CHAR|NCHAR|TIMESTAMP(?:\([0-9]\))?),[YN]\z");

        private static Dictionary<string,string[]> Columns(string csv)
        {
            var map=new Dictionary<string,string[]>(StringComparer.Ordinal);
            if (String.IsNullOrWhiteSpace(csv)) return map;
            CheckText(csv);
            string[] lines=csv.Replace("\r\n","\n").Replace('\r','\n').TrimEnd('\n').Split('\n');
            if (lines.Length<2 || lines[0]!=CsvHeader || lines.Length>2001)
                throw new FormatException("CSV требует заголовок "+CsvHeader+" и от 1 до 2000 строк. См. «Пример».");
            for (int i=1;i<lines.Length;i++)
            {
                if (!CsvLine.IsMatch(lines[i]))
                    throw new FormatException("CSV, строка "+(i+1)+". Проверьте имена, тип, Y/N и запятые без пробелов и кавычек.");
                string[] c=lines[i].Split(',');
                string key=c[0]+"."+c[1]+"."+c[2];
                if (map.ContainsKey(key))
                    throw new FormatException("CSV, строка "+(i+1)+". Повтор колонки. Весь набор отклонён.");
                map.Add(key,c);
            }
            return map;
        }

        internal static string CheckCsv(string csv)
        {
            int n=Columns(csv).Count;
            return n==0 ? "Нет метаданных. Нажмите «Пример» или вставьте CSV с заголовком "+CsvHeader :
                "Принято колонок "+n+". Проверен только формат. На вкладке SQL нажмите «Анализировать».";
        }

        // No inference of current schema, synonyms or aliases across query blocks.
        private static string Candidate(string source, bool confirmed, string csv, StringBuilder notes)
        {
            var map=Columns(csv);
            if (map.Count==0)
            {
                notes.AppendLine("Без CSV доступны общие подсказки. Типы и NULL сверяйте вручную.");
                return "";
            }
            if (source.Length>4096 || Pattern(@"[^\x00-\x7F]").IsMatch(source))
            {
                notes.AppendLine("Связывание ограничено SQL до 4096 символов ASCII.");
                return "";
            }
            string prefix=@"\A\s*SELECT\s+(?<a>"+IdText+@")\.(?<projection>"+IdText+
                @")\s+FROM\s+(?<table>"+IdText+@"\."+IdText+@")\s+\k<a>\s+WHERE\s+";
            string field=@"\k<a>\.(?<col>"+IdText+@")";
            string end=@"\s*;?\s*\z";
            string upper=source.ToUpperInvariant();
            Match m=Pattern(prefix+@"(?<pred>TRUNC\s*\(\s*(?<field>"+field+@")"+
                @"\s*(?:,\s*'(?<unit>MM|YYYY|YEAR)'\s*)?\)\s*=\s*DATE\s+'(?<day>[0-9]{4}-[0-9]{2}-[0-9]{2})')"+end).Match(upper);
            bool trunc=m.Success;
            if (!trunc) m=Pattern(prefix+field+@"\s*=\s*(?:(?<str>'[^'\r\n]+')|[0-9]+)"+end).Match(upper);
            if (!m.Success)
            {
                notes.AppendLine("CSV не привязан. Нужны OWNER.TABLE, один алиас и простое равенство из примера без CTE и кавычек в именах.");
                return "";
            }
            // Reserve auto-rewrites and their verification SQL for valid unquoted
            // identifiers only; never silently quote a different Oracle object.
            string[] names = new[]{m.Groups["a"].Value,m.Groups["projection"].Value,m.Groups["col"].Value}
                .Concat(m.Groups["table"].Value.Split('.')).ToArray();
            if (names.Any(ReservedNames.Contains))
            {
                notes.AppendLine("Зарезервированный идентификатор. Нужна ручная сверка без автоматического изменения кавычек.");
                return "";
            }
            string table=m.Groups["table"].Value+".";
            string key=table+m.Groups["col"].Value;
            string[] c;
            if (!map.ContainsKey(table+m.Groups["projection"].Value) || !map.TryGetValue(key,out c))
            {
                notes.AppendLine("В CSV не найдены обе требуемые колонки указанной таблицы. Проверьте владельца и имена.");
                return "";
            }
            notes.AppendLine("По CSV "+key+" • "+c[3]+" • NULLABLE="+c[4]+
                (c[4]=="Y" ? " • NULL допустим, проверьте строки с NULL." : " • NOT NULL по описанию источника."));
            if (!trunc)
            {
                bool quoted=m.Groups["str"].Success;
                bool chars=c[3].Contains("CHAR");
                if ((quoted && !chars) || (!quoted && chars))
                    notes.AppendLine("Риск неявной конверсии. Проверьте тип литерала, NLS, ведущие нули и недопустимые значения.");
                else if (!quoted && c[3]!="NUMBER")
                    notes.AppendLine("Проверьте совместимость даты и числа. Возможна ошибка типов.");
                return "";
            }
            if (c[3]!="DATE") { notes.AppendLine("Для диапазона требуется именно DATE."); return ""; }
            if (!confirmed) { notes.AppendLine("Подтвердите физический источник и встроенный TRUNC."); return ""; }
            DateTime lo;
            if (!DateTime.TryParseExact(m.Groups["day"].Value,"yyyy-MM-dd",Inv,
                    DateTimeStyles.None,out lo) || lo.Year < 1583) return "";
            if (Pattern(@"\b(?:ROWNUM|ROWID|NEXTVAL|CURRVAL|SYSDATE|SYSTIMESTAMP|CURRENT_DATE)\b")
                .IsMatch(source.ToUpperInvariant())) return "";
            string unit = m.Groups["unit"].Value;
            if (unit != "" && lo.Day != 1) return "";
            if (unit != "" && unit != "MM" && lo.Month != 1) return "";
            DateTime hi;
            try { hi = unit == "" ? lo.AddDays(1) : unit == "MM" ? lo.AddMonths(1) : lo.AddYears(1); }
            catch (ArgumentOutOfRangeException) { return ""; }
            Group p = m.Groups["pred"], f = m.Groups["field"];
            string col = source.Substring(f.Index, f.Length);
            string range = "(" + col + " >= DATE '" + lo.ToString("yyyy-MM-dd", Inv) +
                "' AND " + col + " < DATE '" + hi.ToString("yyyy-MM-dd", Inv) + "')";
            return source.Substring(0,p.Index) + range + source.Substring(p.Index+p.Length);
        }

        internal const string Manual =
            "Ручной протокол. Проверка не выполнена.\r\n"+
            "1. Только на разрешённом стенде проверьте источники, отсутствие побочных эффектов, имена, типы, точность, NULL и порядок колонок.\r\n"+
            "2. Зафиксируйте тип и значение каждого параметра, NLS и один снимок. Не подставляйте непроверенный текст.\r\n"+
            "3. Сверьте кратности по всем полям в обе стороны, включая NULL, дубли, пустой вход и границы дат ±1 секунда.\r\n"+
            "4. ORDER BY и TOP-N требуют одинакового полного порядка и проверки позиций. При неопределённом порядке вывод невозможен.\r\n"+
            "5. Один снимок не доказывает эквивалентность для всех данных. Скорость измеряйте отдельно.";

        // Single statement. Each side projects exactly the same physical column.
        // Grouping avoids NULL equality joins, sentinels and lossy text conversion.
        private const string BagSql=@"WITH v26_rows AS (
  SELECT v26_a.{0} AS item_value, COUNT(*) AS n_before, 0 AS n_after
  FROM ({1}) v26_a GROUP BY v26_a.{0}
  UNION ALL
  SELECT v26_b.{0} AS item_value, 0 AS n_before, COUNT(*) AS n_after
  FROM ({2}) v26_b GROUP BY v26_b.{0}
), v26_counts AS (
  SELECT item_value, SUM(n_before) AS old_n, SUM(n_after) AS new_n
  FROM v26_rows GROUP BY item_value
)
SELECT COALESCE(SUM(old_n),0) AS rows_before,
       COALESCE(SUM(new_n),0) AS rows_after,
       COUNT(CASE WHEN old_n <> new_n THEN 1 END) AS different_groups
FROM v26_counts;";

        internal static string Verify(string source,string proposed,bool confirmed,string csv)
        {
            if (!confirmed || String.IsNullOrEmpty(proposed)) return Manual;
            // Never interpolate an edited alternative. Recompute the only allowed pair.
            string generated=Candidate(source,confirmed,csv,new StringBuilder());
            if (generated!=proposed) return Manual;
            string original=Pattern(@"\s+").Replace(source.Trim().TrimEnd(';')," ").Trim();
            string revised=Pattern(@"\s+").Replace(generated.Trim().TrimEnd(';')," ").Trim();
            Match head=Pattern(@"\ASELECT [A-Z][A-Z0-9_]*\.(?<col>[A-Z][A-Z0-9_]*) FROM "+
                @"(?<tab>[A-Z][A-Z0-9_]*\.[A-Z][A-Z0-9_]*) ").Match(original.ToUpperInvariant());
            if (!head.Success || original.Contains("$") || original.Contains("#")) return "Имена для скрипта ограничены буквами ASCII, цифрами и _.\r\n"+Manual;
            string col=head.Groups["col"].Value;
            string type=Columns(csv)[head.Groups["tab"].Value+"."+col][3];
            if (type!="NUMBER" && type!="DATE" && type!="VARCHAR2")
                return "Тип проекции вне NUMBER, DATE, VARCHAR2.\r\n"+Manual;
            // Both strings come from the narrow validated grammar. The only
            // literal is a date, so these keyword boundaries cannot split it.
            var clauses=new Regex(@"\s+(?=(?:FROM|WHERE|AND)\s)",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant,TimeSpan.FromMilliseconds(150));
            string sql=String.Format(Inv,BagSql,col,clauses.Replace(original,"\r\n    "),clauses.Replace(revised,"\r\n    "));
            return "-- Только разрешённый тестовый стенд. Сверьте физические колонки и встроенный TRUNC.\r\n"+
                "-- Без VPD и виртуальных колонок. Для VARCHAR2 обязательна бинарная сортировка и сверка.\r\n"+
                "-- DIFFERENT_GROUPS = 0 означает совпадение только на этом снимке.\r\n"+
                "-- Нулевые итоги обеих сторон означают пустую выборку. Скорость не проверяется.\r\n"+
                sql.Replace("\r\n","\n").Replace("\n","\r\n");
        }

        // Work only on Mask output. A column-like argument does not establish its type.
        private static void ReportHints(StringBuilder b,string s)
        {
            Hint(b,s,@"(?<!&)&&?(?:[A-Z_][A-Z0-9_$#]*|[0-9]+)",
                "SQL*Plus. Подстановка меняет текст до разбора. Сверьте итоговый предикат и типы в access/filter. Значения здесь не подставляются.");
            Hint(b,s,@"(?<!:):(?:[A-Z_][A-Z0-9_$#]*|[0-9]+)",
                "Bind. Уточните тип и селективность значений. В DISPLAY_CURSOR сверяйте дочерний курсор, Starts и A-Rows на запуск с E-Rows.");
            const string arg=@"\s*\(\s*(?!(?:NULL|SYSDATE|CURRENT_DATE|SYSTIMESTAMP|USER|LEVEL|ROWNUM)\b)(?:"+IdText+@"\s*\.\s*)?"+IdText+@"\s*(?=[,)])";
            const string start=@"(?<![\w$#])(?<!\.\s*)";
            Hint(b,s,start+"TRUNC"+arg,
                "TRUNC. Сначала отличите число от даты. Для DATE в фильтре проверьте полуночи, NULL, access/filter и функциональный индекс по TRUNC. Для TIMESTAMP нужны отдельные границы.");
            Hint(b,s,start+"TO_DATE"+arg,
                "TO_DATE. Для DATE возможна промежуточная строка с зависимостью от NLS. Для текста проверьте формат и ошибки. Сверьте filter.");
            Hint(b,s,start+"TO_CHAR"+arg,
                "TO_CHAR. Если это фильтр, формат и NLS влияют на сравнение. Сверьте access/filter. Вывод в SELECT сам по себе не означает проблему.");
            Hint(b,s,start+"SUBSTR"+arg,
                "SUBSTR. В фильтре префикс может вычисляться для многих строк. Сверьте filter и A-Rows дочерней операции. Проверьте длину и NULL.");
            Hint(b,s,start+"NVL"+arg,
                "NVL. Подстановка может объединить NULL с реальным значением. Проверьте типы и преобразования в access/filter.");
            Hint(b,s,@"\A\s*(?<position>WITH)\s+"+IdText+@"\s+AS\s*\(",
                "CTE. WITH не гарантирует однократное вычисление. Проверьте TEMP TABLE TRANSFORMATION, повторные ветви и Starts.");
            Hint(b,s,@"(?<![\w$#])UNION\s+ALL(?![\w$#])",
                "Ветви UNION ALL сохраняют дубли. Проверьте пересечение условий и A-Rows каждой ветви. UNION меняет кратность.");
            // One direct EXISTS block only. No inference through joins, shadowing or CTEs.
            const string table=@"(?:"+IdText+@"\.)?"+IdText;
            string outer=@"\A\s*SELECT\s+(?:\*|"+IdText+@"\."+IdText+@")\s+FROM\s+"+table+
                @"\s+(?<oa>"+IdText+@")\s+WHERE\s+(?:NOT\s+)?";
            string inner=@"(?<position>EXISTS)\s*\(\s*SELECT\s+(?:1|\*)\s+FROM\s+"+table+
                @"\s+(?!\k<oa>(?![\w$#]))(?<ia>"+IdText+@")\s+WHERE\s+";
            string i=@"\k<ia>\."+IdText, o=@"\k<oa>\."+IdText;
            Hint(b,s,outer+inner+"(?:"+i+@"\s*=\s*"+o+"|"+o+@"\s*=\s*"+i+@")\s*\)\s*;?\s*\z",
                "Возможна корреляция EXISTS. Сверьте FILTER и Starts внутренней ветви или SEMI/ANTI JOIN. Оптимизатор мог убрать повторные обращения. Обычный JOIN может размножить строки.");
        }

        internal static string Sql(string input, bool confirmed, out string candidate, string csv="")
        {
            candidate = "";
            CheckText(input);
            string s = Mask(input);
            string statement = s.Trim();
            if (statement.EndsWith(";",StringComparison.Ordinal))
                statement = statement.Substring(0,statement.Length-1).TrimEnd();
            if (!Pattern(@"\A(?:SELECT|WITH)\s+\S").IsMatch(statement) || statement.Contains(";") ||
                Pattern(@"(?<![\w$#])(?:DELETE|UPDATE|INSERT|MERGE|DROP|EXECUTE|ALTER|CREATE|BEGIN|INTO|COMMIT)(?![\w$#])").IsMatch(s))
                throw new FormatException("Нужен один SELECT или WITH без изменения данных. Исполнение отключено.");

            StringBuilder b = new StringBuilder();
            ReportHints(b,s);
            Hint(b,s,@"\bLEFT\s+(?:OUTER\s+)?JOIN\b", "LEFT JOIN. Текстовые ключи '1' и '01' могут оба совпасть с числом 1. Проверьте типы, NLS, полный ключ и дубли. Перенос фильтра справа из WHERE в ON может сохранить ранее исключённые строки.");
            Hint(b,s,@"\bNOT\s+IN\s*\(", "NOT IN. При наборе (1, NULL) значение 2 не проходит фильтр. NOT EXISTS может его вернуть. Проверьте также NULL слева и пустой набор.");
            Hint(b,s,@"(?<![\w$#])EXISTS\s*\(\s*SELECT\s+COUNT\s*\(\s*\*\s*\)\s+FROM\s", "EXISTS и COUNT. Проверьте форму подзапроса. Простой SELECT COUNT(*) FROM t WHERE ... даёт строку даже на пустом входе. Замена на SELECT 1 может изменить результат. Для GROUP BY, HAVING, операций множеств и ограничения строк вывод не переносится.");
            Hint(b,s,@"\bCOUNT\s*\(\s*CASE\b", "COUNT(CASE). COUNT считает и нули из ELSE 0. Сверьте ELSE NULL и пустую группу.");
            Hint(b,s,@"(?:<>|!=|=)\s*(?:NULL|'')(?=\s*(?:\z|[);]|(?:AND|OR|THEN|ORDER|GROUP|HAVING|FETCH|UNION)(?![\w$#])))", "Сравнение с NULL или пустой строкой даёт UNKNOWN в Oracle. IS NULL может изменить результат.");
            Hint(b,s,@"\b[A-Z][A-Z0-9_$#]*\s*=\s*'(?!')", "Строковый литерал. Если слева NUMBER или DATE, проверьте неявное преобразование, ведущие нули, NLS и ошибки на данных. Не снимайте кавычки автоматически.");
            Hint(b,s,@"\bBETWEEN\b", "BETWEEN включает верхнюю границу. Полночь последнего дня исключает его полдень. Уточните требуемый интервал.");
            Hint(b,s,@"\b(?:DISTINCT|UNION(?!\s+ALL\b)|OR)\b", "Кратность. Ветви могут пересекаться. UNION ALL сохраняет дубли, DISTINCT может быть необходим. Сверяйте кратность каждой строки.");
            Hint(b,s,@"(?<![\w$#])(?:ROWNUM|FETCH|ROW_NUMBER|SAMPLE|SYS_GUID|SYSDATE|NEXTVAL)(?![\w$#])", "Повторяемость не подтверждена. Проверьте порядок при равных ключах, время и изменчивые выражения.");
            Hint(b,s,@"\bGROUP\s+BY\b", "GROUP BY не гарантирует порядок. Проверяйте группы NULL и число строк до и после соединений.");
            if (b.Length == 0) b.AppendLine("Известных признаков не найдено. Это не подтверждает корректность или скорость.");
            candidate = Candidate(input,confirmed,csv,b);
            b.AppendLine(candidate.Length == 0
                ? "Варианта нет. Для диапазона нужны CSV, подтверждение и календарная граница из примера."
                : "Гипотеза на вкладке «Вариант». Начало включено, следующее начало исключено. Сверьте физический источник и встроенный TRUNC. Проверьте функциональный индекс по TRUNC: диапазон может лишить доступа по этому индексу.");
            return b.ToString();
        }

        private static void CheckText(string input)
        {
            if (String.IsNullOrWhiteSpace(input) || input.Length > Limit || input.IndexOf('\0') >= 0)
                throw new FormatException("Нужен непустой текст до 96 000 символов без NUL.");
        }

        private static string Cell(Dictionary<string,string> row, string name)
        {
            string v;
            return row.TryGetValue(name,out v) && v != "" && v != "-" ? v : "—";
        }

        private static readonly Regex CounterCell = Pattern(@"\A(?<digits>[0-9]+(?:\.[0-9]+)?)(?: *(?<unit>[KMGTPEkmgtpe]))?\z");
        private static readonly Regex OperationId = Pattern(@"\A(?:0|[1-9][0-9]{0,7})\z");
        private static readonly Regex MarkedId = Pattern(@"\A(?:- *\*?|\* *-?)? *[0-9]+\z");
        private static readonly Regex Duration = Pattern(@"\A[0-9]+:[0-5][0-9]:[0-5][0-9](?:\.[0-9]+)?\z");

        private static double? Metric(string s)
        {
            if (s == "—") return null;
            Match m = CounterCell.Match(s);
            string digits=m.Groups["digits"].Value, suffix=m.Groups["unit"].Value;
            if (!m.Success || digits.Length>20 || (suffix.Length==0 && digits.Contains(".")))
                throw new FormatException("Некорректный счётчик. Проверьте заголовки, цифры и переносы.");
            int unit = suffix.Length==0 ? 0 : "KMGTPE".IndexOf(suffix.ToUpperInvariant(),StringComparison.Ordinal)+1;
            double n=Double.Parse(digits,Inv)*Math.Pow(1000,unit);
            if (Double.IsNaN(n) || Double.IsInfinity(n))
                throw new FormatException("Счётчик плана выходит за допустимые пределы.");
            return n;
        }

        internal const string AfterPlan =
            "| Id | Operation | Name | Starts | E-Rows | A-Rows | Buffers | A-Time |\r\n"+
            "| 0 | SELECT STATEMENT | | 1 | | 400 | 42 | 00:00:00.03 |\r\n"+
            "| 1 |  INDEX RANGE SCAN | IX_NEW | 1 | 5 | 30 | 8 | |\r\n"+
            "|* 2 |  TABLE ACCESS FULL | ORDERS | 1 | 40 | 400 | 42 | 00:00:00.02 |";

        private sealed class Step
        {
            internal string Id, Key, Title;
            internal bool Inactive, Star, Paired;
            internal Step Parent, Twin;
            internal Dictionary<string,string> Fields;
        }

        private sealed class Tree
        {
            internal readonly List<Step> Rows = new List<Step>();
            internal readonly Dictionary<string,Step> Unique = new Dictionary<string,Step>();
            private readonly List<Step> stack = new List<Step>();
            private int offset;

            internal void Add(Dictionary<string,string> row, string id, int indent)
            {
                string op=row["Operation"], name=Cell(row,"Name");
                if (Rows.Count==0) offset=indent;
                int depth=indent-offset;
                if (depth<0 || depth>stack.Count || depth>80 ||
                    (depth==0 && (Rows.Count!=0 || op!="SELECT STATEMENT")) ||
                    (depth>0 && op=="SELECT STATEMENT"))
                    throw new FormatException("Для сравнения нужен SELECT STATEMENT и один пробел на уровень. Проверьте отступы и полноту таблицы.");
                var node=new Step {
                    Id=id, Fields=row, Key=op+"|"+name, Title=op+" "+name,
                    Inactive=row["Id"].Contains("-"), Star=row["Id"].Contains("*"),
                    Parent=depth==0 ? null : stack[depth-1]
                };
                stack.RemoveRange(depth,stack.Count-depth);
                stack.Add(node);
                Rows.Add(node);
                // Even inactive duplicates prevent a unique match.
                Unique[node.Key]=Unique.ContainsKey(node.Key) ? null : node;
            }
        }

        private static Tree ReadTree(string text,string side)
        {
            var tree=new Tree();
            try { Plan(text,tree); }
            catch (FormatException ex) { throw new FormatException(side+". "+ex.Message); }
            return tree;
        }

        internal static string Compare(string before,string after)
        {
            Tree left=ReadTree(before,"До"), right=ReadTree(after,"После");
            var b=new StringBuilder();
            b.AppendLine("До → после. Структурные гипотезы по уникальной операции, объекту и родителям.");
            b.AppendLine("Сверьте предикаты, алиасы, параметры и ALLSTATS LAST вручную. Ускорение не доказано.");
            b.AppendLine("Только общие поля. K/M/G/T/P/E округлены. Время и Buffers вложенных строк не суммируются.");
            int pairs=0;
            foreach (Step x in left.Rows)
            {
                Step y;
                string reason=null;
                if (!right.Unique.TryGetValue(x.Key,out y)) reason="нет такой операции с объектом";
                else if (y==null || left.Unique[x.Key]==null) reason="неоднозначный повтор";
                else if (x.Inactive || y.Inactive) reason="неактивная операция";
                else if (x.Star!=y.Star) reason="разная маркировка предиката";
                else if (x.Parent!=null && (x.Parent.Twin==null || x.Parent.Twin!=y.Parent))
                    reason="родитель изменён или не сопоставлен";
                else if (x.Parent!=null && (Cell(x.Fields,"Name")=="—" ||
                    x.Fields["Operation"].StartsWith("PX ",StringComparison.Ordinal)))
                    reason="нет имени объекта или ветвь PX";
                if (reason!=null)
                {
                    b.AppendLine("До #"+x.Id+" без пары • "+x.Title+" • "+reason);
                    continue;
                }
                x.Twin=y;
                y.Paired=true;
                pairs++;
                b.AppendLine("\r\n#"+x.Id+" → #"+y.Id+"  "+x.Title);
                string e1=Estimate(x), e2=Estimate(y);
                if (e1!="—" && e2!="—") b.AppendLine("Оценка строк  "+e1+" → "+e2);
                bool zeroStarts=Metric(Cell(x.Fields,"Starts"))==0 || Metric(Cell(y.Fields,"Starts"))==0;
                if (zeroStarts) b.AppendLine("Есть нулевой Starts. Остальные факты пропущены.");
                int facts=0;
                foreach (string field in new[]{"Starts","A-Rows","Buffers","A-Time"})
                {
                    string a=Cell(x.Fields,field), c=Cell(y.Fields,field);
                    if (field=="A-Time" && (!Duration.IsMatch(a) || !Duration.IsMatch(c)))
                    {
                        b.AppendLine("A-Time пропущено. Время отсутствует или формат не распознан.");
                        continue;
                    }
                    if (a=="—" || c=="—") continue;
                    if (field!="Starts" && zeroStarts) continue;
                    b.AppendLine("Факт  "+field+"  "+a+" → "+c);
                    facts++;
                }
                if (facts==0) b.AppendLine("Нет общих пригодных фактических показателей.");
            }
            foreach (Step y in right.Rows)
                if (!y.Paired) b.AppendLine("После #"+y.Id+" без пары • "+y.Title);
            return "Пар "+pairs+". Без пары до "+(left.Rows.Count-pairs)+", после "+(right.Rows.Count-pairs)+".\r\n"+b;
        }

        private static string Estimate(Step node)
        {
            return Cell(node.Fields,node.Fields.ContainsKey("E-Rows") ? "E-Rows" : "Rows");
        }

        internal static string Plan(string input)
        {
            return Plan(input,null);
        }

        private static string Plan(string input,Tree tree)
        {
            CheckText(input);
            string[] headers = null;
            var ids = new HashSet<string>();
            var b = new StringBuilder();
            int line = 0;
            foreach (string source in input.Replace("\r\n","\n").Replace("\r","\n").Split('\n'))
            {
                line++;
                string t = source.Trim();
                if (!t.StartsWith("|",StringComparison.Ordinal))
                {
                    if (headers!=null && t.EndsWith("|",StringComparison.Ordinal) && t.IndexOf('|')<t.Length-1)
                        throw new FormatException("Возможен обрыв таблицы около строки "+line+". Вставьте только таблицу с обеими границами.");
                    continue;
                }
                if (t.Length < 3 || !t.EndsWith("|",StringComparison.Ordinal))
                    throw new FormatException("Оборвана строка таблицы. Вставьте план целиком.");
                string[] cells = t.Substring(1,t.Length-2).Split('|');
                string raw=cells.Length>1 ? cells[1] : "";
                if (tree!=null && raw.TrimStart().Length!=raw.TrimStart(' ').Length)
                    throw new FormatException("Отступы Operation должны состоять из пробелов.");
                int indent=raw.Length-raw.TrimStart(' ').Length;
                for (int i=0; i<cells.Length; i++) cells[i]=cells[i].Trim();
                if (cells.Length>=2 && cells[0]=="Id" && cells[1]=="Operation")
                {
                    if (headers!=null || Array.IndexOf(cells,"")>=0 || new HashSet<string>(cells).Count!=cells.Length)
                        throw new FormatException("Нужна одна таблица без пустых или повторяющихся заголовков.");
                    headers=cells;
                    continue;
                }
                if (headers==null) continue;
                if (cells.Length!=headers.Length || cells[1]=="")
                    throw new FormatException("Проверьте число полей и Operation около строки "+line+".");
                string id=cells[0].Trim('*','-',' ');
                if (!OperationId.IsMatch(id) ||
                    !MarkedId.IsMatch(cells[0]) || !ids.Add(id))
                    throw new FormatException("Отсутствует или повторяется Id. Нужен один полный план.");
                if (ids.Count>1000) throw new FormatException("Превышен предел 1000 операций.");
                var row=new Dictionary<string,string>();
                for (int i=0;i<cells.Length;i++) row.Add(headers[i],cells[i]);

                if (tree!=null) tree.Add(row,id,indent);
                bool inactive=cells[0].Contains("-");
                string e=Cell(row, row.ContainsKey("E-Rows") ? "E-Rows" : "Rows");
                string a=Cell(row,"A-Rows"), starts=Cell(row,"Starts");
                double? estimate=Metric(e), actual=Metric(a), runs=Metric(starts);
                string buffers=Cell(row,"Buffers");
                Metric(buffers);
                string elapsed=Cell(row,"A-Time");
                if (elapsed!="—" && !Duration.IsMatch(elapsed))
                {
                    b.AppendLine("Строка "+line+". A-Time не распознано и пропущено.");
                    elapsed="—";
                }
                b.AppendLine("#"+id+"  "+cells[1]+"  "+Cell(row,"Name"));
                b.AppendLine("Оценка   Rows "+e+"   Cost "+Cell(row,row.ContainsKey("Cost (%CPU)") ? "Cost (%CPU)" : "Cost")+"   Time "+Cell(row,"Time"));
                b.AppendLine("Счётчики   Starts "+starts+"   A-Rows "+a+"   Buffers "+buffers+"   A-Time "+elapsed);
                if (inactive) b.AppendLine("Неактивная ветвь. Метрики не сопоставляются.");
                else if (!runs.HasValue || runs.Value<=0 || !actual.HasValue)
                    b.AppendLine("Нет положительного Starts или A-Rows. Строк за запуск не установлено.");
                else
                {
                    double per=actual.Value/runs.Value;
                    b.AppendLine("Строк за запуск ≈ "+per.ToString("G6",Inv));
                    if (estimate.HasValue && estimate.Value>0)
                    {
                        double ratio=per/estimate.Value;
                        if (ratio>=10 || ratio<=0.1)
                            b.AppendLine("Сильное расхождение с оценкой. Проверьте селективность, параметры и статистику.");
                    }
                }
                if (!inactive && cells[1].Contains("TABLE ACCESS FULL"))
                    b.AppendLine("Полный просмотр бывает выгоден. Сверьте долю выборки и Buffers.");
                b.AppendLine();
            }
            if (ids.Count==0) throw new FormatException("Нужна английская таблица DBMS_XPLAN с Id и Operation.");
            return "Узлов "+ids.Count+". Прочерк означает отсутствие распознанных данных.\r\n"+
                "Cost не измеряет время. Не складывайте A-Time родительских и дочерних операций.\r\n"+
                "Проверьте ALLSTATS LAST и полную выборку курсора. Текст предикатов сверяйте вручную.\r\n\r\n"+b;
        }

        internal static string Tests()
        {
            int count=0;
            Action<bool> check=ok=>{
                count++;
                if (!ok) throw new FormatException("Не прошла встроенная проверка № "+count+".");
            };
            string alt;
            Sql(Example,true,out alt,SampleCsv);
            check(alt=="SELECT o.id FROM demo.orders o\r\nWHERE (o.placed_at >= DATE '2024-02-01' AND o.placed_at < DATE '2024-03-01')");
            check(Candidate(Example,false,SampleCsv,new StringBuilder())=="");
            check(Candidate(Example.Replace("02-01","02-02"),true,SampleCsv,new StringBuilder())=="");
            check(Candidate(Example.Replace(", 'MM'","").Replace("02-01","02-29"),true,SampleCsv,new StringBuilder()).Contains("2024-03-01"));
            check(Candidate(Example.Replace("MM","YYYY").Replace("02-01","01-01"),true,SampleCsv,new StringBuilder()).Contains("2025-01-01"));
            check(Candidate(Example.Replace("2024-02","9999-12"),true,SampleCsv,new StringBuilder())=="");
            check(Candidate(Example.Replace("o.placed_at","x.placed_at"),true,SampleCsv,new StringBuilder())=="");
            check(Candidate(Example+" OR o.id IS NULL",true,SampleCsv,new StringBuilder())=="");
            string hints=Sql(Trap,true,out alt);
            check(alt=="" && hints.Contains("LEFT JOIN") && hints.Contains("NOT IN") && hints.Contains("EXISTS и COUNT"));
            check(!Sql("SELECT 'NOT IN (1)' FROM dual /* LEFT JOIN */",false,out alt).Contains("Строка "));
            check(Plan(SamplePlan).Contains("≈ 200"));
            check(Plan(SamplePlan).Contains("Нет положительного Starts"));
            bool refused=false;
            try { Plan(SamplePlan.Replace("| 2 |  INDEX","| 0 |  INDEX")); }
            catch (FormatException) { refused=true; }
            check(refused);
            refused=false;
            try { Sql("DELETE FROM f",false,out alt); }
            catch (FormatException) { refused=true; }
            check(refused);
            check(!Sql("SELECT x FROM t WHERE x = '' || y",false,out alt).Contains("UNKNOWN"));
            check(!Sql("SELECT x FROM t WHERE x = NULL$FLAG",false,out alt).Contains("UNKNOWN"));
            check(Sql("SELECT x FROM t WHERE x <> NULL",false,out alt).Contains("UNKNOWN"));
            check(!Sql("SELECT flag$rownum FROM t",false,out alt).Contains("Повторяемость"));
            check(!Sql("SELECT pkg.trunc(x) FROM t",false,out alt).Contains("TRUNC."));
            check(!Sql("SELECT x FROM t WHERE EXISTS (SELECT COUNT(*) OVER () FROM u)",false,out alt).Contains("EXISTS и COUNT"));
            const string header="| Id | Operation | Starts | E-Rows | A-Rows |\n";
            Func<string,bool> rejects = row => {
                try { Plan(header+row); return false; }
                catch (FormatException) { return true; }
            };
            check(rejects("| ** 1 | FILTER | 1 | 1 | 50 |"));
            check(rejects("| 1 | FILTER | 0.5 | 1 | 50 |"));
            check(rejects("| 1 | FILTER | 1 | 1 | 50 |\n 2 | FILTER | 1 | 1 | 30 |"));
            check(!Plan(header+"| -* 1 | FILTER | 1 | 1 | 50 |").Contains("≈"));
            check(Plan(header+"| 1 | FILTER | 1 | 10T | 1P |").Contains("Rows 10T"));
            check(Metric("10T")==1e13 && Metric("1 P")==1e15 && Metric("2.5e")==2.5e18);
            check(Metric("2.125K")==2125 && Metric("0")==0 && Metric("—")==null);
            check(Metric("99999999999999999999E").HasValue && !Double.IsInfinity(Metric("99999999999999999999E").Value));
            check(new[]{"1Q","1e3","1,5T","-1T","1TT","1.T","1.5","123456789012345678901E","1 T x"}.All(x=>rejects("| 1 | FILTER | 1 | "+x+" | 1 |")));
            check(Compare(SamplePlan.Replace("| 60 |","| 1E |"),SamplePlan.Replace("| 60 |","| 1000000000000000001 |")).Contains("Buffers  1E → 1000000000000000001"));
            string report=Compare(SamplePlan,AfterPlan);
            check(report.Contains("#1 → #2") && report.Contains("Buffers  60 → 42"));
            check(!report.Contains("#1 → #1") && !report.Contains("Факт  A-Time"));
            check(!Compare(SamplePlan,AfterPlan.Replace("ORDERS","OTHER")).Contains("#1 → #2"));
            check(Compare(SamplePlan,AfterPlan.Replace("INDEX RANGE SCAN | IX_NEW","TABLE ACCESS FULL | ORDERS")).Contains("неоднозначный"));
            check(!Compare(SamplePlan,AfterPlan.Replace("|* 2","|-* 2")).Contains("#1 → #2"));
            check(!Compare(SamplePlan,AfterPlan.Replace("|  TABLE","|   TABLE")).Contains("#1 → #2"));
            check(!Compare(SamplePlan,AfterPlan.Replace("|* 2","| 2")).Contains("#1 → #2"));
            check(Compare(AfterPlan,AfterPlan).Contains("A-Time  00:00:00.02 → 00:00:00.02"));
            check(!Compare(AfterPlan,AfterPlan.Replace("00:00:00","00:77:00")).Contains("Факт  A-Time"));
            const string estimated="| Id | Operation | Rows | Time |\n| 0 | SELECT STATEMENT | 8 | 00:00:10 |";
            check(!Compare(estimated,AfterPlan).Contains("Факт  "));
            check(!Compare(AfterPlan,AfterPlan.Replace("| 1 | 40","| 0 | 40")).Contains("Buffers  42 → 42\r\nФакт  A-Time  00:00:00.02"));
            refused=false;
            try { Compare(SamplePlan,AfterPlan.Replace("|  INDEX","|    INDEX")); }
            catch (FormatException) { refused=true; }
            check(refused);
            Func<string,string,string> variantFor=(q,csv)=>Candidate(q,true,csv,new StringBuilder());
            check(variantFor(Example,"")=="");
            check(variantFor(Example,SampleCsv.Replace(",DATE,",",TIMESTAMP(6),"))=="");
            check(variantFor(Example,SampleCsv.Replace("DEMO,","OTHER,"))=="");
            check(variantFor(Example.Replace("demo.",""),SampleCsv)=="");
            check(variantFor(Example.Replace("o.id","x.id"),SampleCsv)=="");
            check(variantFor(Example.Replace("orders","\"ORDERS\""),SampleCsv)=="");
            check(variantFor("WITH x AS (SELECT 1 FROM dual) "+Example,SampleCsv)=="");
            check(variantFor(Example,SampleCsv.Replace(",ID,",",OTHER_ID,"))=="");
            check(variantFor(Example,SampleCsv+"\r\nOTHER,ORDERS,PLACED_AT,NUMBER,Y")!="");
            Func<string,bool> badCsv=csv=>{
                try { CheckCsv(csv); return false; }
                catch (FormatException) { return true; }
            };
            check(badCsv(SampleCsv+"\r\nDEMO,ORDERS,ID,DATE,Y"));
            check(badCsv(SampleCsv.Replace(",DATE,Y",",DATE,?")));
            check(badCsv(SampleCsv.Replace("ORDERS","\"ORDERS\"")));
            check(badCsv(SampleCsv.Replace("DEMO","demo")));
            check(Sql(Example,false,out alt,SampleCsv).Contains("NULLABLE=Y") && alt=="");
            const string numeric="SELECT o.id FROM demo.orders o WHERE o.id = '01'";
            check(Sql(numeric,true,out alt,SampleCsv).Contains("Риск неявной") && alt=="");
            check(!Sql(numeric,true,out alt,SampleCsv.Replace("NUMBER","VARCHAR2")).Contains("Риск неявной"));
            string pair=variantFor(Example,SampleCsv);
            string script=Verify(Example,pair,true,SampleCsv);
            check(script.Contains("WITH v26_rows") && script.Contains("UNION ALL") && script.Contains("COUNT(*)"));
            check(Verify(Example,pair.Replace("o.id","o.placed_at"),true,SampleCsv)==Manual);
            check(Verify(Example,pair,false,SampleCsv)==Manual);
            check(Verify(Example,pair,true,"")==Manual);
            check(Verify(Example,pair,true,SampleCsv.Replace("NUMBER","NCHAR")).Contains("Ручной протокол"));
            check(new[]{"COMMENT","SIZE","ACCESS","NUMBER","SELECT"}.All(name =>
                variantFor(Example.Replace("o.id","o."+name),SampleCsv.Replace(",ID,",","+name+","))==""));
            check(variantFor(Example.Replace("o.placed_at","o.SIZE"),SampleCsv.Replace(",PLACED_AT,",",SIZE,"))=="");
            check(variantFor(Example.Replace("demo.orders","demo.ACCESS"),SampleCsv.Replace(",ORDERS,",",ACCESS,"))=="");
            check(variantFor(Example.Replace("demo.orders","COMMENT.orders"),SampleCsv.Replace("DEMO,","COMMENT,"))=="");
            check(variantFor(Example.Replace("o.","SIZE.").Replace("orders o","orders SIZE"),SampleCsv)=="");
            check(variantFor(Example.Replace("o.id","o.COMMENT_ID"),SampleCsv.Replace(",ID,",",COMMENT_ID,"))!="");
            check(Verify(Example,pair,true,SampleCsv.Replace("NUMBER","VARCHAR2")).Contains("WITH v26_rows"));
            check(Verify(Example,pair,true,SampleCsv.Replace("NUMBER","DATE")).Contains("WITH v26_rows"));
            check(Verify(Example+" ORDER BY o.id",pair,true,SampleCsv)==Manual);
            check(Verify(Example+" FETCH FIRST 1 ROW ONLY",pair,true,SampleCsv)==Manual);
            check(Verify(Example.Replace("o.id","SYS_GUID()"),pair,true,SampleCsv)==Manual);
            check(Verify(Example.Replace("o.id",":p"),pair,true,SampleCsv)==Manual);
            check(Verify(Example.Replace("o.id","&p"),pair,true,SampleCsv)==Manual);
            check(Verify(Example+";",pair+";",true,SampleCsv)==script);
            Func<string,string> reportHints=text=>{
                string replacement;
                string info=Sql(text,true,out replacement,SampleCsv);
                if (replacement!="") throw new FormatException("Лишняя замена в проверке отчётов.");
                return info;
            };
            string repeats=reportHints("SELECT TRUNC(a.d) FROM a\nWHERE TRUNC(a.e) = DATE '2024-01-01'");
            check(repeats.Contains("Строка 1, позиция 8  ·  TRUNC.") && repeats.Contains("Строка 2, позиция 7  ·  TRUNC."));
            string nulls=reportHints("SELECT x FROM t WHERE x=NULL\nAND y=NULL");
            check(nulls.Contains("Строка 1, позиция ") && nulls.Contains("Строка 2, позиция "));
            string sameLine=reportHints("SELECT x FROM t WHERE x=NULL AND y=NULL");
            check(Regex.Matches(sameLine,@"Строка 1, позиция [0-9]+  ·  Сравнение с NULL").Count==2 &&
                Regex.Matches(sameLine,@"Строка 1, позиция [0-9]+  ·  Сравнение с NULL").Cast<Match>().Select(m=>m.Value).Distinct().Count()==2);
            check(script.Split('\n').All(l=>l.Length<1000) && script.Contains("\r\n    FROM") && script.Contains("\r\n    WHERE"));
            check(reportHints("SELECT flag$update, flag#delete FROM t").Contains("Известных признаков не найдено"));
            check(reportHints("SELECT TRUNC(a.d) FROM a").Contains("функциональный индекс"));
            string parameters=reportHints("SELECT &p7, &p8, :bind FROM dual");
            check(parameters.Contains("SQL*Plus") && parameters.Contains("Bind."));
            string masked=reportHints("SELECT 'x''&p7 :p', \"&p8\" FROM t /* :b */ -- &&x");
            check(!masked.Contains("SQL*Plus") && !masked.Contains("Bind."));
            check(!reportHints("SELECT TRUNC(42), TRUNC(:n), TRUNC(SYSDATE) FROM dual").Contains("TRUNC."));
            check(!reportHints("SELECT pkg . TRUNC(t.x) FROM t").Contains("TRUNC."));
            check(reportHints("SELECT TRUNC(t.d) FROM t").Contains("TRUNC."));
            check(reportHints("SELECT TO_DATE(t.c,'YYYY') FROM t").Contains("TO_DATE."));
            check(reportHints("SELECT TO_CHAR(t.d,'YYYY') FROM t").Contains("TO_CHAR."));
            check(reportHints("SELECT SUBSTR(t.c,1,3) FROM t").Contains("SUBSTR."));
            check(reportHints("SELECT NVL(t.n,0) FROM t").Contains("NVL."));
            check(!reportHints("SELECT TO_DATE(:d,'YYYY') FROM dual").Contains("TO_DATE."));
            check(reportHints("WITH q AS (SELECT 1 x FROM dual) SELECT x FROM q").Contains("CTE."));
            check(reportHints("\n\n  WITH q AS (SELECT 1 x FROM dual) SELECT x FROM q").Contains("Строка 3, позиция 3  ·  CTE."));
            check(reportHints("SELECT 1 FROM dual UNION ALL SELECT 2 FROM dual").Contains("Ветви UNION ALL"));
            const string correlated="SELECT t.id FROM t t WHERE EXISTS (SELECT 1 FROM u u WHERE t.id=u.id)";
            check(reportHints(correlated).Contains("корреляция"));
            check(reportHints("\r\n\r\n"+correlated.Replace("WHERE EXISTS","WHERE\r\n  EXISTS")).Contains("Строка 4, позиция 3  ·  Возможна корреляция"));
            check(!reportHints(correlated.Replace("u u","u t").Replace("=u.id","=t.id")).Contains("корреляция"));
            var state=new Results();
            check(state.Read(0)=="" && state.Read(1)=="" && state.Read(2)=="");
            state.Run(0,Example,SampleCsv,"","",false);
            check(state.Read(1)=="" && state.Read(2)==Manual);
            state.Run(0,Example,SampleCsv,"","",true);
            check(state.Read(1)==pair && state.Read(2)==script && state.Read(0).Contains("Гипотеза"));
            state.Clear();
            check(state.Read(0)=="" && state.Read(1)=="" && state.Read(2)=="");
            state.Run(0,Example,SampleCsv,"","",true);
            state.Run(4,"","",Results.Before,Results.After,false);
            check(state.Read(0).Contains("Пар 2.") && state.Read(0).Contains("Buffers  90 → 88"));
            check(state.Read(1)=="" && state.Read(2)=="");
            state.Run(0,Example,SampleCsv,"","",true);
            refused=false;
            try { state.Run(0,Example,"broken","","",true); }
            catch (FormatException) { refused=true; }
            check(refused && state.Read(0)=="" && state.Read(1)=="" && state.Read(2)=="");
            state.Run(3,"",SampleCsv,"","",false);
            check(state.Read(0).Contains("колонок 2") && state.Read(2)=="");
            state.Run(1,"","",Results.Before,"",false);
            check(state.Read(0).StartsWith("План до") && state.Read(1)=="");
            state.Run(2,"","","",Results.After,false);
            check(state.Read(0).StartsWith("План после") && state.Read(2)=="");
            state.Run(0,Example,SampleCsv,"","",true);
            check(state.Read(1)==pair && state.Read(2)==script);
            return "Пройдено проверок: "+count+". Проверялась логика приложения, без Oracle.";
        }
    }

    // The UI publishes one completed result at a time. A failed run leaves no payload.
    internal sealed class Results
    {
        internal const string Before=
            "| Id | Operation | Name | Starts | E-Rows | A-Rows | Buffers | A-Time |\r\n"+
            "| 0 | SELECT STATEMENT | | 1 | | 12 | 90 | 00:00:00.04 |\r\n"+
            "|* 1 |  TABLE ACCESS FULL | ORDERS | 1 | 2 | 12 | 90 | 00:00:00.04 |\r\n"+
            "Predicate Information\r\n1 - filter(TRUNC(O.PLACED_AT,'MM')=DATE '2024-02-01')";
        internal const string After=
            "| Id | Operation | Name | Starts | E-Rows | A-Rows | Buffers | A-Time |\r\n"+
            "| 0 | SELECT STATEMENT | | 1 | | 12 | 88 | 00:00:00.04 |\r\n"+
            "|* 1 |  TABLE ACCESS FULL | ORDERS | 1 | 11 | 12 | 88 | 00:00:00.04 |\r\n"+
            "Predicate Information\r\n1 - filter(O.PLACED_AT>=DATE '2024-02-01' AND O.PLACED_AT<DATE '2024-03-01')";
        private string[] values;
        internal void Clear() { values=null; }
        internal string Read(int index)
        {
            return values==null || index<0 || index>=values.Length ? "" : values[index];
        }
        internal void Run(int mode,string sql,string csv,string before,string after,bool confirmed)
        {
            Clear();
            string info, alternative="", script="";
            switch (mode)
            {
                case 0:
                    info=Review.Sql(sql,confirmed,out alternative,csv);
                    script=Review.Verify(sql,alternative,confirmed,csv);
                    info+="\r\nСм. «Сверка Oracle». Текст не выполнялся.";
                    break;
                case 1: info="План до\r\n"+Review.Plan(before); break;
                case 2: info="План после\r\n"+Review.Plan(after); break;
                case 3: info=Review.CheckCsv(csv); break;
                case 4:
                    info=(before==Before && after==After ?
                        "Учебные планы февраля, независимо от текущего SQL. Время одинаковое, выигрыш не установлен.\r\n" :
                        "Сверьте принадлежность обоих планов нужным запросам.\r\n")+
                        Review.Compare(before,after);
                    break;
                default: throw new ArgumentOutOfRangeException("mode");
            }
            values=new[]{info,alternative,script};
        }
    }

    internal sealed class Workbench : Form
    {
        private readonly TabControl input = new TabControl();
        private readonly TabControl output = new TabControl();
        private readonly TextBox sql = Editor(false), plan = Editor(false), after = Editor(false), metadata = Editor(false);
        private readonly TextBox details = Editor(true), variant = Editor(true), verification = Editor(true);
        private readonly CheckBox confirmed = new CheckBox();
        private readonly Results results=new Results();
        private readonly Button copy = new Button();

        private static TextBox Editor(bool readOnly)
        {
            return new TextBox {
                Multiline=true, ReadOnly=readOnly, Dock=DockStyle.Fill,
                ScrollBars=ScrollBars.Vertical, WordWrap=true, HideSelection=false,
                Font=new Font("Consolas",10.5f), BackColor=Color.White,
                MaxLength=readOnly ? 0 : Review.Limit+1, AcceptsReturn=true
            };
        }

        private static void Page(TabControl tabs,string title,TextBox field)
        {
            var page=new TabPage(title);
            field.AccessibleName=title;
            page.Controls.Add(field);
            tabs.TabPages.Add(page);
        }

        private static Button Tool(string text,EventHandler handler)
        {
            var b=new Button { Text=text, AutoSize=true, Padding=new Padding(6,3,6,3) };
            b.Click+=handler;
            return b;
        }

        internal Workbench()
        {
            Text="SQL Optimizer V32   |   Oracle 12c   |   Локальный анализ";
            Font=new Font("Segoe UI",10f);
            AutoScaleMode=AutoScaleMode.Dpi;
            StartPosition=FormStartPosition.CenterScreen;
            AutoScroll=true;
            Rectangle area=Screen.FromControl(this).WorkingArea;
            MinimumSize=new Size(Math.Min(550,area.Width),Math.Min(400,area.Height));
            Size=new Size(Math.Min(990,area.Width),Math.Min(690,area.Height));
            BackColor=Color.FromArgb(243,247,252);

            var layout=new TableLayoutPanel { Dock=DockStyle.Fill, Padding=new Padding(8),
                ColumnCount=1, RowCount=6 };
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
            foreach (float percent in new float[]{0,43,0,0,57,0})
                layout.RowStyles.Add(percent==0 ? new RowStyle(SizeType.AutoSize) :
                    new RowStyle(SizeType.Percent,percent));
            // Keep both editors reachable when text or buttons wrap at higher DPI.
            layout.MinimumSize=new Size(Math.Max(510,Font.Height*30),Math.Max(535,Font.Height*33));
            AutoScrollMinSize=layout.MinimumSize;
            Controls.Add(layout);
            input.Multiline=output.Multiline=true;
            input.TabIndex=0;
            confirmed.TabIndex=1;
            output.TabIndex=3;
            input.AccessibleName="Исходные тексты";
            output.AccessibleName="Результаты проверки";
            layout.Controls.Add(new Label { Text="Начните с «Учебный кейс» • Только текст, без исполнения SQL",
                AutoSize=true, Padding=new Padding(2,4,2,10), ForeColor=Color.MidnightBlue },0,0);
            input.Dock=output.Dock=DockStyle.Fill;
            Page(input,"Запрос SQL",sql);
            Page(input,"План до",plan);
            Page(input,"План после",after);
            Page(input,"Метаданные CSV",metadata);
            Page(output,"Диагностика",details);
            Page(output,"Вариант",variant);
            Page(output,"Сверка Oracle",verification);
            layout.Controls.Add(input,0,1);
            confirmed.Text="&Подтверждаю физическую таблицу и колонки, типы CSV и встроенный TRUNC";
            confirmed.AutoSize=true;
            Action wrap=delegate {
                int width=Math.Max(300,layout.ClientSize.Width-layout.Padding.Horizontal-12);
                confirmed.MaximumSize=new Size(width,0);
            };
            layout.SizeChanged+=delegate { wrap(); };
            wrap();
            layout.Controls.Add(confirmed,0,2);
            var bar=new FlowLayoutPanel { AutoSize=true, Dock=DockStyle.Fill, WrapContents=true };
            bar.TabIndex=2;
            bar.Controls.Add(Tool("&Учебный кейс",delegate { Lesson(); }));
            bar.Controls.Add(Tool("&Анализировать",delegate { Analyze(); }));
            bar.Controls.Add(Tool("&Сравнить планы",delegate { Analyze(true); }));
            bar.Controls.Add(Tool("Пример",delegate { LoadText(input.SelectedIndex==0 ? Review.Example : input.SelectedIndex==1 ? Review.SamplePlan : input.SelectedIndex==2 ? Review.AfterPlan : Review.SampleCsv); }));
            bar.Controls.Add(Tool("Ловушки SQL",delegate {
                if (LoadInto(sql,Review.Trap)) input.SelectedIndex=0;
            }));
            bar.Controls.Add(Tool("Очистить",delegate { LoadText(""); }));
            copy.AutoSize=true;
            copy.Padding=new Padding(6,3,6,3);
            copy.Click+=delegate { CopyResult(); };
            output.SelectedIndexChanged+=delegate { RefreshCopy(); };
            bar.Controls.Add(copy);
            bar.Controls.Add(Tool("Самопроверка",delegate {
                Guard(delegate { MessageBox.Show(this, Review.Tests(), "Проверка V32"); });
            }));
            layout.Controls.Add(bar,0,3);
            layout.Controls.Add(output,0,4);
            layout.Controls.Add(new Label { Text="Буфер обмена может сохранять и синхронизировать текст. Ввод не записывается в файл.",
                AutoSize=true,Padding=new Padding(0,8,0,2) },0,5);


            after.TextChanged+=delegate { ResetResult(); };
            metadata.TextChanged+=delegate { confirmed.Checked=false; ResetResult(); };
            sql.TextChanged+=delegate { confirmed.Checked=false; ResetResult(); };
            plan.TextChanged+=delegate { ResetResult(); };
            input.SelectedIndexChanged+=delegate {
                confirmed.Enabled=input.SelectedIndex==0;
                confirmed.Checked=false;
                ResetResult();
            };
            confirmed.CheckedChanged+=delegate { ResetResult(); };
            ResetResult();
        }

        private bool LoadInto(TextBox target,string text)
        {
            if (target.TextLength!=0 && target.Text!=text &&
                MessageBox.Show(this,"Заменить текущий текст?", "Подтверждение",
                    MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)
                return false;
            target.Text=text;
            target.Focus();
            return true;
        }

        private void LoadText(string text)
        {
            LoadInto(input.SelectedIndex==0 ? sql : input.SelectedIndex==1 ? plan : input.SelectedIndex==2 ? after : metadata,text);
        }

        private void Lesson()
        {
            if (MessageBox.Show(this,"Заменить SQL, CSV и оба плана учебными данными? Текущие тексты будут потеряны.",
                "Учебный кейс",MessageBoxButtons.YesNo,MessageBoxIcon.Question,
                MessageBoxDefaultButton.Button2)!=DialogResult.Yes) return;
            input.SelectedIndex=0;
            confirmed.Checked=false;
            sql.Text=Review.Example;
            metadata.Text=Review.SampleCsv;
            plan.Text=Results.Before;
            after.Text=Results.After;
            ResetResult();
            details.Text="1. Учебная DEMO.ORDERS • ID NUMBER, PLACED_AT DATE. Обе колонки физические, TRUNC встроенный.\r\n"+
                "2. Отметьте флажок и нажмите «Анализировать». Откройте «Вариант», затем «Сверка Oracle».\r\n"+
                "3. Нажмите «Сравнить планы». Это отдельный результат. Нажмите «Анализировать» для возврата к SQL.";
            confirmed.Focus();
        }

        private void RefreshCopy()
        {
            int index=output.SelectedIndex;
            copy.Enabled=results.Read(index).Length!=0;
            copy.Text=index==1 ? "&Копировать вариант" : index==2 ? "&Копировать сверку" : "&Копировать диагностику";
        }

        private void CopyResult()
        {
            string value=results.Read(output.SelectedIndex);
            if (value.Length==0) return;
            if (MessageBox.Show(this,"Вкладка «"+output.SelectedTab.Text+"» целиком попадёт в системный буфер. Возможны история и синхронизация. Копировать?",
                "Буфер обмена",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,
                MessageBoxDefaultButton.Button2)!=DialogResult.Yes) return;
            if (value!=results.Read(output.SelectedIndex)) return;
            try { Clipboard.SetText(value); }
            catch (System.Runtime.InteropServices.ExternalException)
            {
                MessageBox.Show(this,"Буфер недоступен. Копирование не подтверждено.");
            }
        }

        private void ResetResult()
        {
            results.Clear();
            details.Text="Выберите «Учебный кейс» или нажмите «Анализировать» для текущей вкладки. Планы сравниваются отдельно.";
            variant.Clear();
            verification.Clear();
            output.SelectedIndex=0;
            RefreshCopy();
        }

        private void Guard(Action action)
        {
            try { action(); }
            catch (FormatException ex) { ResetResult(); details.Text="Не проверено. "+ex.Message; }
            catch (RegexMatchTimeoutException) { ResetResult(); details.Text="Превышен лимит разбора. Сократите текст."; }
            catch (Exception) { ResetResult(); details.Text="Не проверено. Проверьте структуру и размер ввода."; }
        }

        private void Analyze(bool compare=false)
        {
            ResetResult();
            Guard(delegate {
                results.Run(compare ? 4 : input.SelectedIndex,sql.Text,metadata.Text,plan.Text,after.Text,confirmed.Checked);
                details.Text=results.Read(0);
                variant.Text=results.Read(1);
                verification.Text=results.Read(2);
                RefreshCopy();
                details.Select(0,0);
                details.ScrollToCaret();
                details.Focus();
            });
        }
    }
}
