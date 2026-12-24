from pathlib import Path
import os,unittest,types,uuid,textwrap,json
from unittest.mock import patch
from time import time

code = Path(__file__).with_name("deliver.yml").read_text(encoding="utf8").split("        run: |\n")[1]
mod = types.ModuleType("private_delivery")
exec(compile(textwrap.dedent(code),"deliver.yml","exec"),mod.__dict__)

class TestDelivery(unittest.TestCase):
    def setUp(self):
        p = patch.dict(os.environ,GITHUB_REPOSITORY=mod.REPO,GITHUB_REF="refs/heads/main",CHECK="false")
        p.start()
        self.addCleanup(p.stop)
        self.data=dict(id=str(uuid.uuid4()),subject="Test @example #1",message="Do not render\n![media](https://example.org)",email="reply@example.org",received=int(time()*1000))
        self.queue=[self.data]
        self.issues=[]
        self.private=True
        self.fail=True

    def fake_inbox(self,op,data=None):
        if op=="pull":
            return self.queue[:]
        if self.fail:
            raise TimeoutError()
        self.queue=[item for item in self.queue if item["id"]!=data["id"]]

    def fake_github(self,path="",method="GET",data=None):
        if not path:
            return dict(private=self.private,full_name=mod.REPO,has_issues=True)
        if method=="GET":
            return self.issues[:]
        assert method=="POST"
        row=dict(number=1,user=dict(login=mod.BOT),state="closed",**data)
        self.issues.append(row)
        return row

    def test_lost_ack(self):
        with patch.object(mod,"github",self.fake_github),patch.object(mod,"inbox",self.fake_inbox):
            with self.assertRaises(TimeoutError):
                mod.run()
            self.fail=False
            mod.run()
            mod.run()
        self.assertEqual(self.queue,[])
        self.assertEqual(len(self.issues),1)
        issue=self.issues[0]
        self.assertIn("\n    ![media]",issue["body"])
        self.assertNotIn("@",issue["title"])
        self.assertIn("reply@example.org",issue["body"])

    def test_refuse_public(self):
        self.private=False
        with patch.object(mod,"github",self.fake_github),patch.object(mod,"inbox") as pull:
            with self.assertRaises(RuntimeError):
                mod.run()
            pull.assert_not_called()

    def test_wrong_branch(self):
        with patch.dict(os.environ,GITHUB_REF="refs/heads/other"),patch.object(mod,"github") as api:
            with self.assertRaises(RuntimeError):
                mod.run()
            api.assert_not_called()

if __name__=="__main__":
    unittest.main()
