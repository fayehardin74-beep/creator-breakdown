"""Offline tests. The media check is skipped without local ffmpeg and ffprobe."""
from pathlib import Path
import datetime as dt
import sys,tempfile,unittest,shutil,subprocess
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'creator-breakdown'/'scripts'))
import brief,look

class BriefTest(unittest.TestCase):
    def read(self,source,fixture):
        return brief.readsource(source,lambda k:fixture.encode('utf8'))
    def latest(self,rows,old=None):
        return brief.analyze(rows,dt.datetime(2026,1,10,12,tzinfo=brief.CN),72,old or {})
    def test_window_and_disclosure(self):
        items=[('A','2026-01-10T03:59:59Z'),('a','2026-01-10T04:00:00Z'),('a','2026-01-10T04:00:00Z'),('b','2026-01-10T04:00:01Z'),('c','2026-01-05T01:10:10Z'),('d','无效'),('e','2026-01-10T01:00:00'),('f','2026-01-07T04:00:00Z')]
        fixture='<rss><channel>'+''.join(f'<item><title>Test {k}</title><pubDate>{v}</pubDate><link>https://example.org/{k}?utm_source=ok</link></item>'for k,v in items)+'</channel></rss>'
        raw=self.read('openai',fixture);data=self.latest([raw,raw])
        a,b=data['audit']
        self.assertEqual([q['url']for q in data['entries']],['https://example.org/a','https://example.org/A','https://example.org/f'])
        self.assertEqual(a['counts']['未来'],1)
        self.assertEqual(a['counts']['过早'],1)
        self.assertEqual(a['counts']['不明'],2)
        self.assertEqual(b['counts']['重复'],3)
        q=data['entries'][0]
        batch=self.latest([raw],{q['id']:(q['date'],q['title'])})
        self.assertEqual(batch['entries'][0]['compare'],'已见')
        self.assertEqual(batch['entries'][1]['compare'],'首次收录')
        with tempfile.TemporaryDirectory()as t:
            root=Path(t)/'x'
            self.assertEqual(brief.display(data,root),2)
            self.assertIn('可按发布',(root/'线索.md').read_text())
            with self.assertRaises(FileExistsError):brief.display(data,root)
    def test_no_dtd_no_credentials(self):
        self.assertTrue(self.read('openai','<!DOCTYPE foo><rss></rss>')[0]['reason'])
        for url in ['https://xx:pass@example.org/','https://example.org/?api_key=sk','http://example.org','https://example.org/#access_token=keep-private','file:///etc/hosts']:
            self.assertFalse(brief.neat_url(url))
    def test_monthly_different_items_same_document(self):
        fixture='**2026年1月**\n\n### Alpha\n\nFirst\n### Beta\n\nSecond\n**2025年11月**\n### Gamma\n\nOld'
        d=self.latest([self.read('kimi',fixture)])
        self.assertEqual(len(d['entries']),2)
        self.assertEqual(d['audit'][0]['counts']['过早'],1)
        self.assertEqual({v['section']for v in d['entries']},{'月报'})
    def test_atom_preview(self):
        fixture='<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>a beta.2</title><updated>2026-01-10T02:31:00Z</updated><link rel="self" href="https://example.org/feed"/><link rel="alternate" href="https://example.org/item"/></entry></feed>'
        d=self.latest([self.read('openaiGh',fixture)])
        self.assertEqual(d['entries'][0]['url'],'https://example.org/item')
        self.assertEqual(d['entries'][0]['kind'],'更新')
        self.assertEqual(d['entries'][0]['section'],'预览')
    def test_trend_not_news(self):
        d=self.latest([self.read('ghtrend','<article><h2><a href="/ab/cd">repo</a></h2></article>')])
        self.assertEqual(d['entries'][0]['section'],'榜单')
        self.assertEqual(d['entries'][0]['date'],'')
    def test_unavailable(self):
        d=self.latest([self.read('github','<html>denied</html>')])
        self.assertEqual(d['entries'],[])
        self.assertTrue(d['audit'][0]['reason'])

class MediaTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ffmpeg')and shutil.which('ffprobe'),'需要本机的 FFmpeg 与 FFprobe')
    def test_clip(self):
        sound=[]
        with tempfile.TemporaryDirectory()as t:
            for k in 'AB':
                movie=base/'练习'/(k+'.mp4')
                data=look.inspect(movie,Path(t)/k)
                self.assertTrue(data['audio'])
                self.assertAlmostEqual(data['seconds'],7.4,places=2)
                self.assertEqual([round(v['time'],1)for v in data['changes']],[2.6,5.0])
                self.assertEqual(len(data['frames']),15)
                sound.append(subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(movie),'-map','0:a:0','-c:a','copy','-f','hash','-hash','sha256','-']))
            self.assertEqual(sound[0],sound[1])
    def test_missing(self):
        with self.assertRaises(ValueError):look.inspect(base/'练习/不存在.mp4',base)
if __name__=='__main__':unittest.main()
