import tempfile, unittest, subprocess
from pathlib import Path
from contextforge.core import review,export_reviewed,serialize
from contextforge.report import render
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.addCleanup(self.tmp.cleanup)
    def put(self,p,s):
        path=self.root/p;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(s);return path
    def test_rank_budget(self):
        self.put("auth.py","authentication session");self.put("irrelevant.py","print(1)");p,pack=review(self.root,"authentication",256);self.assertEqual(p["selected"][0]["path"],"auth.py");self.assertLessEqual(len(serialize(pack)),256)
    def test_sensitive(self):
        self.put(".env","foo");self.put("auth.py","password = 'not-a-real-password'");p,_=review(self.root,"auth",1000);self.assertEqual(len(p["selected"]),0);self.assertIn("potential-sensitive-content",[i["reason"] for i in p["omitted"]])
    def test_email(self):
        self.put("contact.txt","contact sample@example.invalid");p,_=review(self.root,"contact",1000);self.assertEqual(p["selected"],[])
    def test_explicit_does_not_bypass(self):
        self.put("secrets.py","x=1");p,_=review(self.root,"x",1000,includes=["secrets.py"]);self.assertEqual(p["selected"],[])
    def test_big_budget(self):
        self.put("auth.py","auth "*500);p,_=review(self.root,"auth",256);self.assertEqual(p["omitted"][0]["reason"],"budget")
    def test_export(self):
        self.put("auth.py","auth = True");p,pack=review(self.root,"auth",1000);out=self.root/"output.json";self.assertEqual(export_reviewed(self.root,p,out),len(serialize(pack)));self.assertEqual(out.read_bytes(),serialize(pack))
        with self.assertRaises(FileExistsError):export_reviewed(self.root,p,out)
    def test_stale(self):
        self.put("auth.py","auth = True");p,_=review(self.root,"auth",1000);self.put("auth.py","auth = False")
        with self.assertRaises(ValueError):export_reviewed(self.root,p,self.root/"output.json")
    def test_bad_path(self):
        p={"schema":1,"budget_bytes":1000,"selected":[{"path":"../bad.py","sha256":"x"}]}
        with self.assertRaises(ValueError):export_reviewed(self.root,p,self.root/"output.json")
    def test_git(self):
        def g(*a):subprocess.run(["git","-C",str(self.root),*a],check=True,capture_output=True)
        g("init");self.put("auth.py","auth=1");self.put(".gitignore","ignored.py\n");g("add",".");g("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-m","fixture")
        self.put("auth.py","auth=2");self.put("ignored.py","auth=3");p,_=review(self.root,"auth",1000,base="HEAD");self.assertIn("changed since base",p["selected"][0]["reason"]);self.assertNotIn("ignored.py",[x["path"] for x in p["selected"]])
    def test_report_escape(self):
        self.assertNotIn("</script><script>alert",render({"selected":[{"path":"</script><script>alert(1)"}]}))
