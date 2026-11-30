import datetime, importlib.util, os, pathlib, plistlib, tempfile, unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('native_build',pathlib.Path(__file__).resolve().parents[1]/'build.py')
b=importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
class Validation(unittest.TestCase):
    def inputs(self):
        return dict(repo='owner/repo',app_ref='a'*40,app_id='com.example.app',build_number='2',vault_version='version-123',vault_profile='production',artifact='upload',project_path='ios',scheme='App',export_method='app-store-connect',module='app',package_type='aab')
    def test_inputs(self):
        for platform in ['ios','android']: b.validate(self.inputs(),platform)
        for field,value in [('repo','owner/repo;echo'),('app_ref','main'),('build_number','0'),('project_path','../../tmp'),('module','app --scan')]:
            i=self.inputs(); i[field]=value
            with self.assertRaises(ValueError): b.validate(i,'android')
    def test_missing_submit_secret_and_wrong_artifact(self):
        i=self.inputs(); i['artifact']='submit'
        with patch.dict(os.environ,{'SUBMIT_JSON':''}):
            with self.assertRaisesRegex(ValueError,'Missing submit secret'): b.validate(i,'android')
        i['package_type']='apk'
        with self.assertRaisesRegex(ValueError,'requires AAB'): b.validate(i,'android')
    def test_profile_identity_expiry_and_type(self):
        p={'UUID':'11111111-2222-3333-4444-555555555555','TeamIdentifier':['TEAM123'],'Entitlements':{'application-identifier':'TEAM123.com.example.app','get-task-allow':False},'ExpirationDate':datetime.datetime.now()+datetime.timedelta(days=1)}
        b.profile_info(plistlib.dumps(p),'com.example.app','app-store-connect')
        with self.assertRaisesRegex(ValueError,'mismatch'): b.profile_info(plistlib.dumps(p),'com.wrong.app','app-store-connect')
        p['ProvisionedDevices']=['test']
        with self.assertRaisesRegex(ValueError,'App Store'): b.profile_info(plistlib.dumps(p),'com.example.app','app-store-connect')
        b.profile_info(plistlib.dumps(p),'com.example.app','ad-hoc')
        p['ExpirationDate']=datetime.datetime(2020,1,1)
        with self.assertRaisesRegex(ValueError,'expired'): b.profile_info(plistlib.dumps(p),'com.example.app','ad-hoc')
    def test_path_symlink_escape_and_cleanup_idempotent(self):
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t); (root/'escape').symlink_to('/tmp')
            with self.assertRaises(ValueError): b.confined(root,'escape')
            state=root/'native-vault'; state.mkdir(); (state/'private').write_text('test')
            b.cleanup(state); b.cleanup(state); self.assertFalse(state.exists())
    def test_subprocess_failure_does_not_log_raw_output(self):
        with self.assertRaises(ValueError) as e: b.run(['sh','-c','echo TOP_SECRET >&2;exit 1'])
        self.assertNotIn('TOP_SECRET',str(e.exception))
    def test_vault_submit_preflight_needs_v2_not_github_secret(self):
        i=self.inputs(); i.update(artifact='submit',submit_source='vault',vault_protocol='2')
        with patch.dict(os.environ,{'SUBMIT_JSON':''}): b.validate(i,'ios')
        i['vault_protocol']='1'
        with self.assertRaisesRegex(ValueError,'protocol v2'): b.validate(i,'ios')
    def test_signing_cleanup_preserves_encrypted_submit_until_final_cleanup(self):
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t)/'native-vault'; root.mkdir()
            (root/'credentials').mkdir(); (root/'credentials/private').write_text('fixture')
            (root/'submit.jwe').write_text('encrypted-fixture'); (root/'delivery.json').write_text('{}')
            b.cleanup(root,signing_only=True)
            self.assertFalse((root/'credentials').exists()); self.assertTrue((root/'submit.jwe').exists())
            b.cleanup(root); self.assertFalse(root.exists())
    def test_submit_diagnostics_redact_keys_and_preserve_google_error(self):
        auth='{"private_key":"SECRET_PRIVATE_KEY_CONTENT","client_email":"account@example.test"}'
        raw=b'noise\n[!] Google Api Error: Invalid request - review flag invalid\n[!] SECRET_PRIVATE_KEY_CONTENT account@example.test\n[!] access_token=ya29.secretvalue'
        summary=b.diagnostic_summary(raw,{'SUBMIT_JSON':auth})
        self.assertIn('review flag invalid',summary)
        self.assertNotIn('SECRET_PRIVATE',summary); self.assertNotIn('account@example.test',summary); self.assertNotIn('ya29.secretvalue',summary)
if __name__=='__main__': unittest.main()
