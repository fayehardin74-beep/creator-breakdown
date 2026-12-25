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

class DouyinEvidenceTest(unittest.TestCase):
    # Synthetic paths only. No request is sent to a platform.
    who='https://www.douyin.com/user/demoABC'
    link='https://www.douyin.com/video/101'
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path=Path(t.name)/'data'
        api.init(self.path,True)
        for name in api.HEADERS:
            rows=[z for z in api.read(self.path,name) if z['作品ID']=='fx-01']
            for row in rows:
                row['作品ID']='101'
                if '链接' in row:row['链接']=self.link
            if name=='证据.csv':
                rows.append(dict(rows[0],时间秒='3.3',画面或听感='表格放大'))
                rows.append(dict(rows[0],时间秒='0',类型='主页',话意='小练习',画面或听感='主页账号与演练相符',链接=self.who))
            if name=='作品.csv':rows=rows[:1]
            self.save(name,rows)
    def save(self,name,rows):
        api.write(self.path/name,api.HEADERS[name],rows)
    def run_check(self,profile=who):
        return api.review(self.path,'小练习',1,'2026-01-10T06:00:00+08:00',profile)
    def reject(self,part,profile=who):
        result=self.run_check(profile)
        self.assertFalse(result['ok'])
        self.assertEqual(result['ready'],0)
        self.assertIn(part,str(result['errors']))
    def test_profile_and_work(self):
        report=self.run_check(self.who+'/?utm_source=test')
        self.assertTrue(report['ok'],report['errors'])
        self.assertEqual(report['ready'],1)
        out=self.path/'report'
        api.export(report,out)
        self.assertIn(self.who,(out/'调研复核.md').read_text(encoding='utf-8'))
        self.assertIn('主页',(out/'逐片记录/001.md').read_text(encoding='utf-8'))
    def test_old_format_is_not_verified(self):
        self.reject('--douyin-profile','')
        self.save('证据.csv',api.read(self.path,'证据.csv')[:-1])
        self.reject('发布者点回')
    def test_other_creator_or_invalid_profile(self):
        self.reject('目标不符',self.who+'2')
        for wrong in (self.link,'https://v.douyin.com/abc/','https://www.douyin.com.example.org/user/demoABC'):
            self.reject('目标主页',wrong)
    def test_wrong_or_unresolved_work(self):
        for link in ('https://v.douyin.com/abc/',self.link+'9','https://www.douyin.com/search/101','https://example.org/video/101'):
            rows=api.read(self.path,'作品.csv')
            rows[0]['链接']=link
            self.save('作品.csv',rows)
            self.reject('独立原片')
    def test_only_one_visible_moment(self):
        rows=api.read(self.path,'证据.csv')
        rows[2]['时间秒']='0.50'
        self.save('证据.csv',rows)
        self.reject('两个不同时间')
    def test_foreign_audio_or_frame(self):
        rows=api.read(self.path,'证据.csv')
        for j in (0,1):
            changed=[dict(z) for z in rows]
            changed[j]['链接']=self.link+'8'
            self.save('证据.csv',changed)
            self.reject('同一条抖音原片')
    def test_missing_audio(self):
        self.save('证据.csv',[z for z in api.read(self.path,'证据.csv') if z['类型']!='复听'])
        self.reject('复听位置')
    def test_wrong_or_duplicate_publisher(self):
        rows=api.read(self.path,'证据.csv')
        self.save('证据.csv',rows+[rows[-1]])
        self.reject('仅需一行')
        rows[-1]['话意']='同名者'
        self.save('证据.csv',rows)
        self.reject('目标不符')

if __name__=='__main__':unittest.main()
