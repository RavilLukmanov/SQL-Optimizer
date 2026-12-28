"""Portable pattern probes only. Run Review.Tests separately on Windows."""
import re
import unittest
from pathlib import Path

def probes(version):
    source = Path(f'windows-v{version}/Program.cs').read_text(encoding='utf-8-sig')
    hints = re.findall(r'Hint\(b,s,@"([^"]+)"', source)
    def pattern(name):
        match = re.search(name + r' = Pattern\(@"([^"]+)"', source)
        return match[1] if match else pattern('NumberCell')
    cases = [
        (5, "X = '' || Y", False), (5, "X = NULL || Y", False),
        (5, "X = NULL$FLAG", False), (5, "X <> NULL AND Y=1", True),
        (5, "X = '')", True), (5,"X = '';", True),
        (0, 'PKG.TRUNC(X)', False), (0,'A#TRUNC(X)',False),(0,'TRUNC(X)',True),
        (9,'FLAG$ROWNUM',False),(9,'ROWNUM < 3',True),
        (3,'EXISTS (SELECT COUNT(*) OVER () FROM T)',False),
        (3,'EXISTS (SELECT COUNT(*) FROM T)',True),
        ('MarkedId','** 2',False),('MarkedId','- - 2',False),('MarkedId','-* 2',True),
        ('CounterCell','0.5',False),('CounterCell','1.5K',True),('CounterCell','0',True)]
    for key, text, expected in cases:
        rule = hints[key] if isinstance(key,int) else pattern(key)
        if bool(re.search(rule.replace(r'\z',r'\Z'),text)) != expected:
            yield text

class Windows23(unittest.TestCase):
    def test_matrix(self):
        self.assertEqual(list(probes(23)), [])

    def test_delivery(self):
        root=Path('windows-v23')
        data=(root/'Program.cs').read_bytes()
        self.assertEqual(data,(root/'Program-V23.cs.txt').read_bytes())
        self.assertEqual(data.count(b'            check('),24)
        for token in (b'System.Net', b'System.IO', b'System.Data', b'Process.Start', b'DllImport'):
            self.assertNotIn(token,data)
