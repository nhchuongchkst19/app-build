import importlib.util, json, os, pathlib, tempfile, unittest
from unittest.mock import patch
SPEC=importlib.util.spec_from_file_location('native_script',pathlib.Path(__file__).resolve().parents[1]/'script.py')
m=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(m)
class ScriptContract(unittest.TestCase):
    def test_inputs_and_path_containment(self):
        i=dict(repo='owner/app',app_ref='a'*40,vault_url='https://fixture.trycloudflare.com',vault_token='t'*43,build_script_path='scripts/build.sh')
        m.validate(i)
        with self.assertRaises(ValueError):m.validate(dict(i,artifact='submit'))
        for p in ['', '../outside.sh','/tmp/build.sh']:
            with self.assertRaises(ValueError):m.validate(dict(i,build_script_path=p))
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)/'app';root.mkdir();outside=pathlib.Path(d)/'outside.sh';outside.write_text('exit 0')
            (root/'escape.sh').symlink_to(outside)
            with self.assertRaises(ValueError):m.script_path(dict(i,build_script_path='escape.sh'),root)
    def test_script_exit_and_cleanup_on_failure(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);app=root/'app';app.mkdir();temp=root/'temp';temp.mkdir()
            cred=temp/'native-vault/script-credentials';cred.mkdir(parents=True);(cred/'manifest.json').write_text('{}')
            (app/'build.sh').write_text('test -f "$CREDENTIALS_DIR/manifest.json" || exit 91\ntest -z "$VAULT_ACCESS_TOKEN" || exit 92\nexit 7\n')
            i=dict(repo='owner/app',app_ref='a'*40,vault_url='https://fixture.trycloudflare.com',vault_token='t'*43,build_script_path='build.sh')
            event=root/'event.json';event.write_text(json.dumps(dict(inputs=i)))
            with patch.dict(os.environ,dict(GITHUB_WORKSPACE=str(root),RUNNER_TEMP=str(temp),CREDENTIALS_DIR=str(cred),GITHUB_EVENT_PATH=str(event),VAULT_ACCESS_TOKEN='fixture-secret')),patch('sys.argv',['script.py','run']):
                self.assertEqual(m.main(),7)
                m.cleanup();self.assertFalse(cred.exists());self.assertFalse(app.exists());self.assertFalse((temp/'native-script-work').exists())
