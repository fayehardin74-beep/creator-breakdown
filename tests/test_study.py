from pathlib import Path
import unittest,sys,tempfile
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'creator-breakdown'/'scripts'))
import study as api
class StudyTest(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name)
        self.path=self.base/'data'
        api.init(self.path,True)
    def rows(self,name):return api.read(self.path,name)
    def change(self,name,rows):
        api.write(self.path/name,api.HEADERS[name],rows)
    def calc(self,count=2):
        return api.review(self.path,'小练习',count,'2026-01-10T06:00:00+08:00')
    def test_first(self):
        x=self.calc()
        self.assertEqual([z['作品ID']for z in x['main']],['fx-01','fx-02'])
        self.assertEqual(len(x['extra']),1)
        self.assertEqual(len(x['dups']),1)
        self.assertEqual(x['ready'],2)
        self.assertTrue(x['ok'])
        self.assertEqual(x['focus'],5)
        self.assertNotEqual(x['typical'],x['pooled'])
        report=self.base/'report'
        api.export(x,report)
        self.assertIn('示例', (report/'调研复核.md').read_text())
        self.assertIn('fx-02',(report/'01-主样本.csv').read_text())
        self.assertNotIn('fx-03',(report/'01-主样本.csv').read_text())
        self.assertTrue((report/'逐片记录/001.md').is_file())
        with self.assertRaises(FileExistsError):api.export(x,report)
        with self.assertRaises(FileExistsError):api.init(self.path,False)
    def test_missing(self):
        self.assertFalse(self.calc(9)['ok'])
        data=self.rows('作品.csv')
        self.change('作品.csv',[r for r in data if r['作品ID']!='fx-02'])
        self.assertFalse(self.calc()['ok'])
        self.assertEqual(len(self.calc()['main']),1)
    def test_conflicting_versions(self):
        data=self.rows('作品.csv');old=data[0].copy();old['发布时间']='2024-01-01T00:00:00Z'
        self.change('作品.csv',data+[old])
        self.assertTrue(self.calc()['errors'])
        old=data[0].copy();old['作品ID']='other'
        self.change('作品.csv',data+[old])
        self.assertTrue(self.calc()['errors'])
    def test_time_coverage(self):
        changes=[('结束秒','77'),('开始秒','-1'),('开始秒','NaN'),('开始秒','.2'),('序号','900'),('画面','')]
        rows=self.rows('看点.csv')
        for field,value in changes:
            bad=[r.copy()for r in rows];bad[0][field]=value
            self.change('看点.csv',bad);r=self.calc()
            self.assertTrue(r['errors'],(field,value))
            self.assertFalse(r['ok'])
            self.assertLess(r['ready'],2)
    def test_full_coverage(self):
        d=self.rows('作品.csv')
        for x in d:
            if x['作品ID']=='fx-02':x['复核']='只看封面'
        self.change('作品.csv',d);x=self.calc()
        self.assertFalse(x['ok']);self.assertEqual(x['ready'],1)
        d=self.rows('证据.csv')
        d[0]['时间秒']='999';d[1]['链接']='javascript:alert(1)'
        self.change('证据.csv',d)
        self.assertTrue(len(self.calc()['errors'])>=2)
    def test_historical_must_not_smuggle_extra(self):
        d=self.rows('作品.csv')
        for x in d:
            if x['作品ID']=='fx-02':x['发布时间']='2026-01-10T06:00:01+08:00'
        self.change('作品.csv',d);v=self.calc()
        self.assertEqual(len(v['main']),1)
        self.assertEqual(len(v['extra']),1)
        self.assertFalse(v['ok'])
    def test_wrong_account(self):
        x=api.review(self.path,'别的账号',2,'2026-01-10T06:00:00+08:00')
        self.assertEqual(x['main'],[])
        self.assertFalse(x['ok'])
    def test_identifiers_and_safe_text(self):
        with self.assertRaises(ValueError):api.instant('2026-01-10T06:00:00')
        self.assertFalse(api.address('file:///my/file.mp4'))
        self.assertFalse(api.address('https://u:p@example.org/'))
        self.assertEqual(api.address('https://example.org/post?a=1&utm_source=x'),api.address('https://example.org/post?a=1'))
        self.assertNotIn('<img',api.md('<img src="x" onerror="alert()">'))
        self.assertNotIn('[',api.md('[x](file:///private/abc)').replace('\\[',''))
if __name__=='__main__':unittest.main()
