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
    def test_vault_origins(self):
        i=dict(repo='owner/app',app_ref='a'*40,vault_token='t'*43,build_script_path='build.sh')
        for domain in ['trycloudflare.com','run.pinggy-free.link','free.pinggy.net']:
            url='https://abc-123.'+domain
            m.validate(dict(i,vault_url=url))
            for invalid in [url+'.invalid',url+':8080',url+'/path',url+'?x',url+'#x',
                            url.replace('https:', 'http:'),url.replace('abc','abc@foo')]:
                with self.assertRaises(ValueError):m.validate(dict(i,vault_url=invalid))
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
    def test_optional_credentials_pair_and_unsigned_environment(self):
        i=dict(repo='owner/app',app_ref='a'*40,build_script_path='sim.sh')
        m.validate(i)
        m.validate(dict(i,vault_url='',vault_token=''))
        for fields in [dict(vault_url='https://fixture.trycloudflare.com'),dict(vault_token='t'*43)]:
            with self.assertRaises(ValueError):m.validate(dict(i,**fields))
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);app=root/'app';app.mkdir();temp=root/'temp';temp.mkdir()
            (app/'sim.sh').write_text('test -z "${CREDENTIALS_DIR:-}" || exit 91\ntest "$LOADLYIO_TOKEN" = fixture-loadly || exit 92\nexit 0\n')
            event=root/'event.json';event.write_text(json.dumps(dict(inputs=i)))
            with patch.dict(os.environ,dict(GITHUB_WORKSPACE=str(root),RUNNER_TEMP=str(temp),GITHUB_EVENT_PATH=str(event),CREDENTIALS_DIR='/stale',LOADLYIO_TOKEN='fixture-loadly')),patch('sys.argv',['script.py','run']):
                self.assertEqual(m.main(),0)
                m.cleanup();self.assertFalse(app.exists())

class RunnerImageInputs(unittest.TestCase):
    def test_supported_runner_images_and_reject_arbitrary_labels(self):
        base=dict(repo='owner/app',app_ref='a'*40,build_script_path='ci/build.sh')
        for runner in ['', 'macos-26', 'xcode-27']:
            m.validate(dict(base,runner_os=runner))
        for runner in ['self-hosted', 'ubuntu-latest', 'xcode-27;echo bad']:
            with self.assertRaises(ValueError):m.validate(dict(base,runner_os=runner))
